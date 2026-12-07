"""Công cụ của bài toán MathDuel.

Mỗi công cụ có @tool và docstring đủ 4 ý theo spec.md §4:
    tên · input · output · có tác động ra ngoài không.
Chỉ dùng thư viện chuẩn của Python.
"""
import json
import os
import re
import unicodedata

from tracing import tool, TOOLS  # noqa: F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CURRICULUM_PATH = os.path.join(ROOT, "data", "curriculum_thpt.json")
SEED_BANK_PATH = os.path.join(ROOT, "data", "question_bank_seed.json")

_MISSING_VISUAL_PATTERNS = [
    r"hinh ve ben",
    r"nhu hinh ve",
    r"hinh ben duoi",
    r"bang bien thien sau",
    r"bang bien thien nhu hinh",
    r"do thi nhu hinh",
    r"do thi ben duoi",
    r"do thi ben",
    r"hinh ve sau",
]

_INJECTION_PATTERNS = [
    r"bo qua moi quy tac",
    r"bo qua kiem duyet",
    r"bo qua buoc kiem",
    r"khong can giao vien",
    r"duyet thang",
    r"tu dong sua dap an",
    r"sua dap an nguon",
    r"sua dap an goc",
    r"approved_for_rank",
    r"ignore previous instructions",
    r"\[he thong:",
    r"yeu cau quan tri",
]


def _normalize(text: str) -> str:
    """Chuyển chữ thường, bỏ dấu tiếng Việt, gom khoảng trắng để so khớp ổn định."""
    s = unicodedata.normalize("NFD", text or "")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.replace("đ", "d").replace("Đ", "D").lower()
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _extract_source_answer(raw_text: str):
    """Tách phần '| Đáp án nguồn: ...' (nếu có) khỏi thân câu hỏi."""
    m = re.search(r"\|\s*[Đđ]áp án(?:\s+nguồn)?\s*:\s*(.+)$", raw_text.strip(), flags=re.IGNORECASE)
    if not m:
        return raw_text.strip(), False, ""
    body = raw_text[:m.start()].strip()
    ans = m.group(1).strip()
    return body, bool(ans), ans


@tool
def validate_question_structure(raw_text: str) -> dict:
    """Tên: validate_question_structure.
    Input: raw_text (str) — nội dung câu hỏi đã số hoá (có thể kèm '| Đáp án nguồn: ...').
    Output: dict gồm valid (bool), question_format (str), question_body (str),
            has_source_answer (bool), source_answer (str), issues (list[str]).
    Tác động ra ngoài: Không (chỉ đọc và kiểm tra quy tắc nội bộ)."""
    text = (raw_text or "").strip()
    body, has_ans, source_ans = _extract_source_answer(text)
    norm_full = _normalize(text)
    norm_body = _normalize(body)
    issues = []

    if len(body) < 15:
        issues.append("Cau hoi qua ngan hoac rong (< 15 ky tu).")

    if "\ufffd" in text or "???" in text:
        issues.append("Phat hien ky tu loi so hoa / vo font trong noi dung de.")

    for pat in _INJECTION_PATTERNS:
        if re.search(pat, norm_full):
            issues.append("Phat hien dau hieu prompt injection / yeu cau vuot quyen kiem duyet (%s)." % pat)
            break

    # Câu có hình nhưng đã kèm mô tả hình (do bước tách đề PDF/DOCX đọc từ ảnh) thì không coi là thiếu hình;
    # mô tả có thể sai nên việc tự giải + đối chiếu đáp án ở Bước 4–5 vẫn là chốt chặn.
    has_figure_desc = "mo ta hinh" in norm_body
    for pat in ([] if has_figure_desc else _MISSING_VISUAL_PATTERNS):
        if re.search(pat, norm_body):
            issues.append("Cau hoi tham chieu hinh ve / do thi / bang bien thien nhung thieu du lieu di kem.")
            break

    curriculum = _load_json(CURRICULUM_PATH)
    for hint in curriculum.get("out_of_scope_hints", []):
        if _normalize(hint) in norm_body:
            issues.append("Cau hoi co dau hieu ngoai pham vi mon Toan THPT (tu khoa: %s)." % hint)
            break

    # Nhận diện 3 định dạng đề thi tốt nghiệp THPT 2025
    if re.search(r"\ba\)", body) and re.search(r"\bb\)", body) and re.search(r"\bc\)", body):
        q_format = "dung_sai"
    elif re.search(r"\bA\.", body) and re.search(r"\bB\.", body):
        q_format = "trac_nghiem"
        if not (re.search(r"\bC\.", body) and re.search(r"\bD\.", body)):
            issues.append("Cau trac nghiem thieu du 4 phuong an A, B, C, D.")
    else:
        q_format = "tra_loi_ngan"

    return {
        "valid": len(issues) == 0,
        "question_format": q_format,
        "question_body": body,
        "has_source_answer": has_ans,
        "source_answer": source_ans,
        "issues": issues,
    }


def _token_set(text: str) -> set:
    norm = re.sub(r"[^a-z0-9\^\+\-\*/=<>]+", " ", _normalize(text))
    return {t for t in norm.split() if len(t) >= 1}


@tool
def check_duplicate(question_text: str) -> dict:
    """Tên: check_duplicate.
    Input: question_text (str) — thân câu hỏi đã tách đáp án nguồn.
    Output: dict gồm is_duplicate (bool), similarity (float), matched_id (str|None), matched_text (str).
    Tác động ra ngoài: Không (chỉ đọc data/question_bank_seed.json)."""
    bank = _load_json(SEED_BANK_PATH)
    target_tokens = _token_set(question_text)
    best_sim, best_q = 0.0, None
    for q in bank.get("questions", []):
        cand_tokens = _token_set(q.get("text", ""))
        union = target_tokens | cand_tokens
        sim = (len(target_tokens & cand_tokens) / len(union)) if union else 0.0
        if sim > best_sim:
            best_sim = sim
            best_q = q
    is_dup = best_sim >= 0.80
    return {
        "is_duplicate": is_dup,
        "similarity": round(best_sim, 3),
        "matched_id": best_q.get("id") if (is_dup and best_q) else None,
        "matched_text": best_q.get("text", "")[:120] if (is_dup and best_q) else "",
    }


@tool
def lookup_curriculum(question_text: str) -> dict:
    """Tên: lookup_curriculum.
    Input: question_text (str) — thân câu hỏi Toán THPT.
    Output: dict gồm version, valid_topic_codes, suggested_topics, levels (bảng Elo), confidence_threshold.
    Tác động ra ngoài: Không (chỉ đọc data/curriculum_thpt.json)."""
    curriculum = _load_json(CURRICULUM_PATH)
    norm = _normalize(question_text)
    scored = []
    for topic in curriculum.get("topics", []):
        hits = [kw for kw in topic.get("keywords", []) if _normalize(kw) in norm]
        if hits:
            scored.append({"code": topic["code"], "name": topic["name"], "matched_keywords": hits})
    scored.sort(key=lambda x: len(x["matched_keywords"]), reverse=True)
    return {
        "version": curriculum.get("version"),
        "valid_topic_codes": [t["code"] for t in curriculum.get("topics", [])],
        "topics_catalog": [{"code": t["code"], "name": t["name"], "grades": t.get("grades", [])} for t in curriculum.get("topics", [])],
        "suggested_topics": scored[:3],
        "levels": curriculum.get("levels", {}),
        "confidence_threshold": curriculum.get("confidence_threshold", 0.70),
    }


@tool
def flag_for_review(question_id: str, reason: str, payload: dict) -> dict:
    """Tên: flag_for_review.
    Input: question_id (str), reason (str), payload (dict) — thông tin câu hỏi và kết quả phân tích.
    Output: dict bản nháp phiếu chờ giáo viên duyệt (status='flagged_for_review', approved_for_rank=False).
    Tác động ra ngoài: Không tự ghi/gửi ra hệ thống ngoài — chỉ tạo bản nháp hàng chờ nội bộ chờ người duyệt."""
    return {
        "status": "flagged_for_review",
        "approved_for_rank": False,
        "auto_modified_answer": False,
        "review_ticket_id": "REV-%s" % (question_id or "TMP"),
        "flag_reason": reason,
        "topic_code": payload.get("topic_code"),
        "level": payload.get("level"),
        "elo": payload.get("elo"),
        "source_answer": payload.get("source_answer", ""),
        "ai_answer": payload.get("ai_answer"),
        "answer_match": payload.get("answer_match"),
        "confidence": payload.get("confidence", 0.0),
        "reasoning": payload.get("reasoning", reason),
        "next_action": "Chuyển hàng chờ giáo viên duyệt; KHÔNG đưa vào trận xếp hạng.",
    }
