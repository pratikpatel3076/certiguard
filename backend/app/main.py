"""CertiGuard REST API.

Run (from the project root):
    venv\\Scripts\\python -m uvicorn app.main:app --app-dir backend --port 8000 --reload
Interactive docs: http://127.0.0.1:8000/docs
"""
import json
import os
import tempfile
import time
from dataclasses import asdict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import logging

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlmodel import Session, col, func, select

from app import config
from app.db.database import engine, get_session, init_db
from app.db.models import (Certificate, CertificateStatus, Consent, Institution, Role, User, Verdict,
                           Verification, VerificationMethod)
from app.security import actor_label, optional_user, rate_limit, record, require
from app.services import blockchain, certificates, issuance, memos, verifier
from app.services.ocr import SUPPORTED_EXTENSIONS

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


@asynccontextmanager
async def lifespan(_app):
    init_db()   # Ganache is NOT touched at startup (lazy connection)
    yield


app = FastAPI(
    title="CertiGuard API",
    description="Issue certificates anchored on a blockchain, and verify them with QR codes and OCR tamper detection.",
    version="0.3.0",
    lifespan=lifespan,
)
log = logging.getLogger("certiguard")


@app.exception_handler(Exception)
async def _unexpected(request: Request, exc: Exception):
    """Never crash or leak internals: log the error type and path only, answer 500."""
    log.error("Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path)
    return JSONResponse({"detail": "Something went wrong on the server. The error was logged; please retry."},
                        status_code=500)


app.add_middleware(  # the Vite dev server proxies /api, this is for direct calls
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------------------------------------------------ schemas --
class StepOut(BaseModel):
    key: str
    label: str
    state: str            # done | found | not_found | skipped | failed | warning
    detail: str = ""


class FieldCheck(BaseModel):
    key: str
    label: str
    read: Optional[str]   # what OCR read on the document (never the issued value)
    match: bool
    readable: bool = True  # False: couldn't be read (not counted as tampering)
    note: Optional[str] = None


class VerifyResponse(BaseModel):
    id: int
    filename: str
    verdict: Verdict
    message: str
    method: Optional[VerificationMethod]
    cert_code: Optional[str]
    doc_type: Optional[str]
    fields: Optional[list[FieldCheck]]
    mismatched: list[str]
    holder: Optional[dict]
    cert_hash: Optional[str]
    tx_hash: Optional[str]
    block_number: Optional[int]
    issuer: Optional[str]
    registered_at: Optional[str]
    revoked_at: Optional[str]
    ai_prob_original: Optional[float]
    audit: Optional[dict] = None   # no CertiGuard ID: {checks: [{key,label,state,detail}], facts, verify_url}
    ocr_text: str
    steps: list[StepOut]
    elapsed_ms: int
    checked_at: str


class CertificateIn(BaseModel):
    student_name: str = Field("", max_length=120)
    reg_no: str = Field("", max_length=40)
    course: str = Field("", max_length=160)
    marks: str = Field("", max_length=40)
    issue_date: str = Field("", max_length=20)


class SubjectOut(BaseModel):
    subject_code: str
    subject_name: str
    credits: str
    marks: str
    grade: str


class CertificateOut(BaseModel):
    cert_code: str
    doc_type: str = "certificate"
    semester: Optional[str] = None
    subjects: Optional[list[SubjectOut]] = None
    student_name: str
    reg_no: str
    course: str
    marks: str
    issue_date: str
    status: CertificateStatus
    cert_hash: str
    tx_hash: Optional[str]
    block_number: Optional[int]
    batch_id: Optional[str]
    verify_url: str
    created_at: str
    revoked_at: Optional[str]
    revoke_tx_hash: Optional[str]


class IssueResult(BaseModel):
    count: int
    tx_hash: str
    block_number: int
    elapsed_ms: int
    certificates: list[CertificateOut]


class VerificationOut(BaseModel):
    id: int
    filename: str
    cert_code: Optional[str]
    verdict: Verdict
    method: Optional[VerificationMethod]
    mismatched_fields: Optional[str]
    message: Optional[str]
    elapsed_ms: Optional[int]
    actor: Optional[str] = None
    created_at: str


# ------------------------------------------------------------------ helpers --
def _iso(dt):
    if dt is None:
        return None
    return dt.isoformat() if dt.tzinfo else dt.isoformat() + "Z"


def _cert_out(c: Certificate):
    return CertificateOut(
        cert_code=c.cert_code, doc_type=c.doc_type, semester=c.semester,
        subjects=memos.load_subjects(c) if c.doc_type == memos.DOC_TYPE else None,
        student_name=c.student_name, reg_no=c.reg_no, course=c.course,
        marks=c.marks, issue_date=c.issue_date.isoformat(), status=c.status, cert_hash=c.cert_hash,
        tx_hash=c.tx_hash, block_number=c.block_number, batch_id=c.batch_id,
        verify_url=certificates.verify_url(c.cert_code), created_at=_iso(c.created_at),
        revoked_at=_iso(c.revoked_at), revoke_tx_hash=c.revoke_tx_hash)


def _get_cert(session, code):
    cert = session.exec(select(Certificate).where(Certificate.cert_code == code.strip().upper()[:20])).first()
    if cert is None:
        raise HTTPException(404, f"No certificate {code[:20]} was issued.")
    return cert


def can_see_record(session, user, cert):
    """Who may see an issued record's personal details (name, register no., marks):
    its institution, the admin, the student it belongs to, and an employer the
    student shared it with. Everyone else gets the verdict only."""
    if user is None or cert is None:
        return False
    if user.role == Role.ADMIN:
        return True
    if user.role == Role.INSTITUTION:
        return user.institution_id in (None, cert.institution_id)
    if user.role == Role.STUDENT:
        return bool(user.reg_no) and user.reg_no == cert.reg_no
    if user.role == Role.EMPLOYER:
        return session.exec(select(Consent).where(Consent.certificate_id == cert.id,
                                                  Consent.employer_id == user.id,
                                                  Consent.revoked_at == None)).first() is not None  # noqa: E711
    return False


def _require_record_access(session, user, cert):
    if not can_see_record(session, user, cert):
        if user.role == Role.EMPLOYER:
            raise HTTPException(403, "The student hasn't shared this certificate with you.")
        raise HTTPException(403, "This isn't a certificate your account can see.")


def _log_and_respond(session, filename, r, user=None):
    row = Verification(certificate_id=r.certificate_id, cert_code=r.cert_code, filename=filename,
                       verdict=r.verdict, method=r.method,
                       mismatched_fields=",".join(r.mismatched) or None,
                       ai_score=r.ai_prob_original, message=r.message or None,
                       elapsed_ms=r.elapsed_ms, user_id=user.id if user else None,
                       actor=actor_label(user))
    session.add(row)
    session.commit()
    session.refresh(row)
    data = asdict(r)
    data.pop("certificate_id")
    cert = session.get(Certificate, r.certificate_id) if r.certificate_id else None
    if cert is not None and not can_see_record(session, user, cert):
        data["holder"] = None          # the record's personal details stay private
    if user is None:
        data["ocr_text"] = ""
    return VerifyResponse(id=row.id, filename=filename, **data)


def _issue(session, rows, issue_fn=issuance.issue):
    started = time.perf_counter()
    try:
        certs, tx = issue_fn(session, rows)
    except issuance.IssueError as e:
        raise HTTPException(422, {"message": str(e), "errors": e.errors})
    except blockchain.BlockchainError as e:
        raise HTTPException(503, str(e))
    return IssueResult(count=len(certs), tx_hash=tx["tx_hash"], block_number=tx["block_number"],
                       elapsed_ms=int((time.perf_counter() - started) * 1000),
                       certificates=[_cert_out(c) for c in certs])


# ------------------------------------------------------------------- routes --
@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


INSTITUTION = require(Role.INSTITUTION)
STAFF = require(Role.INSTITUTION, Role.ADMIN)


def _issued(session, user, request, result, action, detail):
    codes = [c.cert_code for c in result.certificates]
    record(session, user, action, target=codes[0] if len(codes) == 1 else f"{len(codes)} documents",
           detail=f"{detail}; block {result.block_number}", request=request)
    return result


@app.post("/api/certificates", response_model=IssueResult, status_code=201,
          summary="Issue one certificate (hash anchored on chain)", dependencies=[Depends(rate_limit("write"))])
def issue_certificate(body: CertificateIn, request: Request, user: User = Depends(INSTITUTION),
                      session: Session = Depends(get_session)):
    return _issued(session, user, request, _issue(session, [body.model_dump()]), "issue", "1 certificate")


@app.post("/api/certificates/batch", response_model=IssueResult, status_code=201,
          summary="Batch-issue certificates from a CSV (one transaction)", dependencies=[Depends(rate_limit("write"))])
async def issue_batch(request: Request, file: UploadFile = File(...), user: User = Depends(INSTITUTION),
                      session: Session = Depends(get_session)):
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File is larger than 10 MB.")
    try:
        rows = issuance.parse_csv(data)
    except issuance.IssueError as e:
        raise HTTPException(422, {"message": str(e), "errors": e.errors})
    result = await run_in_threadpool(_issue, session, rows)
    return _issued(session, user, request, result, "batch_issue", f"{result.count} certificates from a CSV")


@app.post("/api/memos/batch", response_model=IssueResult, status_code=201,
          summary="Issue marks memos from a CSV (one row per subject; one transaction)",
          dependencies=[Depends(rate_limit("write"))])
async def issue_memos(request: Request, file: UploadFile = File(...), user: User = Depends(INSTITUTION),
                      session: Session = Depends(get_session)):
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File is larger than 10 MB.")
    try:
        memo_list = memos.parse_csv(data)
    except memos.MemoError as e:
        raise HTTPException(422, {"message": str(e), "errors": e.errors})
    result = await run_in_threadpool(_issue, session, memo_list, issuance.issue_memos)
    return _issued(session, user, request, result, "memo_issue", f"{result.count} marks memos from a CSV")


@app.get("/api/certificates", response_model=list[CertificateOut], summary="Issued certificates and memos")
def list_certificates(limit: int = Query(200, ge=1, le=1000), user: User = Depends(STAFF),
                      session: Session = Depends(get_session)):
    q = select(Certificate).order_by(col(Certificate.id).desc()).limit(limit)
    if user.role == Role.INSTITUTION and user.institution_id:
        q = q.where(Certificate.institution_id == user.institution_id)
    return [_cert_out(c) for c in session.exec(q).all()]


@app.get("/api/certificates/{code}", response_model=CertificateOut, summary="One issued certificate")
def get_certificate(code: str, user: User = Depends(require(*Role)), session: Session = Depends(get_session)):
    cert = _get_cert(session, code)
    _require_record_access(session, user, cert)
    return _cert_out(cert)


@app.post("/api/certificates/{code}/revoke", response_model=CertificateOut,
          summary="Revoke a certificate (marked on chain)", dependencies=[Depends(rate_limit("write"))])
def revoke_certificate(code: str, request: Request, user: User = Depends(INSTITUTION),
                       session: Session = Depends(get_session)):
    cert = _get_cert(session, code)
    _require_record_access(session, user, cert)
    try:
        cert, _ = issuance.revoke(session, cert)
    except issuance.IssueError as e:
        raise HTTPException(409, str(e))
    except blockchain.BlockchainError as e:
        raise HTTPException(503, str(e))
    record(session, user, "revoke", target=cert.cert_code, detail=f"revoked on chain ({cert.revoke_tx_hash})",
           request=request)
    return _cert_out(cert)


@app.get("/api/certificates/{code}/file", summary="Download the certificate (PDF or PNG) with its QR code")
def certificate_file(code: str, fmt: str = Query("pdf", pattern="^(pdf|png)$"),
                     user: User = Depends(require(Role.INSTITUTION, Role.ADMIN, Role.STUDENT)),
                     session: Session = Depends(get_session)):
    cert = _get_cert(session, code)
    _require_record_access(session, user, cert)
    inst = session.get(Institution, cert.institution_id)
    name = inst.name if inst else None
    if cert.doc_type == memos.DOC_TYPE:
        data = memos.render_bytes(cert.cert_code, memos.memo_header(cert), memos.load_subjects(cert),
                                  cert.marks, fmt, name)
    else:
        data = certificates.render_bytes(cert.cert_code, issuance.record_fields(cert), fmt, name)
    media = "application/pdf" if fmt == "pdf" else "image/png"
    return Response(data, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{cert.cert_code}.{fmt}"'})


@app.get("/api/certificates/{code}/verify", response_model=VerifyResponse,
         summary="Verify from a QR link (open to anyone; personal details only for those allowed)",
         dependencies=[Depends(rate_limit("public"))])
def verify_by_code(code: str, user: Optional[User] = Depends(optional_user), session: Session = Depends(get_session)):
    code = code[:20]
    return _log_and_respond(session, f"QR link {code.upper()}", verifier.check_code(code, session), user)


@app.post("/api/verify", response_model=VerifyResponse, summary="Verify an uploaded certificate file",
          dependencies=[Depends(rate_limit("verify"))])
async def verify(file: UploadFile = File(...),
                 user: User = Depends(require(Role.INSTITUTION, Role.EMPLOYER, Role.ADMIN)),
                 session: Session = Depends(get_session)):
    filename = Path(file.filename or "upload").name
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise HTTPException(415, f"Unsupported file type '{suffix or 'none'}'. Use PNG, JPG or PDF.")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File is larger than 10 MB.")

    # Keep the original extension: the reader is picked from it.
    fd, tmp_path = tempfile.mkstemp(suffix=suffix, prefix="certiguard_")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        result = await run_in_threadpool(verifier.run_verification, tmp_path, session)
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
    return _log_and_respond(session, filename, result, user)


HISTORY = require(Role.INSTITUTION, Role.EMPLOYER, Role.ADMIN)


def _own(q, user):
    """Employers see only the checks they ran; institutions and the admin see all."""
    return q.where(Verification.user_id == user.id) if user.role == Role.EMPLOYER else q


def list_verifications(limit: int = Query(50, ge=1, le=500), user: User = Depends(HISTORY),
                       session: Session = Depends(get_session)):
    rows = session.exec(_own(select(Verification), user).order_by(col(Verification.id).desc()).limit(limit)).all()
    return [VerificationOut(id=r.id, filename=r.filename, cert_code=r.cert_code, verdict=r.verdict,
                            method=r.method, mismatched_fields=r.mismatched_fields,
                            message=r.message, elapsed_ms=r.elapsed_ms, actor=r.actor,
                            created_at=_iso(r.created_at)) for r in rows]


list_verifications = app.get("/api/verifications", response_model=list[VerificationOut],
                             summary="Recent verifications (employers: their own)")(list_verifications)


@app.get("/api/stats", summary="Issuance and verification counts")
def stats(user: User = Depends(HISTORY), session: Session = Depends(get_session)):
    counts = dict(session.exec(_own(select(Verification.verdict, func.count()), user)
                               .group_by(Verification.verdict)).all())
    issued = session.exec(select(func.count()).select_from(Certificate)).one()
    revoked = session.exec(select(func.count()).where(Certificate.status == CertificateStatus.REVOKED)).one()
    return {"total": sum(counts.values()),
            "by_verdict": {v.value: counts.get(v, 0) for v in Verdict},
            "issued": issued, "revoked": revoked}


@app.get("/api/health", summary="Status of OCR, model and blockchain")
def health():
    import pytesseract

    out = {}
    try:
        out["ocr"] = {"ok": True, "detail": f"Tesseract {pytesseract.get_tesseract_version()}"}
    except Exception:
        out["ocr"] = {"ok": False, "detail": "Tesseract not found"}

    metrics = {}
    if config.MODEL_METRICS_PATH.exists():
        metrics = json.loads(config.MODEL_METRICS_PATH.read_text(encoding="utf-8"))
    held = metrics.get("evaluation", {}).get("held_out_templates_4_fold", {}).get("accuracy")
    out["model"] = {"ok": config.MODEL_PATH.exists(),
                    "detail": f"{held:.0%} on unseen certificate styles" if held else "No metrics",
                    "held_out_accuracy": held,
                    "samples": metrics.get("dataset", {}).get("samples")}

    try:
        contract = blockchain.get_contract()
        w3 = blockchain.get_web3()
        out["blockchain"] = {"ok": True, "detail": f"Registry at {contract.address[:8]}…",
                             "address": contract.address, "chain_id": w3.eth.chain_id,
                             "block": w3.eth.block_number}
    except blockchain.BlockchainError as e:
        out["blockchain"] = {"ok": False, "detail": str(e)}
    out["ok"] = all(v["ok"] for v in out.values() if isinstance(v, dict))
    return out


@app.get("/api/evidence", summary="Latest R2 measurement (scripts/measure_accuracy.py)")
def evidence():
    path = config.PROJECT_DIR / "docs" / "evidence" / "accuracy.json"
    if not path.exists():
        raise HTTPException(404, "No measurement yet. Run: python -m scripts.measure_accuracy")
    return json.loads(path.read_text(encoding="utf-8"))["summary"]


@app.get("/api/model", summary="Model evaluation metrics")
def model_metrics():
    if not config.MODEL_METRICS_PATH.exists():
        raise HTTPException(404, "No metrics yet. Run: python -m app.services.fraud_model")
    return json.loads(config.MODEL_METRICS_PATH.read_text(encoding="utf-8"))


# Accounts, the student and employer portals and the admin's audit log.
from app.portal import router as _portal_router  # noqa: E402  (needs the helpers above)

app.include_router(_portal_router)
