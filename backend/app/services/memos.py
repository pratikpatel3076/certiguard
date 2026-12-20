"""Marks memos (grade sheets): issuing, rendering, reading back, comparing.

A memo is a header (name, register no., course, semester, date) plus one row
per subject (code, name, credits, marks, grade) and the SGPA. Its on-chain
fingerprint covers the header AND every subject row, so changing a single
grade or mark breaks it. Verification finds each issued subject code in the
OCR text and checks that row's marks and grade, so the exact subject that
was changed is named.
"""
import csv
import hashlib
import io
import json
import re
from io import BytesIO

import qrcode
from PIL import Image, ImageDraw

from app import config
from app.services.certificates import (FIELD_LABEL_FONT, FIELD_VALUE_FONT, GOLD, GREY, NAVY,
                                       _collapse, _font, extract_fields, normalise, parse_date,
                                       same_value, verify_url)

DOC_TYPE = "memo"

# 10-point scale used by most Indian universities. F and Ab earn 0 points but
# their credits still count, so they pull the SGPA down.
GRADE_POINTS = {"O": 10, "A+": 9, "A": 8, "B+": 7, "B": 6, "C": 5, "P": 4, "F": 0, "AB": 0}

HEADER = {
    "student_name": "Name",
    "reg_no": "Register No",
    "course": "Course",
    "semester": "Semester",
    "issue_date": "Date of Issue",
}
SUBJECT_COLUMNS = ["subject_code", "subject_name", "credits", "marks", "grade"]
CSV_COLUMNS = list(HEADER) + SUBJECT_COLUMNS
MAX_SUBJECTS = 12


class MemoError(Exception):
    """Invalid memo input; .errors is a list of {row, field, message}."""

    def __init__(self, message, errors=None):
        super().__init__(message)
        self.errors = errors or []


# ------------------------------------------------------------ normalising --
def norm_grade(g):
    g = re.sub(r"\s+", "", str(g or "")).upper()
    return "AB" if g in ("AB", "ABSENT") else g


def norm_credits(c):
    try:
        v = float(str(c).replace(",", "."))
    except ValueError:
        return str(c).strip()
    return str(int(v)) if v == int(v) else f"{v:g}"


def norm_marks(m):
    s = re.sub(r"\s+", "", str(m or ""))
    return str(int(s)) if s.isdigit() else s.upper()


def compute_sgpa(subjects):
    total = sum(float(s["credits"]) for s in subjects)
    if total == 0:
        return "0.00"
    pts = sum(float(s["credits"]) * GRADE_POINTS[norm_grade(s["grade"])] for s in subjects)
    return f"{pts / total:.2f}"


def result_of(subjects):
    return "Fail" if any(norm_grade(s["grade"]) in ("F", "AB") for s in subjects) else "Pass"


def memo_hash(cert_code, header, subjects, sgpa, institution=None):
    """SHA-256 hex of the canonical JSON of the whole memo."""
    payload = {k: normalise(k, header[k]) if k != "semester" else _collapse(header[k]).upper()
               for k in HEADER}
    payload["subjects"] = sorted(
        ({"code": _collapse(s["subject_code"]).upper().replace(" ", ""),
          "name": _collapse(s["subject_name"]).upper(),
          "credits": norm_credits(s["credits"]),
          "marks": norm_marks(s["marks"]),
          "grade": norm_grade(s["grade"])} for s in subjects),
        key=lambda s: s["code"])
    payload["sgpa"] = sgpa
    payload["doc_type"] = DOC_TYPE
    payload["cert_code"] = cert_code.upper()
    payload["institution"] = _collapse(institution or config.INSTITUTION_NAME).upper()
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


# -------------------------------------------------------------- validation --
_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'\-]{1,79}$")
_REG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/\-]{2,19}$")
_CODE_RE = re.compile(r"^[A-Za-z0-9]{2,10}$")


def parse_csv(data: bytes):
    """One row per subject; rows with the same reg_no + semester form one memo.
    Returns a list of {header: {...}, subjects: [...]}; raises MemoError."""
    from datetime import date

    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise MemoError("The CSV must be UTF-8 text.") from e
    reader = csv.DictReader(io.StringIO(text))
    headers = [h.strip().lower() for h in (reader.fieldnames or [])]
    missing = [k for k in CSV_COLUMNS if k not in headers]
    if missing:
        raise MemoError(f"The CSV is missing column(s): {', '.join(missing)}. "
                        f"Expected: {', '.join(CSV_COLUMNS)}.")

    errors, memos = [], {}

    def err(row, field, msg):
        errors.append({"row": row, "field": field, "message": msg})

    for i, raw in enumerate(reader, start=2):      # row 1 is the header line
        r = {(k or "").strip().lower(): re.sub(r"\s+", " ", (v or "")).strip() for k, v in raw.items()}
        if not any(r.values()):
            continue
        if not _NAME_RE.match(r["student_name"]):
            err(i, "student_name", "Student name: letters, spaces, . ' - (2–80 characters).")
        reg = r["reg_no"].replace(" ", "").upper()
        if not _REG_RE.match(reg):
            err(i, "reg_no", "Register number: 3–20 letters or digits (/ and - allowed).")
        if not 2 <= len(r["course"]) <= 90:
            err(i, "course", "Course: 2–90 characters.")
        if not 1 <= len(r["semester"]) <= 20:
            err(i, "semester", "Semester: 1–20 characters, e.g. III or 3.")
        d = parse_date(r["issue_date"])
        if d is None:
            err(i, "issue_date", "Date of issue: use YYYY-MM-DD or DD-MM-YYYY.")
        elif not date(1950, 1, 1) <= d <= date.today():
            err(i, "issue_date", "Date of issue can't be in the future or before 1950.")
        code = r["subject_code"].replace(" ", "").upper()
        if not _CODE_RE.match(code):
            err(i, "subject_code", "Subject code: 2–10 letters or digits.")
        if not 2 <= len(r["subject_name"]) <= 30:
            err(i, "subject_name", "Subject name: 2–30 characters.")
        try:
            credits = float(r["credits"])
            if not 0 < credits <= 10:
                raise ValueError
        except ValueError:
            err(i, "credits", "Credits: a number from 0.5 to 10.")
        if not (r["marks"].isdigit() and 0 <= int(r["marks"]) <= 100):
            err(i, "marks", "Marks: a whole number from 0 to 100.")
        grade = norm_grade(r["grade"])
        if grade not in GRADE_POINTS:
            err(i, "grade", f"Grade must be one of {', '.join(g if g != 'AB' else 'Ab' for g in GRADE_POINTS)}.")

        key = (reg, r["semester"].upper())
        header = {"student_name": r["student_name"], "reg_no": reg, "course": r["course"],
                  "semester": r["semester"], "issue_date": d}
        memo = memos.setdefault(key, {"header": header, "subjects": [], "first_row": i})
        for k in ("student_name", "course", "issue_date"):
            if memo["header"][k] != header[k]:
                err(i, k, f"Doesn't match row {memo['first_row']} for the same student and semester.")
        if any(s["subject_code"] == code for s in memo["subjects"]):
            err(i, "subject_code", f"Subject {code} appears twice for this student and semester.")
        memo["subjects"].append({"subject_code": code, "subject_name": r["subject_name"],
                                 "credits": norm_credits(r["credits"]), "marks": norm_marks(r["marks"]),
                                 "grade": grade})

    if not memos and not errors:
        raise MemoError("The CSV has no data rows.")
    for memo in memos.values():
        if len(memo["subjects"]) > MAX_SUBJECTS:
            err(memo["first_row"], "subject_code", f"At most {MAX_SUBJECTS} subjects per memo.")
    if len(memos) > config.MAX_BATCH_SIZE:
        raise MemoError(f"At most {config.MAX_BATCH_SIZE} memos per batch.")
    if errors:
        raise MemoError("Some memo rows are invalid; nothing was issued.", errors)
    out = []
    for memo in memos.values():
        memo["sgpa"] = compute_sgpa(memo["subjects"])
        out.append(memo)
    return out


# --------------------------------------------------------------- rendering --
MW, MH = 1240, 1754
HDR_X, HDR_Y0, HDR_GAP, HDR_SIZE = 110, 320, 60, 34
TBL_Y0, ROW_H, ROW_SIZE, TH_SIZE = 720, 64, 30, 22
# "points" (grade points, derived from the grade) is printed too, as on real
# memos: it lets a misread grade letter be confirmed by its points.
COLS = {"subject_code": 100, "subject_name": 230, "credits": 805, "marks": 910,
        "grade": 1000, "points": 1095}
# Numbers and grades use Arial (Verdana's 5 reads as S; measured best of
# Arial/Tahoma/Segoe UI/Verdana); names use Verdana (Arial's I reads as l).
NUM_FONT, GRADE_FONT = "arial.ttf", "arialbd.ttf"
NUM_COLS = ("credits", "marks", "points")
COL_TITLES = {"subject_code": "Code", "subject_name": "Subject", "credits": "Credits",
              "marks": "Marks", "grade": "Grade", "points": "GP"}


def _grade_text(g):
    return "Ab" if g == "AB" else g


def _cell_font(key):
    if key in NUM_COLS:
        return _font(NUM_FONT, ROW_SIZE)
    return _font(GRADE_FONT if key == "grade" else FIELD_VALUE_FONT, ROW_SIZE)


def _cell(subject, key):
    if key == "grade":
        return _grade_text(subject["grade"])
    if key == "points":
        return str(GRADE_POINTS[norm_grade(subject["grade"])])
    return str(subject[key])


def render_memo(cert_code, header, subjects, sgpa, institution=None):
    institution = institution or config.INSTITUTION_NAME
    img = Image.new("RGB", (MW, MH), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([30, 30, MW - 30, MH - 30], outline=NAVY, width=5)
    d.rectangle([46, 46, MW - 46, MH - 46], outline=GOLD, width=2)

    def centred(y, text, f, fill=NAVY):
        d.text(((MW - d.textlength(text, font=f)) / 2, y), text, font=f, fill=fill)

    centred(90, institution, _font("timesbd.ttf", 50))
    centred(165, "Memorandum of Grades", _font("timesi.ttf", 38), GOLD)
    centred(225, "Results of the end-of-term examinations", _font("times.ttf", 28), GREY)

    label_f, value_f = _font(FIELD_LABEL_FONT, HDR_SIZE), _font(FIELD_VALUE_FONT, HDR_SIZE)
    y = HDR_Y0
    for key, label in HEADER.items():
        value = header[key]
        if key == "issue_date":
            dt = parse_date(value)
            value = dt.strftime("%d-%m-%Y") if dt else str(value)
        d.text((HDR_X, y), f"{label}:", font=label_f, fill=NAVY)
        d.text((HDR_X + d.textlength(f"{label}:", font=label_f) + 16, y), str(value), font=value_f, fill=NAVY)
        y += HDR_GAP

    # QR code bottom right, below the table.
    qr = qrcode.QRCode(box_size=8, border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(verify_url(cert_code))
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB").resize((230, 230), Image.NEAREST)
    qx, qy = MW - 110 - 230, MH - 120 - 230 - 30
    img.paste(qr_img, (qx, qy))
    id_f = _font("arialbd.ttf", 22)
    id_text = f"Memo ID: {cert_code}"
    d.text((qx + 115 - d.textlength(id_text, font=id_f) / 2, qy + 238), id_text, font=id_f, fill=NAVY)

    # Subject table: horizontal rules only (vertical lines confuse OCR).
    th_f, td_f = _font(FIELD_LABEL_FONT, TH_SIZE), _font(FIELD_VALUE_FONT, ROW_SIZE)
    for key, x in COLS.items():
        d.text((x, TBL_Y0 - ROW_H), COL_TITLES[key], font=th_f, fill=NAVY)
    d.line([HDR_X, TBL_Y0 - 10, MW - HDR_X, TBL_Y0 - 10], fill=NAVY, width=2)
    for i, s in enumerate(subjects):
        ry = TBL_Y0 + i * ROW_H
        for key, x in COLS.items():
            d.text((x, ry), _cell(s, key), font=_cell_font(key), fill=NAVY)
    end = TBL_Y0 + len(subjects) * ROW_H
    d.line([HDR_X, end, MW - HDR_X, end], fill=NAVY, width=2)

    d.text((HDR_X, end + 30), "SGPA:", font=label_f, fill=NAVY)
    d.text((HDR_X + d.textlength("SGPA:", font=label_f) + 16, end + 30), sgpa, font=value_f, fill=NAVY)
    d.text((HDR_X, end + 30 + HDR_GAP), "Result:", font=label_f, fill=NAVY)
    d.text((HDR_X + d.textlength("Result:", font=label_f) + 16, end + 30 + HDR_GAP),
           result_of(subjects), font=value_f, fill=NAVY)

    d.line([HDR_X, MH - 170, HDR_X + 330, MH - 170], fill=GREY, width=2)
    d.text((HDR_X, MH - 158), "Controller of Examinations", font=_font("arial.ttf", 22), fill=GREY)
    return img


def paint_over(img, subjects, where, new_value):
    """Forge one value the way a person would: white it out and retype it.
    where = ("row", index, column) | ("sgpa",) | ("header", key)."""
    img = img.copy()
    d = ImageDraw.Draw(img)
    if where[0] == "row":
        _, i, col = where
        x, y = COLS[col], TBL_Y0 + i * ROW_H
        right = min([v for v in COLS.values() if v > x], default=MW - 60) - 8
        d.rectangle([x - 3, y - 3, right, y + ROW_SIZE + 12], fill="white")
        d.text((x, y), _grade_text(new_value) if col == "grade" else str(new_value),
               font=_cell_font(col), fill=NAVY)
        if col == "grade" and norm_grade(new_value) in GRADE_POINTS:   # a careful forger fixes GP too
            px = COLS["points"]
            d.rectangle([px - 3, y - 3, MW - 50, y + ROW_SIZE + 12], fill="white")
            d.text((px, y), str(GRADE_POINTS[norm_grade(new_value)]),
                   font=_cell_font("points"), fill=NAVY)
        return img
    label_f, value_f = _font(FIELD_LABEL_FONT, HDR_SIZE), _font(FIELD_VALUE_FONT, HDR_SIZE)
    if where[0] == "sgpa":
        label, y = "SGPA:", TBL_Y0 + len(subjects) * ROW_H + 30
    else:
        key = where[1]
        label, y = f"{HEADER[key]}:", HDR_Y0 + HDR_GAP * list(HEADER).index(key)
    x = HDR_X + d.textlength(label, font=label_f) + 16
    d.rectangle([x - 3, y - 3, 860, y + HDR_SIZE + 14], fill="white")
    d.text((x, y), str(new_value), font=value_f, fill=NAVY)
    return img


def render_bytes(cert_code, header, subjects, sgpa, fmt="PDF", institution=None):
    img = render_memo(cert_code, header, subjects, sgpa, institution)
    buf = BytesIO()
    img.save(buf, format="PDF" if fmt.upper() == "PDF" else "PNG", resolution=150)
    return buf.getvalue()


# ---------------------------------------------------------- reading back --
_FOLD = str.maketrans({"O": "0", "I": "1", "L": "1", "S": "5", "Z": "2", "B": "8", "G": "6"})
_DIGITS = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0", "I": "1", "l": "1", "|": "1",
                         "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2", "G": "6", "g": "9"})
_SEM_RE = re.compile(r"^\W*semester\s*[:;.,\-]*\s*(?P<v>.+?)\s*$", re.I)
_SGPA_RE = re.compile(r"SGPA\s*[:;.,\-]*\s*(\d+\s*[.,]\s*\d{1,2})", re.I)


def _fold(s):
    return re.sub(r"[^A-Z0-9]", "", s.upper().replace("$", "S")).translate(_FOLD)


def _num(tok):
    return re.sub(r"[^0-9.]", "", tok.translate(_DIGITS).replace(",", ".")).strip(".")


def _same_credits(read, issued):
    """Scans often lose the decimal point ("1.5" -> "15"); no subject has 15
    credits, so compare the digits."""
    return re.sub(r"\D", "", read) == re.sub(r"\D", "", norm_credits(issued))


def _read_grade(tok):
    """OCR'd grade token -> grade, or None. A round O is often read as 0, oO,
    Q or D; A+ as AT+ or A4."""
    g = tok.upper().replace("T+", "+").strip(".,:;|'\"`")
    if re.fullmatch(r"[0OQD]{1,2}", g):
        return "O"
    g = re.sub(r"[^A-Z+4]", "", g)
    if len(g) == 2 and g[0] == g[1]:                   # "Cc": one letter read twice
        g = g[0]
    g = {"A4": "A+", "AT": "A+", "B4": "B+", "BT": "B+"}.get(g, g)
    return g if g in GRADE_POINTS else None


_VALID_POINTS = {str(v) for v in GRADE_POINTS.values()}


def _marks_value(tok):
    m = _num(tok)
    if not m.isdigit():
        return None
    if len(m) == 3 and m != "100":                     # marks are at most 100: a stray mark got attached
        m = m[:2]
    return norm_marks(m)


def _parse_row(line, code, name):
    """Credits, marks, grade and grade points of one subject row.

    The issued record says how many words the subject name has, so the row is
    split as: code, <name words>, credits, marks, grade, points. If the rest
    isn't exactly four tokens the row counts as unread (never as changed).
    Individual values that can't be read are None."""
    toks = [t for t in line.split() if re.search(r"[A-Za-z0-9+]", t)]
    start = next((i for i, t in enumerate(toks) if _fold(code) in _fold(t)), None)
    if start is None:
        return None
    rest = toks[start + 1 + len(name.split()):]
    if len(rest) == 3:                                 # grade and points merged: "F0", "O10"
        m = re.fullmatch(r"([A-Za-z0]\+?)(10|[0O]|[4-9])", rest[-1])
        if m:
            rest[-1:] = [m.group(1), m.group(2)]
    if len(rest) != 4:
        return None
    credits, marks, grade, points = rest
    p = _num(points)
    return {"credits": norm_credits(_num(credits)) or None,
            "marks": _marks_value(marks),
            "grade": _read_grade(grade),
            "points": p if p in _VALID_POINTS else None,
            # Was each token printed cleanly? A forger types real digits and
            # real grades; a disagreeing token full of OCR noise ("9g", "[a]",
            # "=O") is a misread, so it counts as unread instead of changed.
            "clean": {"credits": bool(re.fullmatch(r"\d{1,2}([.,]\d)?", credits)),
                      "marks": bool(re.fullmatch(r"\d{1,3}", marks)),
                      # a round O grade is read as O, 0, oO or OO
                      "grade": bool(re.fullmatch(r"(O|0|oO|Oo|OO|A\+|A|B\+|B|C|P|F|Ab|AB)", grade)),
                      "points": bool(re.fullmatch(r"\d{1,2}", points))}}


MEMO_OCR_WIDTH = 1600


def prepare(image):
    """Scale every memo to the width the layout was tuned for, and straighten it."""
    import cv2
    from app.services.ocr import deskew
    h, w = image.shape[:2]
    if w != MEMO_OCR_WIDTH:
        f = MEMO_OCR_WIDTH / w
        image = cv2.resize(image, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC if f > 1 else cv2.INTER_AREA)
    return deskew(image)


class MemoScan:
    """One OCR pass over a prepared memo: the text and every word's box."""

    def __init__(self, prepared, thresh, data):
        self.prepared, self.thresh, self.data = prepared, thresh, data


def memo_text(image):
    """OCR tuned for memos: read as one block (psm 6) so each table row stays
    on one line. Returns (text, MemoScan); the scan's word boxes let unread
    cells get a second look without another full OCR pass."""
    import pytesseract
    from PIL import Image as PILImage
    from app.services.ocr import OCRError, binarize
    prepared = prepare(image)
    thresh = binarize(prepared)
    try:
        data = pytesseract.image_to_data(PILImage.fromarray(thresh), config="--psm 6",
                                         output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractNotFoundError as e:
        raise OCRError("Tesseract OCR is not installed or not found.") from e
    lines, order = {}, []
    for i, word in enumerate(data["text"]):
        if not word.strip():
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        if key not in lines:
            lines[key] = []
            order.append(key)
        lines[key].append(word)
    text = "\n".join(" ".join(lines[k]) for k in order)
    return text, MemoScan(prepared, thresh, data)


_CELL_WHITELIST = {"credits": "0123456789.", "marks": "0123456789",
                   "grade": "OABCPFb+", "points": "0123456789"}


def _reread_cells(scan, subjects, rows):
    """Second look at subject rows the block OCR couldn't fully read (a lone
    F or O grade is a weak spot and can garble the whole row). Each row is
    found by its subject code's word box; every missing cell is cropped and
    read on its own, limited to the characters that cell can hold."""
    import pytesseract
    from PIL import Image as PILImage

    def incomplete(code):
        r = rows.get(code)
        return r is None or any(r[k] is None for k in ("credits", "marks", "grade", "points"))

    need = {s["subject_code"] for s in subjects if incomplete(s["subject_code"])}
    if not need:
        return
    thresh, data = scan.thresh, scan.data
    scale = scan.prepared.shape[1] / MW
    order = ["credits", "marks", "grade", "points"]
    for i, word in enumerate(data["text"]):
        code = next((c for c in need if _fold(word) == _fold(c)), None)
        if code is None:
            continue
        need.discard(code)
        top, h, left = data["top"][i], data["height"][i], data["left"][i]
        row = rows.get(code) or {"credits": None, "marks": None, "grade": None, "points": None,
                                 "clean": {k: False for k in order}}
        for j, col in enumerate(order):
            if row[col] is not None:
                continue
            right = COLS[order[j + 1]] if j + 1 < len(order) else MW - 60
            x0 = int(left + (COLS[col] - COLS["subject_code"] - 12) * scale)
            x1 = int(left + (right - COLS["subject_code"] - 12) * scale)
            crop = thresh[max(top - 10, 0):top + h + 12, max(x0, 0):x1]
            if crop.size == 0:
                continue
            txt = pytesseract.image_to_string(
                PILImage.fromarray(crop), config=f"--psm 7 -c tessedit_char_whitelist={_CELL_WHITELIST[col]}").strip()
            if col == "grade":
                val, ok = _read_grade(txt), bool(re.fullmatch(r"(O|A\+|A|B\+|B|C|P|F|Ab)", txt))
            elif col == "marks":
                val, ok = _marks_value(txt), bool(re.fullmatch(r"\d{1,3}", txt))
            elif col == "credits":
                val, ok = norm_credits(txt) if txt else None, bool(re.fullmatch(r"\d{1,2}(\.\d)?", txt))
            else:
                val = txt if txt in _VALID_POINTS else None
                ok = val is not None
            if val:
                row[col], row["clean"][col] = val, ok
        rows[code] = row


def read_memo(ocr_text, subjects):
    """Read the header, SGPA and each issued subject's row from OCR text."""
    header = {k: v for k, v in extract_fields(ocr_text).items() if k in HEADER}
    header["semester"] = None
    lines = ocr_text.splitlines()
    for line in lines:
        m = _SEM_RE.match(line)
        if m:
            header["semester"] = m.group("v").strip(" |'\"`")
            break
    m = _SGPA_RE.search(ocr_text)
    sgpa = re.sub(r"\s+", "", m.group(1)).replace(",", ".") if m else None

    rows = {}
    folded = [(_fold(line), line) for line in lines]
    for s in subjects:
        code = _fold(s["subject_code"])
        rows[s["subject_code"]] = None
        for f, line in folded:
            if f.startswith(code) or code in f[:len(code) + 2]:
                rows[s["subject_code"]] = _parse_row(line, s["subject_code"], s["subject_name"])
                break
    return header, sgpa, rows


def _grade_state(got, issued):
    """'match', 'mismatch' or None (unread). The grade letter and the grade
    points are judged separately: a cleanly read value that differs from the
    record, in either, is a change. Otherwise the letter (or, if the letter is
    unreadable, the points) must match."""
    issued = norm_grade(issued)
    clean = got["clean"]
    pts = None if got["points"] is None else got["points"] == str(GRADE_POINTS[issued])
    letter = None if got["grade"] is None else got["grade"] == issued
    if got["grade"] and got["points"] and str(GRADE_POINTS[got["grade"]]) != got["points"]:
        # The letter contradicts its own printed points. If both still differ
        # from the record it was changed; if one agrees, it's a misread.
        return "mismatch" if letter is False and pts is False else None
    if (pts is False and clean["points"]) or (letter is False and clean["grade"]):
        return "mismatch"
    if letter or (letter is None and pts):
        return "match"
    return None


def _number_state(read, issued, same=lambda a, b: a == b):
    """'match', 'mismatch' or None. Fewer digits than issued means OCR dropped
    one ("93" -> "9"): unread, not changed. A forged value keeps its length."""
    if read is None:
        return None
    if same(read, issued):
        return "match"
    if len(re.sub(r"\D", "", read)) < len(re.sub(r"\D", "", issued)):
        return None
    return "mismatch"


def _trust(state, clean):
    """A mismatch read from a noisy token is treated as unread."""
    return None if state == "mismatch" and not clean else state


def _check(key, label, read, state, note=None):
    """state: 'match' | 'mismatch' | None (couldn't be read)."""
    return {"key": key, "label": label, "read": read, "match": state == "match",
            "readable": state is not None, "note": note}


def compare(ocr_text, header, subjects, sgpa, scan=None):
    """Field checks for a memo: the header, one row per subject, the SGPA.
    `read` is only what was printed (the issued value is never returned).
    `scan` (from memo_text) enables a second look at unread cells."""
    r_header, r_sgpa, r_rows = read_memo(ocr_text, subjects)
    if scan is not None:
        # Second look, cell by cell, for a number with a dropped digit ("93" -> "9")
        # and for one that disagrees with the record but came from a noisy token
        # ("8&8"): reading the cell alone settles whether it was really changed.
        for s in subjects:
            got = r_rows.get(s["subject_code"])
            if not got:
                continue
            for col, issued, same in (("marks", norm_marks(s["marks"]), None),
                                      ("credits", norm_credits(s["credits"]), _same_credits)):
                state = _number_state(got[col], issued, same) if same else _number_state(got[col], issued)
                if state is None or (state == "mismatch" and not got["clean"][col]):
                    got[col] = None
            # a grade letter that contradicts its own printed points ("C" with 0 GP)
            # is usually a misread F: read the grade cell on its own
            if got["grade"] and got["points"] and str(GRADE_POINTS[got["grade"]]) != got["points"]:
                got["grade"] = None
        _reread_cells(scan, subjects, r_rows)
    out = []
    for key, label in HEADER.items():
        read = r_header.get(key)
        if read is None:
            out.append(_check(key, label, None, None))
            continue
        if key == "semester":
            same = _collapse(read).upper() == _collapse(header[key]).upper()
        else:
            same = same_value(key, read, header[key])
        out.append(_check(key, label, read, "match" if same else "mismatch"))

    for s in subjects:
        key, label = f"subject:{s['subject_code']}", f"{s['subject_code']} {s['subject_name']}"
        got = r_rows.get(s["subject_code"])
        if got is None:
            out.append(_check(key, label, None, None, "Row couldn't be read"))
            continue
        clean = got["clean"]
        parts = {
            "Credits": _trust(_number_state(got["credits"], norm_credits(s["credits"]), _same_credits),
                              clean["credits"]),
            "Marks": _trust(_number_state(got["marks"], norm_marks(s["marks"])), clean["marks"]),
            "Grade": _grade_state(got, s["grade"]),
        }
        bad = [k for k, v in parts.items() if v == "mismatch"]
        unread = [k for k, v in parts.items() if v is None]
        state = "mismatch" if bad else (None if unread else "match")
        note = (f"{' and '.join(bad)} doesn't match" if bad else
                f"{' and '.join(unread)} couldn't be read" if unread else None)
        grade = _grade_text(got["grade"]) if got["grade"] else "?"
        read = (f"Credits {got['credits'] or '?'} · Marks {got['marks'] or '?'} · "
                f"Grade {grade} ({got['points'] or '?'} GP)")
        out.append(_check(key, label, read, state, note))

    out.append(_check("sgpa", "SGPA", r_sgpa,
                      None if r_sgpa is None else ("match" if r_sgpa == sgpa else "mismatch")))
    return out


def load_subjects(cert):
    return json.loads(cert.subjects or "[]")


def memo_header(cert):
    return {k: getattr(cert, k) for k in HEADER}
