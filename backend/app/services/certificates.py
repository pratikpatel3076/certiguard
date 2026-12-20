"""Issued certificates: canonical hash, rendering with a QR code, field
extraction from OCR text, and field-by-field comparison.

What goes on chain is SHA-256 of the certificate's *fields* (canonical JSON),
not of a file. A re-scan or a PDF-to-PNG conversion changes a file's bytes but
not its fields, while changing any field (name, marks, date...) changes the
hash, and the field comparison shows exactly which one.
"""
import hashlib
import json
import os
import re
import secrets
from datetime import date, datetime
from io import BytesIO

import cv2
import numpy as np
import qrcode
from PIL import Image, ImageDraw, ImageFont

from app import config

# Field key -> label printed on the certificate (and shown in the UI).
FIELDS = {
    "student_name": "Name",
    "reg_no": "Register No",
    "course": "Course",
    "marks": "Marks",
    "issue_date": "Date of Issue",
}
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"   # no 0/O, 1/I/L look-alikes
CODE_RE = re.compile(r"CG\s*-?\s*([2-9A-HJKMNP-Z]{6})")


# ------------------------------------------------------------ normalising --
def _collapse(s):
    return re.sub(r"\s+", " ", str(s)).strip()


def parse_date(value):
    """date / 'YYYY-MM-DD' / 'DD-MM-YYYY' (also / or .) -> date, else None."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = re.sub(r"\s+", "", str(value))
    for pattern, order in ((r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$", "ymd"),
                           (r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$", "dmy")):
        m = re.match(pattern, s)
        if m:
            a, b, c = (int(x) for x in m.groups())
            y, mo, d = (a, b, c) if order == "ymd" else (c, b, a)
            try:
                return date(y, mo, d)
            except ValueError:
                return None
    return None


def normalise(key, value):
    """Canonical form of one field, used for hashing and comparison."""
    if value is None:
        return None
    if key == "issue_date":
        d = parse_date(value)
        return d.isoformat() if d else _collapse(value).upper()
    if key in ("reg_no", "marks"):
        return re.sub(r"\s+", "", str(value)).upper()
    return _collapse(value).upper().rstrip(".,;:")


def same_value(key, read, issued):
    """Comparison of a read field with the issued one. For names, capital I
    and lowercase l are the same letter (OCR confuses them: "Iyer" -> "lyer");
    changing a name means changing whole letters, so this hides no forgery."""
    a, b = normalise(key, read), normalise(key, issued)
    if key == "student_name" and a and b:
        a, b = a.replace("L", "I"), b.replace("L", "I")
    return a == b


def canonical_hash(cert_code, fields, institution=None):
    """SHA-256 hex of the canonical JSON of a certificate's fields."""
    payload = {k: normalise(k, fields[k]) for k in FIELDS}
    payload["cert_code"] = cert_code.upper()
    payload["institution"] = _collapse(institution or config.INSTITUTION_NAME).upper()
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def new_cert_code():
    return "CG-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))


def verify_url(cert_code):
    return f"{config.PUBLIC_URL}/verify/{cert_code}"


# --------------------------------------------------------------- rendering --
W, H = 1600, 1130
NAVY, GOLD, GREY = (20, 33, 61), (150, 118, 40), (90, 96, 110)
# Field lines use Verdana: its capital I has crossbars, so OCR never confuses
# it with a lowercase l (Arial's are identical, which misread "Iyer" as "lyer").
FIELD_LABEL_FONT, FIELD_VALUE_FONT, FIELD_SIZE = "verdanab.ttf", "verdana.ttf", 36
FIELD_X, FIELD_Y0, FIELD_GAP = 150, 330, 68


def _font(name, size):
    path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name)
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default(size)


def _centred(d, y, text, f, fill=NAVY):
    d.text(((W - d.textlength(text, font=f)) / 2, y), text, font=f, fill=fill)


def render_certificate(cert_code, fields, institution=None, qr_payload=None):
    """Draw the certificate as a PIL image.

    Each field sits on its own labelled line in a plain sans font so OCR reads
    it reliably. The QR code (bottom right) holds the verification link.
    """
    institution = institution or config.INSTITUTION_NAME
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([30, 30, W - 30, H - 30], outline=NAVY, width=6)
    d.rectangle([48, 48, W - 48, H - 48], outline=GOLD, width=2)

    _centred(d, 95, institution, _font("timesbd.ttf", 60))
    _centred(d, 180, "Certificate of Completion", _font("timesi.ttf", 40), GOLD)
    _centred(d, 245, "This certifies that the student named below has completed the programme.",
             _font("times.ttf", 30), GREY)

    label_f, value_f = _font(FIELD_LABEL_FONT, FIELD_SIZE), _font(FIELD_VALUE_FONT, FIELD_SIZE)
    y = FIELD_Y0
    for key, label in FIELDS.items():
        value = fields[key]
        if key == "issue_date":
            dt = parse_date(value)
            value = dt.strftime("%d-%m-%Y") if dt else str(value)
        text_label = f"{label}:"
        d.text((FIELD_X, y), text_label, font=label_f, fill=NAVY)
        d.text((FIELD_X + d.textlength(text_label, font=label_f) + 18, y), str(value),
               font=value_f, fill=NAVY)
        y += FIELD_GAP

    qr = qrcode.QRCode(box_size=9, border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(qr_payload or verify_url(cert_code))
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    qr_img = qr_img.resize((280, 280), Image.NEAREST)
    qx, qy = W - 150 - 280, 690
    img.paste(qr_img, (qx, qy))
    small = _font("arial.ttf", 24)
    d.text((qx + (280 - d.textlength("Scan to verify", font=small)) / 2, qy - 34),
           "Scan to verify", font=small, fill=GREY)
    id_text = f"Certificate ID: {cert_code}"
    id_f = _font("arialbd.ttf", 26)
    d.text((qx + 140 - d.textlength(id_text, font=id_f) / 2, qy + 290), id_text, font=id_f, fill=NAVY)

    d.line([150, 960, 470, 960], fill=GREY, width=2)
    d.text((150, 972), "Controller of Examinations", font=_font("arial.ttf", 24), fill=GREY)
    return img


def paint_over_field(img, key, new_value):
    """Edit one printed field the way a forger would (white it out, retype it).
    Used by the demo samples and the accuracy measurement."""
    img = img.copy()
    d = ImageDraw.Draw(img)
    y = FIELD_Y0 + FIELD_GAP * list(FIELDS).index(key)
    label_f, value_f = _font(FIELD_LABEL_FONT, FIELD_SIZE), _font(FIELD_VALUE_FONT, FIELD_SIZE)
    x = FIELD_X + d.textlength(f"{FIELDS[key]}:", font=label_f) + 18
    d.rectangle([x - 4, y - 4, 1300, y + 50], fill="white")
    dt = parse_date(new_value) if key == "issue_date" else None
    d.text((x, y), dt.strftime("%d-%m-%Y") if dt else str(new_value), font=value_f, fill=NAVY)
    return img


def render_bytes(cert_code, fields, fmt="PDF", institution=None):
    img = render_certificate(cert_code, fields, institution)
    buf = BytesIO()
    if fmt.upper() == "PDF":
        img.save(buf, format="PDF", resolution=150)
    else:
        img.save(buf, format="PNG")
    return buf.getvalue()


# ---------------------------------------------------------- reading back --
_LABEL_PATTERNS = {
    "student_name": r"name",
    "reg_no": r"reg(?:ister|istration|\.)?\s*(?:no|number|num)\.?",
    "course": r"course",
    "marks": r"marks",
    "issue_date": r"date\s*of\s*issue",
}
_LINE_RES = {k: re.compile(rf"^\W*{p}\s*[:;.,\-]*\s*(?P<v>.+?)\s*$", re.I)
             for k, p in _LABEL_PATTERNS.items()}


def extract_fields(ocr_text):
    """Pick the labelled fields out of OCR text. Missing fields are None."""
    found = dict.fromkeys(FIELDS)
    for line in ocr_text.splitlines():
        for key, rx in _LINE_RES.items():
            if found[key] is None:
                m = rx.match(line)
                if m:
                    found[key] = m.group("v").strip(" |'\"`")
                    break
    return found


def find_code_in_text(text):
    m = CODE_RE.search(text.upper())
    return f"CG-{m.group(1)}" if m else None


def decode_qr(image_bgr):
    """Return the certificate code from the image's QR code, or None."""
    data = read_qr(image_bgr)
    return find_code_in_text(data) if data else None


def read_qr(image_bgr):
    """Return whatever the image's QR code holds (a CertiGuard link, another
    issuer's verification link, plain data), or None."""
    detector = cv2.QRCodeDetector()
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    candidates = [gray, gray[h // 2:, w // 2:]]          # whole page, then the QR corner
    if max(h, w) > 2000:
        candidates.insert(1, cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
    for img in candidates:
        try:
            data, _, _ = detector.detectAndDecode(img)
        except cv2.error:
            data = ""
        if data:
            return data
    # The standard detector misses about 1 in 300 perfectly sharp renders; the
    # ArUco-based detector reads those, so it is the fallback.
    try:
        data, _, _ = cv2.QRCodeDetectorAruco().detectAndDecode(gray)
    except (cv2.error, AttributeError):
        data = ""
    return data or None


def compare(read_fields, record_fields):
    """Field-by-field comparison. Returns a list of
    {key, label, read, match} where read is what OCR saw on the document
    (the issued value is never returned, so a forger learns nothing)."""
    out = []
    for key, label in FIELDS.items():
        read = read_fields.get(key)
        match = read is not None and same_value(key, read, record_fields[key])
        out.append({"key": key, "label": label, "read": read, "match": match,
                    "readable": read is not None, "note": None})
    return out
