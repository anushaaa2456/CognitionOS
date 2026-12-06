from dataclasses import dataclass
import re


@dataclass(frozen=True)
class ExtractedPyqQuestion:
    question_label: str
    question_text: str
    marks: int
    question_format: str
    cognitive_type: str
    is_optional_alternative: bool = False


_TOP_Q_RE = re.compile(
    r"^(?:Q(?:uestion)?\s*\.?\s*(\d{1,2})[.):]?|(\d{1,2})[.)])\s*(.*)$",
    re.IGNORECASE,
)
_INLINE_SUB_RE = re.compile(r"^\(?([a-z])\)\s*(.+)$", re.IGNORECASE)
_ROMAN_RE = re.compile(r"^\(?((?:ix|iv|v?i{1,3}|x))\)\s*(.+)$", re.IGNORECASE)
_HEADER_FOOTER_NOISE_RE = re.compile(
    r"^(?:page\s*\d+(?:\s*of\s*\d+)?|\d{1,2}|p\.?\s*t\.?\s*o\.?)$",
    re.IGNORECASE,
)
_MARKS_PATTERNS = [
    re.compile(r"[\[(](\d{1,2})\s*(?:marks?|mks?|m)[\])]", re.IGNORECASE),
    re.compile(r"[\[(](\d{1,2})[\])]\s*$"),
    re.compile(r"[-–]\s*(\d{1,2})\s*(?:marks?|mks?|m)\b", re.IGNORECASE),
]


def extract_ordered_page_text(page) -> str:
    """
    Extract text from a PyMuPDF fitz.Page while respecting two-column exam layouts
    and filtering running headers/footers.
    """
    blocks = page.get_text("blocks") or []
    rect = page.rect
    page_w = float(rect.width)
    page_h = float(rect.height)

    cleaned_blocks: list[tuple[float, float, float, float, str]] = []
    for b in blocks:
        if len(b) < 7 or b[6] != 0:
            continue
        x0, y0, x1, y1, raw_txt = float(b[0]), float(b[1]), float(b[2]), float(b[3]), str(b[4]).strip()
        if not raw_txt:
            continue
        is_edge = y1 < page_h * 0.05 or y0 > page_h * 0.94
        if is_edge and _HEADER_FOOTER_NOISE_RE.match(raw_txt):
            continue
        cleaned_blocks.append((x0, y0, x1, y1, raw_txt))

    if not cleaned_blocks:
        return ""

    mid_x = page_w * 0.50
    left_blocks = [b for b in cleaned_blocks if b[2] <= mid_x + 14]
    right_blocks = [b for b in cleaned_blocks if b[0] >= mid_x - 14]
    spanning = [b for b in cleaned_blocks if b not in left_blocks and b not in right_blocks]

    is_two_column = False
    if len(left_blocks) >= 2 and len(right_blocks) >= 2:
        left_max_y = max(b[3] for b in left_blocks)
        right_min_y = min(b[1] for b in right_blocks)
        right_max_y = max(b[3] for b in right_blocks)
        left_min_y = min(b[1] for b in left_blocks)
        # True column overlap vertically
        if right_min_y < left_max_y and left_min_y < right_max_y:
            is_two_column = True

    if is_two_column:
        col_top = min(min(b[1] for b in left_blocks), min(b[1] for b in right_blocks))
        top_span = sorted([b for b in spanning if b[3] <= col_top + 6], key=lambda b: (b[1], b[0]))
        bot_span = sorted([b for b in spanning if b[3] > col_top + 6], key=lambda b: (b[1], b[0]))
        left_sorted = sorted(left_blocks, key=lambda b: (b[1], b[0]))
        right_sorted = sorted(right_blocks, key=lambda b: (b[1], b[0]))
        ordered = top_span + left_sorted + right_sorted + bot_span
    else:
        ordered = sorted(cleaned_blocks, key=lambda b: (round(b[1] / 6.0), b[0]))

    return "\n".join(b[4] for b in ordered)


def _extract_marks_and_clean(text: str) -> tuple[int, str]:
    marks = 10
    cleaned = text.strip()
    for pat in _MARKS_PATTERNS:
        m = pat.search(cleaned)
        if m:
            val = int(m.group(1))
            if 1 <= val <= 50:
                marks = val
                cleaned = pat.sub("", cleaned).strip(" .:-")
                break
    return marks, cleaned


def _classify_question(text: str, marks: int) -> tuple[str, str]:
    lower = text.lower()
    if any(w in lower for w in ("define ", "state ", "what is ", "list ")):
        return "Short Answer", "definition"
    if any(w in lower for w in ("derive ", "prove ", "show that")):
        return "Long Derivation", "application"
    if any(w in lower for w in ("calculate", "compute", "find ", "evaluate", "determine", "solve", "given")):
        return "Numerical", ("numerical" if marks <= 10 else "application")
    return "Short Answer", "conceptual"


def segment_nested_pyq_questions(full_text: str) -> list[ExtractedPyqQuestion]:
    """
    Parse exam papers with top-level questions (Q1., 2)), lettered subquestions ((a), (b)),
    nested Roman sub-subquestions ((i), (ii)), shared stems, and OR-choice blocks.
    """
    raw_lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]
    if not raw_lines:
        return []

    has_roman_ii = any(re.search(r"\(ii\)|ii\)", ln, re.IGNORECASE) for ln in raw_lines)

    # Hierarchical accumulator
    blocks: list[dict] = []
    cur_top: dict | None = None
    cur_sub: dict | None = None
    cur_roman: dict | None = None
    next_is_or = False

    def _start_top(q_num: str, text: str) -> None:
        nonlocal cur_top, cur_sub, cur_roman, next_is_or
        cur_top = {
            "label": f"Q{q_num}",
            "stem_lines": [text] if text else [],
            "subs": [],
            "is_or": next_is_or,
        }
        next_is_or = False
        cur_sub = None
        cur_roman = None
        blocks.append(cur_top)

    def _start_sub(sub_lbl: str, text: str) -> None:
        nonlocal cur_top, cur_sub, cur_roman
        if cur_top is None:
            _start_top("1", "")
        cur_sub = {
            "label": f"({sub_lbl.lower()})",
            "stem_lines": [text] if text else [],
            "romans": [],
        }
        cur_roman = None
        cur_top["subs"].append(cur_sub)

    def _start_roman(rom_lbl: str, text: str) -> None:
        nonlocal cur_sub, cur_roman
        if cur_sub is None:
            _start_sub("a", "")
        cur_roman = {
            "label": f"({rom_lbl.lower()})",
            "lines": [text] if text else [],
        }
        cur_sub["romans"].append(cur_roman)

    for ln in raw_lines:
        if ln.strip().upper() == "OR":
            next_is_or = True
            continue

        top_m = _TOP_Q_RE.match(ln)
        if top_m:
            q_num = top_m.group(1) or top_m.group(2)
            rest = (top_m.group(3) or "").strip()
            # Handle inline `1. (a) ...` or `Q1. (a) ...`
            _start_top(q_num, "")
            sub_in_top = _INLINE_SUB_RE.match(rest)
            if sub_in_top and len(sub_in_top.group(1)) == 1:
                _start_sub(sub_in_top.group(1), sub_in_top.group(2).strip())
            elif rest:
                cur_top["stem_lines"].append(rest)
            continue

        rom_m = _ROMAN_RE.match(ln)
        if rom_m:
            rom_tok = rom_m.group(1).lower()
            is_ambiguous_i = rom_tok == "i"
            # Treat 'i' as Roman if inside a lettered subquestion (not 'h') or document uses '(ii)'
            treat_as_roman = (
                not is_ambiguous_i
                or (cur_sub is not None and cur_sub["label"] != "(h)")
                or has_roman_ii
            )
            if treat_as_roman and cur_top is not None:
                _start_roman(rom_tok, rom_m.group(2).strip())
                continue

        sub_m = _INLINE_SUB_RE.match(ln)
        if sub_m and cur_top is not None:
            _start_sub(sub_m.group(1), sub_m.group(2).strip())
            continue

        # Continuation line (ignore exam title/instructions before the first question)
        if cur_roman is not None:
            cur_roman["lines"].append(ln)
        elif cur_sub is not None:
            cur_sub["stem_lines"].append(ln)
        elif cur_top is not None:
            cur_top["stem_lines"].append(ln)

    if not blocks and raw_lines:
        _start_top("1", " ".join(raw_lines))

    # Flatten hierarchical blocks into leaf ExtractedPyqQuestion entries with inherited stem context
    output: list[ExtractedPyqQuestion] = []
    for blk in blocks:
        top_stem = " ".join(blk["stem_lines"]).strip()
        is_or = blk["is_or"]
        if not blk["subs"]:
            if not top_stem:
                continue
            marks, clean_txt = _extract_marks_and_clean(top_stem)
            fmt, cog = _classify_question(clean_txt, marks)
            output.append(
                ExtractedPyqQuestion(
                    question_label=blk["label"],
                    question_text=f"[{blk['label']}] {clean_txt}",
                    marks=marks,
                    question_format=fmt,
                    cognitive_type=cog,
                    is_optional_alternative=is_or,
                )
            )
            continue

        for sub in blk["subs"]:
            sub_stem = " ".join(sub["stem_lines"]).strip()
            if not sub["romans"]:
                combined = f"{top_stem} — {sub_stem}".strip(" —") if top_stem else sub_stem
                marks, clean_txt = _extract_marks_and_clean(combined)
                fmt, cog = _classify_question(clean_txt, marks)
                lbl = f"{blk['label']}{sub['label']}"
                output.append(
                    ExtractedPyqQuestion(
                        question_label=lbl,
                        question_text=f"[{lbl}] {clean_txt}",
                        marks=marks,
                        question_format=fmt,
                        cognitive_type=cog,
                        is_optional_alternative=is_or,
                    )
                )
            else:
                for rom in sub["romans"]:
                    rom_txt = " ".join(rom["lines"]).strip()
                    parts = [p for p in (top_stem, sub_stem, rom_txt) if p]
                    combined = " — ".join(parts)
                    marks, clean_txt = _extract_marks_and_clean(combined)
                    fmt, cog = _classify_question(clean_txt, marks)
                    lbl = f"{blk['label']}{sub['label']}{rom['label']}"
                    output.append(
                        ExtractedPyqQuestion(
                            question_label=lbl,
                            question_text=f"[{lbl}] {clean_txt}",
                            marks=marks,
                            question_format=fmt,
                            cognitive_type=cog,
                            is_optional_alternative=is_or,
                        )
                    )

    return output
