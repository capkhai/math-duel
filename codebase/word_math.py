"""Đọc công thức trong file Word ra chữ (LaTeX) — chỉ dùng thư viện chuẩn.

Hai loại công thức hay gặp trong đề Toán Việt Nam:
  1. MathType (OLE "Equation.DSMT4/DSMT6/…"): Word chỉ lưu một ẢNH WMF xem trước + file nhị phân
     word/embeddings/oleObjectN.bin. File .bin là "Compound File" (định dạng OLE), trong đó luồng
     "Equation Native" chứa mã công thức MTEF v5. Ta đọc MTEF → LaTeX, nên model nhận được công thức
     chính xác như người soạn đề gõ, không phải đoán từ ảnh.
  2. Equation của Word (OMML, thẻ <m:oMath>): đọc cấu trúc → LaTeX (trước đây chỉ nối chữ nên
     a/b thành "ab", x² thành "x2").

mtef_to_latex(ole_bin) -> (latex, canh_bao)   · raise MathTypeError nếu không đọc được (bên gọi dùng ảnh xem trước)
omml_to_latex(element) -> latex

Định dạng MTEF v5 theo tài liệu MathType SDK; bảng mã đối chiếu với mã nguồn mở gem `mathtype`
(github.com/jure/mathtype, MIT). Ký tự / mẫu không nhận ra → ghi vào canh_bao để câu đó vào hàng chờ duyệt.
"""
import struct

# ----------------------------------------------------------------------------------------------
# 1. Compound File Binary (OLE) — đọc tối thiểu để lấy một luồng theo tên
# ----------------------------------------------------------------------------------------------
CFB_MAGIC = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"
ENDOFCHAIN = 0xFFFFFFFE


class MathTypeError(ValueError):
    pass


def cfb_streams(data: bytes) -> dict:
    """Trả {tên luồng: bytes} của mọi luồng trong file OLE (không đệ quy theo thư mục con — đủ cho MathType)."""
    if data[:8] != CFB_MAGIC:
        raise MathTypeError("không phải file OLE")
    sec_size = 1 << struct.unpack_from("<H", data, 0x1E)[0]
    mini_size = 1 << struct.unpack_from("<H", data, 0x20)[0]
    n_fat = struct.unpack_from("<I", data, 0x2C)[0]
    first_dir = struct.unpack_from("<I", data, 0x30)[0]
    cutoff = struct.unpack_from("<I", data, 0x38)[0]
    first_minifat = struct.unpack_from("<I", data, 0x3C)[0]
    first_difat, n_difat = struct.unpack_from("<II", data, 0x44)

    def sector(n):
        off = (n + 1) * sec_size
        return data[off:off + sec_size]

    difat = list(struct.unpack_from("<109I", data, 0x4C))
    nxt, guard = first_difat, 0
    while n_difat and nxt not in (ENDOFCHAIN, 0xFFFFFFFF) and guard < 10000:
        vals = struct.unpack("<%dI" % (sec_size // 4), sector(nxt))
        difat += vals[:-1]
        nxt, guard = vals[-1], guard + 1
    fat = []
    for s in difat[:n_fat]:
        fat += struct.unpack("<%dI" % (sec_size // 4), sector(s))

    def chain(start, table):
        out, n, seen = [], start, set()
        while n < len(table) and n not in seen and n < 0xFFFFFFFA:
            seen.add(n)
            out.append(n)
            n = table[n]
        return out

    dir_bytes = b"".join(sector(s) for s in chain(first_dir, fat))
    entries = []
    for i in range(0, len(dir_bytes) - 127, 128):
        e = dir_bytes[i:i + 128]
        nlen = struct.unpack_from("<H", e, 64)[0]
        name = e[:max(0, nlen - 2)].decode("utf-16-le", "replace")
        etype = e[66]
        start, size = struct.unpack_from("<IQ", e, 116)
        if sec_size == 512:
            size &= 0xFFFFFFFF
        entries.append((name, etype, start, size))
    if not entries:
        raise MathTypeError("OLE không có thư mục")
    root = entries[0]
    mini_stream = b"".join(sector(s) for s in chain(root[2], fat))
    minifat_raw = b"".join(sector(s) for s in chain(first_minifat, fat)) if first_minifat < 0xFFFFFFFA else b""
    minifat = list(struct.unpack("<%dI" % (len(minifat_raw) // 4), minifat_raw))
    out = {}
    for name, etype, start, size in entries[1:]:
        if etype != 2:
            continue
        if size < cutoff:
            raw = b"".join(mini_stream[s * mini_size:(s + 1) * mini_size] for s in chain(start, minifat))
        else:
            raw = b"".join(sector(s) for s in chain(start, fat))
        out[name] = raw[:size]
    return out


# ----------------------------------------------------------------------------------------------
# 2. MTEF v5 → cây
# ----------------------------------------------------------------------------------------------
END, LINE, CHAR, TMPL, PILE, MATRIX, EMBELL, RULER, FONT_STYLE_DEF, SIZE = range(10)
FULL, SUB, SUB2, SYM, SUBSYM, COLOR, COLOR_DEF, FONT_DEF, EQN_PREFS, ENCODING_DEF = range(10, 20)
OPT_NUDGE = 0x08
OPT_CHAR_EMBELL, OPT_CHAR_FUNC_START, OPT_CHAR_ENC_CHAR_8 = 0x01, 0x02, 0x04
OPT_CHAR_ENC_CHAR_16, OPT_CHAR_ENC_NO_MTCODE = 0x10, 0x20
OPT_LINE_NULL, OPT_LP_RULER, OPT_LINE_LSPACE = 0x01, 0x02, 0x04


class _Reader:
    def __init__(self, b):
        self.b, self.i = b, 0

    def u8(self):
        if self.i >= len(self.b):
            raise MathTypeError("MTEF bị cụt")
        v = self.b[self.i]
        self.i += 1
        return v

    def u16(self):
        return self.u8() | (self.u8() << 8)

    def skip(self, n):
        self.i += n
        if self.i > len(self.b):
            raise MathTypeError("MTEF bị cụt")

    def stringz(self):
        j = self.b.index(0, self.i)
        s = self.b[self.i:j]
        self.i = j + 1
        return s.decode("latin-1")

    def mt_uint(self):
        v = self.u8()
        return self.u16() if v == 0xFF else v

    def nudge(self, opt):
        if opt & OPT_NUDGE:
            dx, dy = self.u8(), self.u8()
            if dx == 128 and dy == 128:
                self.skip(4)

    def ruler(self):
        n = self.u8()
        self.skip(3 * n)

    def nibble_array(self):
        """Mảng kích thước trong EQN_PREFS: mỗi phần tử là các nibble (nibble đầu = đơn vị), kết thúc bằng 0xF."""
        count = self.u8()
        half = None  # nibble thấp còn dư của byte đang đọc
        for _ in range(count):
            while True:
                if half is None:
                    b = self.u8()
                    nib, half = b >> 4, b & 0xF
                else:
                    nib, half = half, None
                if nib == 0xF:
                    break
        # mảng luôn kết thúc đúng biên byte (nibble thấp dư bỏ qua)


def _parse_records(r, depth=0):
    if depth > 60:
        raise MathTypeError("MTEF lồng quá sâu")
    items = []
    while r.i < len(r.b):
        tag = r.u8()
        if tag == END:
            break
        node = _parse_one(r, tag, depth)
        if node is not None:
            items.append(node)
    return items


def _parse_one(r, tag, depth):
    if tag == LINE:
        opt = r.u8()
        r.nudge(opt)
        if opt & OPT_LINE_LSPACE:
            r.u16()
        if opt & OPT_LP_RULER:
            r.ruler()
        return ("line", None if opt & OPT_LINE_NULL else _parse_records(r, depth + 1))
    if tag == CHAR:
        opt = r.u8()
        r.nudge(opt)
        typeface = r.u8() - 128
        code = None if opt & OPT_CHAR_ENC_NO_MTCODE else r.u16()
        if opt & OPT_CHAR_ENC_CHAR_8:
            r.u8()
        if opt & OPT_CHAR_ENC_CHAR_16:
            r.u16()
        emb = [n[1] for n in _parse_records(r, depth + 1) if n[0] == "embell"] if opt & OPT_CHAR_EMBELL else []
        return ("char", code, typeface, emb, bool(opt & OPT_CHAR_FUNC_START))
    if tag == TMPL:
        opt = r.u8()
        r.nudge(opt)
        sel = r.u8()
        var = r.u8()
        if var & 0x80:
            var = (var & 0x7F) | (r.u8() << 8)
        r.u8()  # tuỳ chọn riêng của mẫu
        return ("tmpl", sel, var, _parse_records(r, depth + 1))
    if tag == PILE:
        opt = r.u8()
        r.nudge(opt)
        r.u8(), r.u8()  # canh ngang, canh dọc
        if opt & OPT_LP_RULER:
            r.ruler()
        return ("pile", _parse_records(r, depth + 1))
    if tag == MATRIX:
        opt = r.u8()
        r.nudge(opt)
        r.u8(), r.u8(), r.u8()  # valign, h_just, v_just
        rows, cols = r.u8(), r.u8()
        r.skip((rows + 4) // 4 + (cols + 4) // 4)  # đường kẻ phân vùng, 2 bit mỗi đường
        return ("matrix", rows, cols, _parse_records(r, depth + 1))
    if tag == EMBELL:
        opt = r.u8()
        r.nudge(opt)
        return ("embell", r.u8())
    if tag == RULER:
        r.ruler()
    elif tag == FONT_STYLE_DEF:
        r.mt_uint(), r.u8()
    elif tag == SIZE:
        s = r.u8()
        if s == 101:
            r.u16()
        elif s == 100:
            r.u8(), r.u16()
        else:
            r.u8()
    elif tag in (FULL, SUB, SUB2, SYM, SUBSYM):
        pass
    elif tag == COLOR:
        r.mt_uint()
    elif tag == COLOR_DEF:
        opt = r.u8()
        r.skip(8 if opt & 0x01 else 6)
        if opt & 0x04:
            r.stringz()
    elif tag == FONT_DEF:
        r.mt_uint()
        r.stringz()
    elif tag == EQN_PREFS:
        r.u8()
        r.nibble_array()
        r.nibble_array()
        for _ in range(r.u8()):
            if r.u8():
                r.u8()
    elif tag == ENCODING_DEF:
        r.stringz()
    elif tag >= 100:
        r.skip(r.u8())
    else:
        raise MathTypeError("bản ghi MTEF lạ: %d" % tag)
    return None


def parse_mtef(eq_native: bytes):
    """Luồng 'Equation Native' → danh sách nút. Chỉ hỗ trợ MTEF v5 (MathType 4 trở lên)."""
    if len(eq_native) < 34:
        raise MathTypeError("Equation Native quá ngắn")
    hdr = struct.unpack_from("<H", eq_native, 0)[0] or 28
    r = _Reader(eq_native[hdr:])
    version = r.u8()
    if version != 5:
        raise MathTypeError("MTEF v%d chưa hỗ trợ (chỉ đọc v5 — MathType 4 trở lên)" % version)
    r.skip(4)  # platform, product, product version, subversion
    r.stringz()  # application key, vd "DSMT7"
    r.u8()  # equation options
    return _parse_records(r)


# ----------------------------------------------------------------------------------------------
# 3. Cây MTEF → LaTeX
# ----------------------------------------------------------------------------------------------
FN_TEXT, FN_FUNCTION = 1, 2
SPACES = {0xEF00: "", 0xEF01: "", 0xEF02: " ", 0xEF03: " ", 0xEF04: " ", 0xEF05: " ", 0xEF06: "  ", 0xEF08: ""}
CHAR_MAP = {0x2212: "-", 0x00A0: " ", 0x2009: " ", 0x200B: "", 0xEB00: "←", 0xEB01: "←", 0xEB02: "→",
            0xEB05: "⇐", 0xEB06: "⇒", 0xE98F: "⇔", 0xE922: "∥", 0xE90B: "≠", 0xEA0B: "∂",
            0x7B: "\\{", 0x7D: "\\}"}
EMBELL_TEX = {2: "\\dot{%s}", 3: "\\ddot{%s}", 8: "\\tilde{%s}", 9: "\\hat{%s}", 10: "\\not{%s}",
              11: "\\vec{%s}", 12: "\\overleftarrow{%s}", 13: "\\overleftrightarrow{%s}", 14: "\\vec{%s}",
              16: "%s", 17: "\\overline{%s}", 19: "\\overset{\\frown}{%s}", 29: "\\underline{%s}"}
EMBELL_POST = {5: "'", 6: "''", 18: "'''", 7: "`"}
FENCES = {0: ("\\langle ", "\\rangle "), 1: ("(", ")"), 2: ("\\{", "\\}"), 3: ("[", "]"), 4: ("|", "|"),
          5: ("\\|", "\\|"), 6: ("\\lfloor ", "\\rfloor "), 7: ("\\lceil ", "\\rceil "), 8: ("[[", "]]"),
          9: ("(", ")")}
BIG_OPS = {16: "\\sum", 17: "\\prod", 18: "\\coprod", 19: "\\bigcup", 20: "\\bigcap"}


class _Tex:
    def __init__(self):
        self.warn = []

    def items(self, items):
        out = []
        prev_fn = False
        for node in items or []:
            kind = node[0]
            if kind == "char":
                s, is_fn = self.char(node)
                if prev_fn and not is_fn and s.strip():
                    out.append(" ")
                elif is_fn and node[4] and out and out[-1][-1:].isalnum():
                    out.append(" ")
                out.append(s)
                prev_fn = is_fn
                continue
            prev_fn = False
            out.append(self.node(node))
        return "".join(out)

    def char(self, node):
        _, code, typeface, emb, _fs = node
        if code is None:
            return "", False
        if code in SPACES:
            s = SPACES[code]
        elif code in CHAR_MAP:
            s = CHAR_MAP[code]
        elif 0xE000 <= code <= 0xF8FF:
            self.warn.append("ký hiệu MathType riêng U+%04X không nhận ra" % code)
            s = "□"
        else:
            s = chr(code)
        for e in emb:
            if e in EMBELL_POST:
                s += EMBELL_POST[e]
            elif e in EMBELL_TEX:
                s = EMBELL_TEX[e] % s
            else:
                self.warn.append("dấu trang trí MathType %d không nhận ra" % e)
        return s, typeface == FN_FUNCTION

    def node(self, node):
        kind = node[0]
        if kind == "line":
            return self.items(node[1]) if node[1] else ""
        if kind == "pile":
            return " \\\\ ".join(self.node(n) for n in node[1])
        if kind == "matrix":
            _, rows, cols, items = node
            cells = [self.node(n) for n in items]
            rws = [" & ".join(cells[i:i + cols]) for i in range(0, len(cells), max(cols, 1))]
            return "\\begin{matrix} %s \\end{matrix}" % " \\\\ ".join(rws)
        if kind == "tmpl":
            return self.tmpl(node)
        return ""

    def tmpl(self, node):
        _, sel, var, items = node
        slots = [n for n in items if n[0] in ("line", "pile", "matrix")]
        chars = [n for n in items if n[0] == "char"]
        L = [self.node(n) for n in slots]

        def s(i):
            return L[i] if i < len(L) else ""

        if sel <= 9:  # ngoặc / khoảng
            lch, rch = FENCES.get(sel, ("(", ")"))
            if len(chars) >= 2:
                lch, rch = self.char(chars[0])[0], self.char(chars[1])[0]
            elif len(chars) == 1:
                c = self.char(chars[0])[0]
                lch, rch = (c, "") if var & 1 else ("", c)
            else:
                lch, rch = (lch if var & 1 else ""), (rch if var & 2 else "")
            inner = s(0)
            if sel == 2 and lch in ("\\{", "{") and not rch and slots and slots[0][0] == "line" \
                    and any(n[0] == "pile" for n in (slots[0][1] or [])):
                return "\\begin{cases} %s \\end{cases}" % inner  # hệ phương trình
            return "%s%s%s" % (lch, inner, rch)
        if sel == 10:
            return "\\sqrt[%s]{%s}" % (s(1), s(0)) if var & 1 and s(1) else "\\sqrt{%s}" % s(0)
        if sel == 11:
            return "(%s)/(%s)" % (s(0), s(1)) if var & 2 else "\\frac{%s}{%s}" % (s(0), s(1))
        if sel == 12:
            return "\\underline{%s}" % s(0)
        if sel == 13:
            return "\\overline{%s}" % s(0)
        if sel == 14:
            return "\\xrightarrow{%s}" % s(0)
        if sel == 15 or sel in BIG_OPS:
            if sel == 15:
                n = var & 3 or 1
                op = "\\oint" if var & 0xC else {1: "\\int", 2: "\\iint", 3: "\\iiint"}[n]
            else:
                op = BIG_OPS[sel]
            return "%s%s%s %s" % (op, "_{%s}" % s(1) if s(1) else "", "^{%s}" % s(2) if s(2) else "", s(0))
        if sel in (21, 22):  # toán tử lớn tự chọn ký hiệu
            op = self.char(chars[0])[0] if chars else ("\\int" if sel == 21 else "\\sum")
            return "%s%s%s %s" % (op, "_{%s}" % s(1) if s(1) else "", "^{%s}" % s(2) if s(2) else "", s(0))
        if sel == 23:  # lim
            return "%s%s%s" % (s(0), "_{%s}" % s(1) if s(1) else "", "^{%s}" % s(2) if s(2) else "")
        if sel in (24, 25):
            return ("\\overbrace{%s}^{%s}" if var & 1 else "\\underbrace{%s}_{%s}") % (s(0), s(1))
        if sel == 26:
            return "%s \\big) %s" % (s(1), s(0))
        if sel in (27, 28, 29):  # chỉ số dưới / trên: gắn vào phần tử đứng trước
            # slot: [dưới, trên]; mẫu chỉ có trên / chỉ có dưới vẫn giữ 2 slot, slot thừa là dòng rỗng
            sub = s(0) if sel in (27, 29) else ""
            sup = (s(1) if len(L) > 1 else s(0)) if sel in (28, 29) else ""
            return "%s%s" % ("_{%s}" % sub if sub else "", "^{%s}" % sup if sup else "")
        if sel == 30:
            return "\\langle %s | %s \\rangle" % (s(0), s(1))
        if sel == 31:
            return ("\\overleftarrow{%s}" if var & 1 and not var & 2 else "\\overrightarrow{%s}") % s(0)
        if sel == 32:
            return "\\widetilde{%s}" % s(0)
        if sel == 33:
            return "\\widehat{%s}" % s(0)
        if sel == 34:
            return "\\overset{\\frown}{%s}" % s(0)
        if sel in (35, 36, 37):
            return s(0)
        self.warn.append("mẫu MathType %d không nhận ra" % sel)
        return " ".join(L)


def mtef_to_latex(ole_bin: bytes):
    """File word/embeddings/oleObjectN.bin của MathType → (latex, canh_bao)."""
    streams = cfb_streams(ole_bin)
    native = streams.get("Equation Native")
    if native is None:
        raise MathTypeError("không có luồng Equation Native")
    tree = parse_mtef(native)
    t = _Tex()
    tex = t.items(tree).strip()
    tex = " ".join(tex.split())
    if not tex:
        raise MathTypeError("công thức rỗng")
    return tex, t.warn


# ----------------------------------------------------------------------------------------------
# 4. OMML (Equation của Word) → LaTeX
# ----------------------------------------------------------------------------------------------
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
ACCENTS = {"̂": "\\hat{%s}", "^": "\\hat{%s}", "⃗": "\\vec{%s}", "→": "\\vec{%s}",
           "̅": "\\overline{%s}", "¯": "\\overline{%s}", "̃": "\\tilde{%s}", "~": "\\tilde{%s}",
           "̇": "\\dot{%s}", "̈": "\\ddot{%s}", "̑": "\\overset{\\frown}{%s}",
           "⌒": "\\overset{\\frown}{%s}", "⏜": "\\overset{\\frown}{%s}"}


def _val(el, path, default=None):
    x = el.find(path)
    if x is None:
        return default
    return x.get(M + "val", default)


def omml_to_latex(el) -> str:
    def kid(name):
        x = el.find(M + name)
        return omml_to_latex(x) if x is not None else ""

    tag = el.tag
    if tag == M + "r":
        return "".join(t.text or "" for t in el.iter(M + "t")).replace("{", "\\{").replace("}", "\\}")
    if tag == M + "f":
        if _val(el, M + "fPr/" + M + "type") == "lin":
            return "(%s)/(%s)" % (kid("num"), kid("den"))
        return "\\frac{%s}{%s}" % (kid("num"), kid("den"))
    if tag == M + "sSup":
        return "{%s}^{%s}" % (kid("e"), kid("sup"))
    if tag == M + "sSub":
        return "{%s}_{%s}" % (kid("e"), kid("sub"))
    if tag == M + "sSubSup":
        return "{%s}_{%s}^{%s}" % (kid("e"), kid("sub"), kid("sup"))
    if tag == M + "sPre":
        return "{}_{%s}^{%s}{%s}" % (kid("sub"), kid("sup"), kid("e"))
    if tag == M + "rad":
        deg = kid("deg")
        return "\\sqrt[%s]{%s}" % (deg, kid("e")) if deg.strip() else "\\sqrt{%s}" % kid("e")
    if tag == M + "d":
        pr = M + "dPr/"
        beg = _val(el, pr + M + "begChr", "(")
        end = _val(el, pr + M + "endChr", ")")
        sep = _val(el, pr + M + "sepChr", "|")
        inner = (" %s " % sep).join(omml_to_latex(e) for e in el.findall(M + "e"))
        if beg == "{" and not end:
            return "\\begin{cases} %s \\end{cases}" % inner
        esc = {"{": "\\{", "}": "\\}"}
        return "%s%s%s" % (esc.get(beg, beg), inner, esc.get(end, end))
    if tag == M + "nary":
        op = _val(el, M + "naryPr/" + M + "chr", "∫")
        op = {"∫": "\\int", "∑": "\\sum", "∏": "\\prod", "∬": "\\iint",
              "∭": "\\iiint", "∮": "\\oint"}.get(op, op)
        sub, sup = kid("sub"), kid("sup")
        return "%s%s%s %s" % (op, "_{%s}" % sub if sub else "", "^{%s}" % sup if sup else "", kid("e"))
    if tag == M + "func":
        return "%s %s" % (kid("fName"), kid("e"))
    if tag == M + "acc":
        ch = _val(el, M + "accPr/" + M + "chr", "̂")
        return ACCENTS.get(ch, "\\hat{%s}") % kid("e")
    if tag == M + "bar":
        pos = _val(el, M + "barPr/" + M + "pos", "bot")
        return ("\\overline{%s}" if pos == "top" else "\\underline{%s}") % kid("e")
    if tag == M + "limLow":
        return "{%s}_{%s}" % (kid("e"), kid("lim"))
    if tag == M + "limUpp":
        return "{%s}^{%s}" % (kid("e"), kid("lim"))
    if tag == M + "groupChr":
        return kid("e")
    if tag == M + "m":
        rows = [" & ".join(omml_to_latex(e) for e in mr.findall(M + "e")) for mr in el.findall(M + "mr")]
        return "\\begin{matrix} %s \\end{matrix}" % " \\\\ ".join(rows)
    if tag == M + "eqArr":
        return " \\\\ ".join(omml_to_latex(e) for e in el.findall(M + "e"))
    if tag.endswith("Pr") or tag == M + "ctrlPr":
        return ""
    return "".join(omml_to_latex(c) for c in el)
