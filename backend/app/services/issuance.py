"""Issuing and revoking certificates and marks memos (R1).

Issue = validate the fields -> give the certificate a public ID -> hash the
canonical fields -> anchor the hash on chain -> save the record.
Batch issuance validates every row first and anchors all hashes in ONE
transaction, so a bad row never leaves a half-issued batch on chain.
"""
import csv
import io
import json
import re
import secrets
from datetime import date, datetime, timezone

from sqlmodel import Session, select

from app import config
from app.db.models import Certificate, CertificateStatus, Institution
from app.services import blockchain, memos
from app.services.certificates import FIELDS, canonical_hash, new_cert_code, parse_date


class IssueError(Exception):
    """Invalid input; .errors is a list of {row, field, message}."""

    def __init__(self, message, errors=None):
        super().__init__(message)
        self.errors = errors or []


_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'\-]{1,79}$")
_REG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/\-]{2,19}$")
_MARKS_RE = re.compile(r"^[A-Za-z0-9 .%/+\-]{1,20}$")


def validate(raw, row=None):
    """Return (clean_fields, errors) for one certificate's input."""
    errors, clean = [], {}

    def err(field, msg):
        errors.append({"row": row, "field": field, "message": msg})

    def text(key):
        return re.sub(r"\s+", " ", str(raw.get(key) or "")).strip()

    name = text("student_name")
    if not _NAME_RE.match(name):
        err("student_name", "Enter the student's name (letters, spaces, . ' -; 2–80 characters).")
    reg = text("reg_no").replace(" ", "")
    if not _REG_RE.match(reg):
        err("reg_no", "Register number: 3–20 letters or digits (/ and - allowed).")
    course = text("course")
    if not 2 <= len(course) <= 90:
        err("course", "Course: 2–90 characters.")
    marks = text("marks")
    if not _MARKS_RE.match(marks):
        err("marks", "Marks: up to 20 characters, e.g. 86%, 8.72 CGPA or 452/500.")
    d = parse_date(text("issue_date"))
    if d is None:
        err("issue_date", "Date of issue: use YYYY-MM-DD or DD-MM-YYYY.")
    elif not date(1950, 1, 1) <= d <= date.today():
        err("issue_date", "Date of issue can't be in the future or before 1950.")

    clean = {"student_name": name, "reg_no": reg.upper(), "course": course,
             "marks": marks, "issue_date": d}
    return clean, errors


def parse_csv(data: bytes):
    """CSV with a header row: student_name, reg_no, course, marks, issue_date."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise IssueError("The CSV must be UTF-8 text.") from e
    reader = csv.DictReader(io.StringIO(text))
    headers = [h.strip().lower() for h in (reader.fieldnames or [])]
    missing = [k for k in FIELDS if k not in headers]
    if missing:
        raise IssueError(f"The CSV is missing column(s): {', '.join(missing)}. "
                         f"Expected: {', '.join(FIELDS)}.")
    rows = [{(k or "").strip().lower(): v for k, v in r.items()} for r in reader]
    rows = [r for r in rows if any((v or "").strip() for v in r.values())]
    if not rows:
        raise IssueError("The CSV has no data rows.")
    if len(rows) > config.MAX_BATCH_SIZE:
        raise IssueError(f"At most {config.MAX_BATCH_SIZE} certificates per batch.")
    return rows


def ensure_institution(session: Session):
    """The issuing institution, tied to the chain account that signs issuance."""
    wallet = blockchain.get_default_account()
    inst = session.exec(select(Institution).where(Institution.name == config.INSTITUTION_NAME)).first()
    if inst is None:
        inst = Institution(name=config.INSTITUTION_NAME, wallet_address=wallet)
        session.add(inst)
    elif inst.wallet_address != wallet:      # Ganache was reset with new accounts
        inst.wallet_address = wallet
    session.commit()
    session.refresh(inst)
    return inst


def _unique_code(session, taken):
    while True:
        code = new_cert_code()
        if code not in taken and session.exec(
                select(Certificate.id).where(Certificate.cert_code == code)).first() is None:
            return code


def _anchor(session, docs):
    """Anchor every document's hash in one transaction, then save them."""
    hashes = [bytes.fromhex(c.cert_hash) for c in docs]
    tx = blockchain.store_hash(hashes[0]) if len(hashes) == 1 else blockchain.store_hashes(hashes)
    batch_id = secrets.token_hex(4) if len(docs) > 1 else None
    for c in docs:
        c.tx_hash, c.block_number, c.batch_id = tx["tx_hash"], tx["block_number"], batch_id
        session.add(c)
    session.commit()
    for c in docs:
        session.refresh(c)
    return docs, tx


def issue_memos(session: Session, memo_list):
    """Issue marks memos (already validated by memos.parse_csv): one hash per
    memo covering every subject row, all anchored in one transaction."""
    inst = ensure_institution(session)
    taken, docs = set(), []
    for m in memo_list:
        code = _unique_code(session, taken)
        taken.add(code)
        h = m["header"]
        docs.append(Certificate(
            cert_code=code, doc_type=memos.DOC_TYPE, institution_id=inst.id,
            student_name=h["student_name"], reg_no=h["reg_no"], course=h["course"],
            semester=h["semester"], issue_date=h["issue_date"], marks=m["sgpa"],
            subjects=json.dumps(m["subjects"]),
            cert_hash=memos.memo_hash(code, h, m["subjects"], m["sgpa"], inst.name)))
    return _anchor(session, docs)


def record_hash(cert: Certificate, institution_name):
    """Recompute a stored document's hash from its fields."""
    if cert.doc_type == memos.DOC_TYPE:
        return memos.memo_hash(cert.cert_code, memos.memo_header(cert), memos.load_subjects(cert),
                               cert.marks, institution_name)
    return canonical_hash(cert.cert_code, record_fields(cert), institution_name)


def issue(session: Session, raw_rows):
    """Issue one or more certificates. All rows are validated before anything
    is written; then every hash is anchored in a single transaction."""
    cleaned, errors = [], []
    for i, raw in enumerate(raw_rows, start=1):
        clean, errs = validate(raw, row=i if len(raw_rows) > 1 else None)
        cleaned.append(clean)
        errors.extend(errs)
    if errors:
        raise IssueError("Some certificate details are invalid; nothing was issued.", errors)

    inst = ensure_institution(session)          # also fails fast if the chain is down
    taken, certs = set(), []
    for clean in cleaned:
        code = _unique_code(session, taken)
        taken.add(code)
        certs.append(Certificate(cert_code=code, institution_id=inst.id,
                                 cert_hash=canonical_hash(code, clean, inst.name), **clean))
    return _anchor(session, certs)


def revoke(session: Session, cert: Certificate):
    if cert.status == CertificateStatus.REVOKED:
        raise IssueError("This certificate is already revoked.")
    tx = blockchain.revoke_hash(bytes.fromhex(cert.cert_hash))
    cert.status = CertificateStatus.REVOKED
    cert.revoked_at = datetime.now(timezone.utc)
    cert.revoke_tx_hash = tx["tx_hash"]
    session.add(cert)
    session.commit()
    session.refresh(cert)
    return cert, tx


def record_fields(cert: Certificate):
    return {k: getattr(cert, k) for k in FIELDS}
