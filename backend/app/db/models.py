"""Database tables.

The blockchain stores only a 32-byte hash per certificate. The certificate's
fields, its issuer, its status and every verification attempt live here.
"""
from datetime import date, datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow():
    return datetime.now(timezone.utc)


class CertificateStatus(str, Enum):
    ACTIVE = "active"
    REVOKED = "revoked"


class Verdict(str, Enum):
    GENUINE = "genuine"        # issued, anchored on chain, every field matches
    TAMPERED = "tampered"      # issued, but a field (or the registry record) differs
    REVOKED = "revoked"        # issued, then revoked by the institution
    NOT_FOUND = "not_found"    # shows a CertiGuard ID that was never issued (older rows: no ID at all)
    UNREADABLE = "unreadable"  # no QR code and no readable text
    CONSISTENT = "consistent"      # no CertiGuard ID; audited on its own: no red flags
    INCONSISTENT = "inconsistent"  # no CertiGuard ID; audited on its own: red flags (e.g. a memo that contradicts itself)
    ERROR = "error"            # the check could not run (chain down, bad file...)


class VerificationMethod(str, Enum):
    QR = "qr"      # certificate ID read from the QR code
    OCR = "ocr"    # certificate ID read from the printed text
    LINK = "link"  # QR link opened directly (no file uploaded)
    BULK = "bulk"  # one row of an employer's bulk CSV check


class Role(str, Enum):
    INSTITUTION = "institution"  # issues and revokes
    STUDENT = "student"          # sees own certificates, shares them with consent
    EMPLOYER = "employer"        # verifies, bulk-verifies, sees what students share
    ADMIN = "admin"              # reads everything, including the audit log


class User(SQLModel, table=True):
    """A login. Passwords are stored only as bcrypt hashes."""
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(unique=True, index=True)
    name: str
    role: Role = Field(index=True)
    password_hash: str
    organisation: Optional[str] = None          # employers: company name
    institution_id: Optional[int] = Field(default=None, foreign_key="institution.id")  # institution users
    reg_no: Optional[str] = Field(default=None, index=True)   # students: links them to their certificates
    is_active: bool = True
    created_at: datetime = Field(default_factory=utcnow)


class Consent(SQLModel, table=True):
    """A student's permission for one employer to see one certificate."""
    id: Optional[int] = Field(default=None, primary_key=True)
    certificate_id: int = Field(foreign_key="certificate.id", index=True)
    student_id: int = Field(foreign_key="user.id", index=True)
    employer_id: int = Field(foreign_key="user.id", index=True)
    created_at: datetime = Field(default_factory=utcnow)
    revoked_at: Optional[datetime] = None


class AuditEntry(SQLModel, table=True):
    """Who did what, when: issuing, revoking, consent, logins, refused access."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    actor: str                     # e-mail of the user, or "anonymous"
    role: Optional[str] = None
    action: str = Field(index=True)
    target: Optional[str] = None   # e.g. a certificate ID or a bulk job
    detail: Optional[str] = None   # never passwords, tokens or full documents
    ip: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow, index=True)


class BulkJob(SQLModel, table=True):
    """One bulk verification run; its rows are kept for the PDF report."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    filename: str
    total: int
    summary: str          # JSON: counts per result
    rows: str             # JSON: one entry per CSV row
    elapsed_ms: int
    created_at: datetime = Field(default_factory=utcnow, index=True)


class Institution(SQLModel, table=True):
    """An issuer (university, board, training provider)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True)
    wallet_address: str = Field(index=True)  # signs on-chain issuance
    is_approved: bool = True
    created_at: datetime = Field(default_factory=utcnow)


class Certificate(SQLModel, table=True):
    """A document issued by an institution and anchored on chain: a
    certificate, or a marks memo (doc_type "memo": marks holds the SGPA,
    subjects holds the subject rows as JSON)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    cert_code: str = Field(unique=True, index=True)  # public ID, printed and in the QR code
    doc_type: str = Field(default="certificate", index=True)  # certificate | memo
    institution_id: int = Field(foreign_key="institution.id", index=True)
    student_name: str
    reg_no: str = Field(index=True)
    course: str
    marks: str
    issue_date: date
    semester: Optional[str] = None   # memos only
    subjects: Optional[str] = None   # memos only: JSON list of subject rows
    cert_hash: str = Field(unique=True, index=True)  # SHA-256 hex of the canonical fields
    tx_hash: Optional[str] = None
    block_number: Optional[int] = None
    batch_id: Optional[str] = Field(default=None, index=True)
    status: CertificateStatus = CertificateStatus.ACTIVE
    revoked_at: Optional[datetime] = None
    revoke_tx_hash: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class Verification(SQLModel, table=True):
    """One verification attempt (feeds the history page)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    certificate_id: Optional[int] = Field(default=None, foreign_key="certificate.id", index=True)
    cert_code: Optional[str] = Field(default=None, index=True)
    filename: str
    verdict: Verdict
    method: Optional[VerificationMethod] = None
    mismatched_fields: Optional[str] = None  # comma-separated field keys
    ai_score: Optional[float] = None         # advisory only, for unregistered files
    message: Optional[str] = None
    elapsed_ms: Optional[int] = None
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)  # who ran it
    actor: Optional[str] = None        # their e-mail and role, e.g. "employer@certiguard.demo (employer)"
    created_at: datetime = Field(default_factory=utcnow, index=True)
