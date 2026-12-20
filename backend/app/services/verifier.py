"""Verification and tamper detection (R2).

Upload path:  read the file -> find the certificate ID (QR code first, printed
              text as a fallback) -> look up the issued record -> check its hash
              on chain (registered? revoked?) -> compare every printed field
              with the issued record and report the ones that differ.
Link path:    the QR link opened directly -> record + chain check only.

Verification never writes to the blockchain. Only an institution issuing a
certificate does. The ML model is advisory: it scores files that carry no
known certificate ID, it never decides a verdict.
"""
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from sqlmodel import Session, select

from app import config
from app.db.models import Certificate, CertificateStatus, Institution, Verdict, VerificationMethod
from app.services import audit, blockchain, memo_selfcheck, memos
from app.services.certificates import compare, extract_fields, find_code_in_text, read_qr
from app.services.issuance import record_fields, record_hash
from app.services.ocr import OCRError, load_image, text_from_image


@dataclass
class Step:
    key: str
    label: str
    state: str = "skipped"   # done | found | not_found | skipped | failed | warning
    detail: str = ""


@dataclass
class VerificationResult:
    verdict: Verdict
    message: str = ""
    method: Optional[VerificationMethod] = None
    cert_code: Optional[str] = None
    doc_type: Optional[str] = None                  # certificate | memo
    certificate_id: Optional[int] = None
    fields: Optional[list] = None                   # [{key, label, read, match}]
    mismatched: list = field(default_factory=list)  # field keys that differ
    holder: Optional[dict] = None                   # shown for issued certificates
    cert_hash: Optional[str] = None
    tx_hash: Optional[str] = None
    block_number: Optional[int] = None
    issuer: Optional[str] = None
    registered_at: Optional[str] = None
    revoked_at: Optional[str] = None
    ai_prob_original: Optional[float] = None        # advisory, unregistered files only
    audit: Optional[dict] = None                    # documents without a CertiGuard ID: {checks, facts, verify_url}
    ocr_text: str = ""
    steps: list = field(default_factory=list)
    elapsed_ms: int = 0
    checked_at: str = ""


def _fmt(dt):
    return dt.strftime("%d %b %Y, %H:%M UTC") if dt else None


def _steps():
    return {
        "ocr": Step("ocr", "Read the document"),
        "id": Step("id", "Find the CertiGuard ID"),
        "record": Step("record", "Look up the issued record"),
        "chain": Step("chain", "Check the blockchain"),
        "fields": Step("fields", "Compare every field"),
    }


def _finish(result, steps, started):
    result.steps = list(steps.values())
    result.elapsed_ms = int((time.perf_counter() - started) * 1000)
    result.checked_at = datetime.now().strftime("%d %b %Y, %H:%M:%S")
    return result


def _check_issued(session, code, steps, result):
    """Shared record + chain checks. Returns the Certificate, or None when the
    verdict is already decided (not found / revoked / error / tampered record)."""
    result.cert_code = code
    cert = session.exec(select(Certificate).where(Certificate.cert_code == code)).first()
    if cert is None:
        steps["record"].state, steps["record"].detail = "failed", f"CertiGuard never issued {code}"
        result.verdict = Verdict.NOT_FOUND
        result.message = (f"This document shows the CertiGuard ID {code}, but no document with that ID was "
                          f"ever issued. Treat it as forged unless the institution confirms it.")
        return None

    inst = session.get(Institution, cert.institution_id)
    result.certificate_id, result.doc_type = cert.id, cert.doc_type
    course = f"{cert.course}, semester {cert.semester}" if cert.semester else cert.course
    result.holder = {"student_name": cert.student_name, "course": course,
                     "issue_date": cert.issue_date.strftime("%d %b %Y"),
                     "institution": inst.name if inst else None}
    result.cert_hash, result.tx_hash, result.block_number = cert.cert_hash, cert.tx_hash, cert.block_number
    steps["record"].state = "found"
    steps["record"].detail = f"Issued by {inst.name if inst else 'an institution'} on {cert.issue_date:%d %b %Y}"

    # Has the stored record itself been edited since issuing?
    if record_hash(cert, inst.name if inst else None) != cert.cert_hash:
        steps["chain"].state, steps["chain"].detail = "failed", "The stored record no longer matches its hash"
        result.verdict, result.message = Verdict.TAMPERED, "The issued record was changed after it was anchored."
        result.holder = None
        return None

    try:
        rec = blockchain.get_record(bytes.fromhex(cert.cert_hash))
    except blockchain.BlockchainError as e:
        steps["chain"].state, steps["chain"].detail = "failed", str(e)
        result.verdict, result.message = Verdict.ERROR, f"Blockchain unavailable: {e}"
        return None
    if rec is None:
        steps["chain"].state = "failed"
        steps["chain"].detail = "This certificate's hash isn't on the current chain"
        result.verdict = Verdict.ERROR
        result.message = ("The certificate is in the database but not on this blockchain "
                          "(Ganache was probably reset). Re-issue it.")
        return None

    result.issuer, result.registered_at = rec["issuer"], _fmt(rec["issued_at"])
    if rec["revoked"] or cert.status == CertificateStatus.REVOKED:
        result.revoked_at = _fmt(cert.revoked_at)
        steps["chain"].state = "failed"
        steps["chain"].detail = f"Revoked by the institution{f' on {result.revoked_at}' if result.revoked_at else ''}"
        result.verdict, result.message = Verdict.REVOKED, "The institution has revoked this certificate."
        return None

    steps["chain"].state, steps["chain"].detail = "found", f"Anchored in block {cert.block_number}"
    return cert


def _doc_type_of(session, code):
    return session.exec(select(Certificate.doc_type).where(Certificate.cert_code == code)).first()


def run_verification(file_path, session: Session):
    """Verify an uploaded certificate or marks memo.

    The QR code is decoded before OCR, so the right OCR pass runs once: a memo
    needs block OCR (table rows on one line), a certificate the default pass."""
    started = time.perf_counter()
    steps = _steps()
    result = VerificationResult(verdict=Verdict.ERROR)

    try:
        image = load_image(file_path)
        raw_qr = read_qr(image)
        code, result.method = (find_code_in_text(raw_qr) if raw_qr else None), VerificationMethod.QR
        scan = board = None
        texts = []
        if code is not None and _doc_type_of(session, code) == memos.DOC_TYPE:
            text, scan = memos.memo_text(image)
        elif code is not None:
            text = text_from_image(image)
        else:
            # No QR. A board's own memo (no CertiGuard ID) is the common case
            # here, so its table scan runs first; if the page isn't a memo with
            # marks rows, the plain OCR pass runs as before.
            board = memo_selfcheck.scan(image)
            text = board[0]
            texts.append(text)                 # the sharper read, kept for the audit
            if find_code_in_text(text) is not None or not (memo_selfcheck.looks_like_memo(text) and board[1]):
                board = None
                text = text_from_image(image)
                texts.append(text)
        if code is None:
            code, result.method = find_code_in_text(text), VerificationMethod.OCR
            if code is not None and _doc_type_of(session, code) == memos.DOC_TYPE:
                text, scan = memos.memo_text(image)   # rare: memo without a readable QR
    except OCRError as e:
        steps["ocr"].state, steps["ocr"].detail = "failed", str(e)
        result.message = f"The file couldn't be read: {e}"
        return _finish(result, steps, started)
    result.ocr_text = text
    words = len(text.split())
    steps["ocr"].state = "done" if words >= config.MIN_READABLE_WORDS else "warning"
    steps["ocr"].detail = f"{words} words read" if words else "No readable text"

    if code is None:
        result.method = None
        if words < config.MIN_READABLE_WORDS and not raw_qr:
            steps["id"].state, steps["id"].detail = "not_found", "No QR code and no readable text"
            result.verdict = Verdict.UNREADABLE
            result.message = "No QR code and no readable text. Use a clearer scan."
            return _finish(result, steps, started)
        _audit(file_path, texts or [text], raw_qr, board, steps, result)
        return _finish(result, steps, started)

    steps["id"].state = "found"
    steps["id"].detail = f"{'QR code' if result.method == VerificationMethod.QR else 'Printed text'}: {code}"
    cert = _check_issued(session, code, steps, result)
    if cert is None:
        return _finish(result, steps, started)

    if cert.doc_type == memos.DOC_TYPE:
        result.fields = memos.compare(text, memos.memo_header(cert), memos.load_subjects(cert), cert.marks,
                                      scan)
    else:
        result.fields = compare(extract_fields(text), record_fields(cert))
    _decide(result, steps)
    return _finish(result, steps, started)


def _audit(file_path, texts, raw_qr, board, steps, result):
    """A document with no CertiGuard ID: most certificates and memos people
    hold were never issued through CertiGuard, so the document is audited on
    its own (see audit.py). Red flags or none, never "genuine"."""
    fields = None
    if board is not None:
        result.doc_type = memos.DOC_TYPE
        fields = memo_selfcheck.check(board[1], board[2])
        result.fields = fields
    a = audit.run(file_path, texts, raw_qr, fields)
    result.audit = {"checks": a["checks"], "facts": a["facts"], "verify_url": a["verify_url"]}
    checks, flags = a["checks"], a["red_flags"]
    warns = [c for c in checks if c["state"] == "warn"]
    result.mismatched = [f["key"] for f in (fields or []) if f["readable"] and not f["match"]]
    result.mismatched += [c["key"] for c in flags if c["key"] != "marks"]

    qr = next(c for c in checks if c["key"] == "qr")
    steps["id"] = Step("id", "Find the document's ID and QR code", "found" if raw_qr else "done",
                       "No CertiGuard ID, so the document is audited on its own"
                       + ("; it carries another issuer's QR code" if raw_qr else ""))
    found = [f["label"].lower() for f in a["facts"]]
    steps["record"] = Step("record", "Read what the document says", "done" if found else "warning",
                           ("Found: " + ", ".join(found[:5])) if found else "Few details could be read")
    steps["chain"] = Step("chain", "Check its QR link",
                          {"pass": "found", "warn": "warning", "fail": "failed"}.get(qr["state"], "skipped"),
                          qr["detail"].split(". ")[0])
    kind = "marks memo" if fields else "document"
    passed = sum(c["state"] == "pass" for c in checks)
    summary = (f"{len(checks)} checks: {passed} passed, "
               + (f"{len(flags)} red flag{'s' if len(flags) > 1 else ''}" if flags else "no red flags")
               + (f", {len(warns)} worth a look" if warns else ""))
    steps["fields"] = Step("fields", "Check for red flags", "failed" if flags else ("warning" if warns else "done"),
                           summary)
    host = (urllib.parse.urlparse(a["verify_url"]).hostname or "").removeprefix("www.") if a["verify_url"] else ""
    confirm = (f" To confirm it, open the issuer's verification link ({host})." if host
               else " Only the issuer can confirm it's real.")
    if flags:
        labels = ", ".join(c["label"].lower() for c in flags)
        result.verdict = Verdict.INCONSISTENT
        result.message = (f"Red flags in this {kind}: {labels}. Details below. Treat it as suspect until "
                          f"the issuer confirms it.")
    elif a["unread_marks"] or (fields is not None and not memo_selfcheck.enough(fields)):
        unread = ", ".join(f["label"] for f in fields if not f["readable"]) or "enough rows"
        result.verdict = Verdict.UNREADABLE
        result.message = (f"No red flags so far, but {unread} couldn't be read clearly, and an edit could hide "
                          f"there. Upload a sharper, straight-on photo to finish the check.")
    else:
        result.verdict = Verdict.CONSISTENT
        result.message = (f"No red flags in {len(checks)} checks"
                          + (f"; {len(warns)} worth a look below." if warns else ".") + confirm)


def _decide(result, steps):
    """Verdict from the field checks. Something read that contradicts the
    record is tampering; something that couldn't be read at all is not
    (it asks for a clearer scan, and is never accepted as genuine)."""
    kind = "marks memo" if result.doc_type == memos.DOC_TYPE else "certificate"
    total = len(result.fields)
    changed = [f for f in result.fields if f["readable"] and not f["match"]]
    unread = [f for f in result.fields if not f["readable"]]
    result.mismatched = [f["key"] for f in changed]
    if changed:
        labels = ", ".join(f["label"] for f in changed)
        steps["fields"].state = "failed"
        steps["fields"].detail = f"{len(changed)} of {total} don't match: {labels}"
        result.verdict = Verdict.TAMPERED
        result.message = f"The {kind} was altered: {labels} doesn't match what was issued."
        result.holder = None   # never reveal the real holder's details to whoever made a forgery
    elif unread:
        labels = ", ".join(f["label"] for f in unread)
        steps["fields"].state = "warning"
        steps["fields"].detail = f"{total - len(unread)} of {total} match; couldn't read: {labels}"
        result.verdict = Verdict.UNREADABLE
        result.message = (f"Everything that could be read matches, but {len(unread)} detail(s) "
                          f"couldn't be read. Upload a clearer scan to finish the check.")
        result.holder = None
    else:
        steps["fields"].state = "done"
        steps["fields"].detail = f"All {total} fields match the issued record"
        result.verdict = Verdict.GENUINE
        result.message = "Issued by the institution, anchored on the blockchain, and unaltered."


def check_code(code, session: Session):
    """Verify from the QR link alone (no file): record + chain status."""
    started = time.perf_counter()
    steps = _steps()
    result = VerificationResult(verdict=Verdict.ERROR, method=VerificationMethod.LINK)
    steps["ocr"].detail = "Not needed for a QR link"
    code = find_code_in_text(code or "")
    if code is None:
        steps["id"].state, steps["id"].detail = "not_found", "That isn't a valid CertiGuard ID"
        result.verdict, result.message = Verdict.NOT_FOUND, "That isn't a valid CertiGuard ID."
        return _finish(result, steps, started)
    steps["id"].state, steps["id"].detail = "found", f"QR link: {code}"
    if _check_issued(session, code, steps, result) is not None:
        kind = "marks memo" if result.doc_type == memos.DOC_TYPE else "certificate"
        steps["fields"].detail = f"Upload the {kind} to compare its printed details"
        result.verdict = Verdict.GENUINE
        result.message = f"This {kind} ID was issued and is valid on the blockchain."
    return _finish(result, steps, started)


def verify_certificate(file_path):
    """Desktop-app shim: returns (report text, verdict label)."""
    from app.db.database import engine, init_db

    init_db()
    with Session(engine) as session:
        r = run_verification(file_path, session)
    lines = [f"STATUS: {r.verdict.value.upper()}", r.message]
    if r.cert_code:
        lines.append(f"CERTIFICATE ID: {r.cert_code}")
    for f in r.fields or []:
        lines.append(f"  {'OK ' if f['match'] else 'XX '} {f['label']}: {f['read'] or '(not read)'}")
    if r.block_number is not None:
        lines.append(f"BLOCK: {r.block_number}")
    return "\n".join(lines), r.verdict.value.upper()
