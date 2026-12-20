"""Accounts and the employer portal (R3, R4).

  /api/auth/*      log in, who am I
  /api/student/*   a student's own certificates and the consents they give
  /api/employer/*  shared certificates, bulk verification and its PDF report
  /api/admin/*     the audit log and the accounts (admin only)
"""
import json
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from app.db.database import get_session
from app.db.models import (AuditEntry, BulkJob, Certificate, Consent, Role, User, Verdict, Verification,
                           VerificationMethod)
from app.security import (actor_label, check_password, get_user_by_email, make_token, rate_limit, record,
                          require)
from app.services import blockchain, bulk

router = APIRouter()
MAX_UPLOAD_BYTES = 2 * 1024 * 1024   # CSVs are small


# ------------------------------------------------------------------ schemas --
class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: Role
    organisation: Optional[str] = None


class LoginOut(BaseModel):
    token: str
    user: UserOut


class ConsentIn(BaseModel):
    cert_code: str = Field(min_length=3, max_length=20)
    employer_id: int = Field(gt=0)


def _user_out(u: User):
    return UserOut(id=u.id, email=u.email, name=u.name, role=u.role, organisation=u.organisation)


def _iso(dt):
    if dt is None:
        return None
    return dt.isoformat() if dt.tzinfo else dt.isoformat() + "Z"


def _now():
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------- auth --
@router.post("/api/auth/login", response_model=LoginOut, summary="Log in (returns a token)",
             dependencies=[Depends(rate_limit("login"))])
def login(body: LoginIn, request: Request, session: Session = Depends(get_session)):
    user = get_user_by_email(session, body.email)
    if user is None or not user.is_active or not check_password(body.password, user.password_hash):
        # Same answer whether the e-mail exists or not; the password is never logged.
        record(session, user, "login_failed", actor=body.email.strip().lower()[:254], request=request)
        raise HTTPException(401, "Wrong e-mail or password.")
    record(session, user, "login", request=request)
    return LoginOut(token=make_token(user), user=_user_out(user))


@router.get("/api/auth/me", response_model=UserOut, summary="The logged-in account")
def me(user: User = Depends(require(*Role))):
    return _user_out(user)


# ------------------------------------------------------------------ student --
def _student_certs(session, student):
    if not student.reg_no:
        return []
    return session.exec(select(Certificate).where(Certificate.reg_no == student.reg_no)
                        .order_by(col(Certificate.id).desc())).all()


@router.get("/api/student/certificates", summary="My certificates and who they're shared with")
def student_certificates(user: User = Depends(require(Role.STUDENT)), session: Session = Depends(get_session)):
    from app.main import _cert_out
    out = []
    for c in _student_certs(session, user):
        shares = session.exec(select(Consent).where(Consent.certificate_id == c.id,
                                                    Consent.revoked_at == None)).all()  # noqa: E711
        employers = {e.id: e for e in session.exec(select(User).where(
            col(User.id).in_([s.employer_id for s in shares]))).all()} if shares else {}
        out.append({"certificate": _cert_out(c).model_dump(),
                    "shares": [{"id": s.id, "employer": employers[s.employer_id].name,
                                "organisation": employers[s.employer_id].organisation,
                                "shared_at": _iso(s.created_at)} for s in shares]})
    return out


@router.get("/api/student/employers", summary="Employers a student can share with")
def student_employers(user: User = Depends(require(Role.STUDENT)), session: Session = Depends(get_session)):
    rows = session.exec(select(User).where(User.role == Role.EMPLOYER, User.is_active == True)).all()  # noqa: E712
    return [{"id": e.id, "name": e.name, "organisation": e.organisation} for e in rows]


@router.post("/api/student/consents", status_code=201, summary="Share one certificate with one employer",
             dependencies=[Depends(rate_limit("write"))])
def give_consent(body: ConsentIn, request: Request, user: User = Depends(require(Role.STUDENT)),
                 session: Session = Depends(get_session)):
    cert = session.exec(select(Certificate).where(Certificate.cert_code == body.cert_code.strip().upper())).first()
    if cert is None or cert.reg_no != user.reg_no:
        raise HTTPException(404, "That isn't one of your certificates.")
    employer = session.get(User, body.employer_id)
    if employer is None or employer.role != Role.EMPLOYER or not employer.is_active:
        raise HTTPException(404, "No such employer.")
    existing = session.exec(select(Consent).where(Consent.certificate_id == cert.id,
                                                  Consent.employer_id == employer.id,
                                                  Consent.revoked_at == None)).first()  # noqa: E711
    if existing:
        return {"id": existing.id, "already": True}
    consent = Consent(certificate_id=cert.id, student_id=user.id, employer_id=employer.id)
    session.add(consent)
    session.commit()
    session.refresh(consent)
    record(session, user, "consent_given", target=cert.cert_code,
           detail=f"shared with {employer.organisation or employer.name}", request=request)
    return {"id": consent.id, "already": False}


@router.delete("/api/student/consents/{consent_id}", summary="Stop sharing (withdraw consent)",
               dependencies=[Depends(rate_limit("write"))])
def withdraw_consent(consent_id: int, request: Request, user: User = Depends(require(Role.STUDENT)),
                     session: Session = Depends(get_session)):
    consent = session.get(Consent, consent_id)
    if consent is None or consent.student_id != user.id:
        raise HTTPException(404, "No such share.")
    if consent.revoked_at is None:
        consent.revoked_at = _now()
        session.add(consent)
        session.commit()
        cert = session.get(Certificate, consent.certificate_id)
        employer = session.get(User, consent.employer_id)
        record(session, user, "consent_withdrawn", target=cert.cert_code if cert else None,
               detail=f"no longer shared with {employer.organisation or employer.name}" if employer else None,
               request=request)
    return {"ok": True}


# ----------------------------------------------------------------- employer --
def employer_can_see(session, employer_id, certificate_id):
    return session.exec(select(Consent).where(Consent.certificate_id == certificate_id,
                                              Consent.employer_id == employer_id,
                                              Consent.revoked_at == None)).first() is not None  # noqa: E711


@router.get("/api/employer/shared", summary="Certificates students have shared with me")
def employer_shared(user: User = Depends(require(Role.EMPLOYER)), session: Session = Depends(get_session)):
    from app.main import _cert_out
    shares = session.exec(select(Consent).where(Consent.employer_id == user.id, Consent.revoked_at == None)  # noqa: E711
                          .order_by(col(Consent.id).desc())).all()
    out = []
    for s in shares:
        cert = session.get(Certificate, s.certificate_id)
        if cert:
            out.append({"consent_id": s.id, "shared_at": _iso(s.created_at),
                        "certificate": _cert_out(cert).model_dump()})
    return out


@router.post("/api/employer/shared/{code}/verify", summary="Verify a shared certificate (logged)",
             dependencies=[Depends(rate_limit("verify"))])
def employer_verify_shared(code: str, user: User = Depends(require(Role.EMPLOYER)),
                           session: Session = Depends(get_session)):
    from app.main import _log_and_respond
    from app.services import verifier
    cert = session.exec(select(Certificate).where(Certificate.cert_code == code.strip().upper())).first()
    if cert is None or not employer_can_see(session, user.id, cert.id):
        raise HTTPException(403, "The student hasn't shared this certificate with you.")
    return _log_and_respond(session, f"Shared {cert.cert_code}", verifier.check_code(cert.cert_code, session), user)


def _run_bulk(session, user, filename, rows):
    results = []
    for row in rows:
        out, r = bulk.check_row(session, row)
        results.append(out)
        # Every row is a verification: logged with the employer and the time (R3).
        session.add(Verification(certificate_id=r.certificate_id if r else None,
                                 cert_code=out["cert_code"] if out["cert_code"] != "-" else None,
                                 filename=f"Bulk {filename}, row {out['row']}",
                                 verdict=r.verdict if r else Verdict.ERROR, method=VerificationMethod.BULK,
                                 message=out["detail"], elapsed_ms=r.elapsed_ms if r else None,
                                 user_id=user.id, actor=actor_label(user)))
    session.commit()
    return results


@router.post("/api/employer/bulk", summary="Bulk-verify a CSV of certificate IDs",
             dependencies=[Depends(rate_limit("bulk"))])
async def employer_bulk(request: Request, file: UploadFile = File(...),
                        user: User = Depends(require(Role.EMPLOYER)), session: Session = Depends(get_session)):
    filename = (file.filename or "upload.csv").replace("\\", "/").split("/")[-1][:120]
    if not filename.lower().endswith(".csv"):
        raise HTTPException(415, "Upload a .csv file.")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "The CSV is larger than 2 MB.")
    try:
        rows = bulk.parse_csv(data)
    except bulk.BulkError as e:
        raise HTTPException(422, str(e))
    results, ms = await run_in_threadpool(bulk.timed, _run_bulk, session, user, filename, rows)
    summary = bulk.summarise(results)
    job = BulkJob(user_id=user.id, filename=filename, total=len(results), summary=json.dumps(summary),
                  rows=json.dumps(results), elapsed_ms=ms)
    session.add(job)
    session.commit()
    session.refresh(job)
    record(session, user, "bulk_verify", target=f"report #{job.id}",
           detail=f"{len(results)} certificates in {ms / 1000:.1f} s: "
                  + ", ".join(f"{bulk.RESULTS[k].lower()} {v}" for k, v in summary.items()), request=request)
    return _job_out(job, results, summary)


def _job_out(job, rows=None, summary=None):
    return {"id": job.id, "filename": job.filename, "total": job.total, "elapsed_ms": job.elapsed_ms,
            "created_at": _iso(job.created_at), "summary": summary or json.loads(job.summary),
            "labels": bulk.RESULTS, "rows": rows if rows is not None else json.loads(job.rows)}


def _own_job(session, user, job_id):
    job = session.get(BulkJob, job_id)
    if job is None or (job.user_id != user.id and user.role != Role.ADMIN):
        raise HTTPException(404, "No such report.")
    return job


@router.get("/api/employer/bulk", summary="My bulk verification runs")
def employer_bulk_list(user: User = Depends(require(Role.EMPLOYER)), session: Session = Depends(get_session)):
    jobs = session.exec(select(BulkJob).where(BulkJob.user_id == user.id).order_by(col(BulkJob.id).desc())
                        .limit(20)).all()
    return [{k: v for k, v in _job_out(j).items() if k != "rows"} for j in jobs]


@router.get("/api/employer/bulk/{job_id}", summary="One bulk verification run")
def employer_bulk_get(job_id: int, user: User = Depends(require(Role.EMPLOYER, Role.ADMIN)),
                      session: Session = Depends(get_session)):
    return _job_out(_own_job(session, user, job_id))


@router.get("/api/employer/bulk/{job_id}/report.pdf", summary="Download the PDF report of a bulk run")
def employer_bulk_pdf(job_id: int, request: Request, user: User = Depends(require(Role.EMPLOYER, Role.ADMIN)),
                      session: Session = Depends(get_session)):
    job = _own_job(session, user, job_id)
    owner = session.get(User, job.user_id)
    try:
        address = blockchain.get_contract().address
    except Exception:
        address = None
    pdf = bulk.report_pdf(job, json.loads(job.rows), json.loads(job.summary), owner, address)
    record(session, user, "report_exported", target=f"report #{job.id}", request=request)
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="certiguard-report-{job.id}.pdf"'})


# -------------------------------------------------------------------- admin --
@router.get("/api/admin/audit", summary="Audit log (admin only)")
def admin_audit(limit: int = Query(200, ge=1, le=1000), action: Optional[str] = Query(None, max_length=40),
                user: User = Depends(require(Role.ADMIN)), session: Session = Depends(get_session)):
    q = select(AuditEntry).order_by(col(AuditEntry.id).desc()).limit(limit)
    if action:
        q = q.where(AuditEntry.action == action)
    return [{"id": a.id, "actor": a.actor, "role": a.role, "action": a.action, "target": a.target,
             "detail": a.detail, "ip": a.ip, "created_at": _iso(a.created_at)} for a in session.exec(q).all()]


@router.get("/api/admin/users", response_model=list[UserOut], summary="Accounts (admin only)")
def admin_users(user: User = Depends(require(Role.ADMIN)), session: Session = Depends(get_session)):
    return [_user_out(u) for u in session.exec(select(User).order_by(User.role, User.email)).all()]
