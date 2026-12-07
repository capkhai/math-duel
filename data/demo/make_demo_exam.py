"""Sinh đề mẫu (synthetic) để demo web kéo thả: data/demo/de-mau.pdf và data/demo/de-mau.docx.

Đề do nhóm tự soạn, KHÔNG phải đề thật. Có 1 câu kèm đồ thị (hình), 1 câu lớp 10, 1 câu lớp 11,
1 câu cố ý ghi sai đáp án (câu 5) và bảng đáp án ở cuối đề như đề thi thật.
Chạy lại: python data/demo/make_demo_exam.py  (cần Pillow; font Arial của Windows)
"""
import io
import os
import zipfile

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "C:/Windows/Fonts/arial.ttf"
FONT_B = "C:/Windows/Fonts/arialbd.ttf"

LINES = [
    ("b", "SỞ GD&ĐT DEMO — ĐỀ ÔN TẬP TỐT NGHIỆP THPT (ĐỀ MẪU MathDuel, tự soạn)"),
    ("b", "PHẦN I. Câu trắc nghiệm nhiều phương án lựa chọn."),
    ("", "Câu 1. Cho hàm số y = f(x) có đồ thị như hình vẽ bên dưới. Hàm số đã cho đạt cực đại tại điểm nào?"),
    ("img", None),
    ("", "A. x = 1        B. x = -1        C. x = 3        D. x = 0"),
    ("", "Câu 2. Họ nguyên hàm của hàm số f(x) = cos x là"),
    ("", "A. sin x + C        B. -sin x + C        C. cos x + C        D. -cos x + C"),
    ("", "Câu 3. Trong không gian Oxyz, mặt phẳng (P): x - 2y + 2z - 3 = 0 có một vectơ pháp tuyến là"),
    ("", "A. n = (1; -2; 2)     B. n = (1; 2; 2)     C. n = (-2; 2; -3)     D. n = (1; -2; -3)"),
    ("", "Câu 4. Cho cấp số nhân (u_n) có u_1 = 2 và công bội q = 3. Giá trị của u_4 bằng"),
    ("", "A. 54        B. 18        C. 162        D. 24"),
    ("", "Câu 5. Tích phân ∫ từ 0 đến 2 của 2x dx bằng"),
    ("", "A. 4        B. 2        C. 8        D. 1"),
    ("b", "PHẦN II. Câu trắc nghiệm đúng sai."),
    ("", "Câu 1. Cho hàm số f(x) = x^2 - 4x + 3."),
    ("", "a) f(1) = 0.   b) Hàm số đồng biến trên khoảng (2; +∞).   c) Giá trị nhỏ nhất của f(x) trên R bằng -1."),
    ("", "d) Đồ thị hàm số cắt trục tung tại điểm (0; -3)."),
    ("b", "PHẦN III. Câu trắc nghiệm trả lời ngắn."),
    ("", "Câu 1. Gieo đồng thời hai đồng xu cân đối. Tính xác suất để cả hai đồng xu đều xuất hiện mặt ngửa."),
    ("b", "ĐÁP ÁN"),
    ("", "Phần I: 1.B   2.A   3.A   4.A   5.C"),
    ("", "Phần II: Câu 1: a) Đúng  b) Đúng  c) Đúng  d) Sai"),
    ("", "Phần III: Câu 1: 0,25"),
]


def graph_png():
    """Đồ thị y = x^3 - 3x + 1: cực đại (-1; 3), cực tiểu (1; -1)."""
    w, h, s = 520, 360, 50
    ox, oy = 260, 200
    im = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT, 16)
    d.line([(20, oy), (w - 20, oy)], fill="black", width=2)
    d.line([(ox, h - 10), (ox, 10)], fill="black", width=2)
    d.text((w - 30, oy + 5), "x", font=f, fill="black")
    d.text((ox + 8, 8), "y", font=f, fill="black")
    d.text((ox + 6, oy + 4), "O", font=f, fill="black")
    pts = []
    x = -2.15
    while x <= 2.15:
        y = x ** 3 - 3 * x + 1
        pts.append((ox + x * s, oy - y * s))
        x += 0.02
    d.line(pts, fill="blue", width=3)
    for (xv, yv) in [(-1, 3), (1, -1)]:
        px, py = ox + xv * s, oy - yv * s
        d.line([(px, oy), (px, py)], fill="gray", width=1)
        d.line([(ox, py), (px, py)], fill="gray", width=1)
    d.text((ox - 1 * s - 10, oy + 6), "-1", font=f, fill="black")
    d.text((ox + 1 * s - 4, oy + 6), "1", font=f, fill="black")
    d.text((ox + 6, oy - 3 * s - 10), "3", font=f, fill="black")
    d.text((ox - 22, oy + 1 * s - 10), "-1", font=f, fill="black")
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def make_pdf(png):
    W, H, M = 1240, 1754, 80
    page = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(page)
    f, fb = ImageFont.truetype(FONT, 21), ImageFont.truetype(FONT_B, 21)
    y = M
    graph = Image.open(io.BytesIO(png))
    for kind, text in LINES:
        if kind == "img":
            page.paste(graph, (M + 60, y))
            y += graph.height + 10
            continue
        d.text((M, y), text, font=fb if kind == "b" else f, fill="black")
        y += 38
    page.save(os.path.join(HERE, "de-mau.pdf"), "PDF", resolution=150)
    if os.environ.get("PREVIEW"):
        page.save(os.environ["PREVIEW"])


def make_docx(png):
    def run(text, bold=False):
        t = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        rpr = "<w:rPr><w:b/></w:rPr>" if bold else ""
        return '<w:p><w:r>%s<w:t xml:space="preserve">%s</w:t></w:r></w:p>' % (rpr, t)

    img_p = ('<w:p><w:r><w:drawing><wp:inline><wp:extent cx="3302000" cy="2286000"/><wp:docPr id="1" name="graph"/>'
             '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>'
             '<pic:nvPicPr><pic:cNvPr id="1" name="graph.png"/><pic:cNvPicPr/></pic:nvPicPr>'
             '<pic:blipFill><a:blip r:embed="rIdImg1"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
             '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="3302000" cy="2286000"/></a:xfrm>'
             '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
             '</wp:inline></w:drawing></w:r></w:p>')
    body = "".join(img_p if k == "img" else run(t, k == "b") for k, t in LINES)
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
           'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
           'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
           'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
           'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
           '<w:body>%s</w:body></w:document>' % body)
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rIdImg1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/graph.png"/></Relationships>',
        "word/document.xml": doc,
    }
    with zipfile.ZipFile(os.path.join(HERE, "de-mau.docx"), "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(name, content)
        z.writestr("word/media/graph.png", png)


if __name__ == "__main__":
    png = graph_png()
    make_pdf(png)
    make_docx(png)
    print("Đã tạo data/demo/de-mau.pdf và data/demo/de-mau.docx")
