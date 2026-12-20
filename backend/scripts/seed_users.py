"""Demo accounts (one per role) and the employer's 50-row bulk CSV.

    python -m scripts.seed_users        (from the backend folder; seed_demo runs it too)

The accounts are fictional; their password is CERTIGUARD_DEMO_PASSWORD from
.env, stored only as a bcrypt hash.
"""
import csv
import random
import sys

from sqlmodel import Session, select

from app import config
from app.db.database import engine, init_db
from app.db.models import Certificate, CertificateStatus, Institution, Role, User
from app.security import hash_password

OUT = config.PROJECT_DIR / "frontend" / "public" / "samples"
STUDENT_REG_NO = "22A91A0512"     # Ananya Raghavan, the demo certificate and memo

ACCOUNTS = [
    {"email": "institution@certiguard.demo", "name": "Registrar, Northbridge Institute", "role": Role.INSTITUTION},
    {"email": "student@certiguard.demo", "name": "Ananya Raghavan", "role": Role.STUDENT, "reg_no": STUDENT_REG_NO},
    {"email": "employer@certiguard.demo", "name": "Priya Nair", "role": Role.EMPLOYER,
     "organisation": "Lakeside Analytics (demo)"},
    {"email": "employer2@certiguard.demo", "name": "Arun Mehta", "role": Role.EMPLOYER,
     "organisation": "Harbourline Systems (demo)"},
    {"email": "admin@certiguard.demo", "name": "CertiGuard Admin", "role": Role.ADMIN},
]


def ensure_users(session: Session):
    password = config.DEMO_PASSWORD
    if not password:
        sys.exit("Set CERTIGUARD_DEMO_PASSWORD in .env first (copy .env.example to .env).")
    inst = session.exec(select(Institution).where(Institution.name == config.INSTITUTION_NAME)).first()
    made = []
    for acc in ACCOUNTS:
        if session.exec(select(User).where(User.email == acc["email"])).first():
            continue
        session.add(User(email=acc["email"], name=acc["name"], role=acc["role"],
                         password_hash=hash_password(password), organisation=acc.get("organisation"),
                         reg_no=acc.get("reg_no"),
                         institution_id=inst.id if inst and acc["role"] == Role.INSTITUTION else None))
        made.append(acc["email"])
    session.commit()
    return made


def write_bulk_csv(session: Session, path=None, n=50, seed=7):
    """A CSV of 50 certificate IDs for the employer demo: mostly valid, plus a
    revoked one, two with the wrong name, two IDs never issued and one typo.
    Issues a batch of fictional certificates first if there aren't enough."""
    from scripts.seed_demo import write_batch_csv  # noqa: WPS433
    from app.services import issuance

    path = path or OUT / "employer-bulk-50.csv"
    active = session.exec(select(Certificate).where(Certificate.doc_type == "certificate",
                                                    Certificate.status == CertificateStatus.ACTIVE)).all()
    if len(active) < n - 6:
        tmp = OUT / "batch-50.csv"
        if not tmp.exists():
            write_batch_csv(tmp)
        issuance.issue(session, issuance.parse_csv(tmp.read_bytes()))
        active = session.exec(select(Certificate).where(Certificate.doc_type == "certificate",
                                                        Certificate.status == CertificateStatus.ACTIVE)).all()
    revoked = session.exec(select(Certificate).where(Certificate.status == CertificateStatus.REVOKED)).first()
    rng = random.Random(seed)
    pick = rng.sample(active, n - 4 - (1 if revoked else 0))   # + revoked + 3 bad IDs + 1 ID-only = n
    rows = [[c.cert_code, c.student_name, c.reg_no] for c in pick]
    for r in rows[3:5]:                                  # two with the wrong name
        r[1] = "Rahul Verma"
    if revoked:
        rows.append([revoked.cert_code, revoked.student_name, revoked.reg_no])
    rows += [["CG-Z9Z9Z9", "Sameer Khan", "23A91A0000"], ["CG-ZZ7QXP", "Meera Chowdary", "22A91A0588"],
             ["CG-12", "Typo Row", ""]]
    rows.append([pick[0].cert_code, "", ""])            # ID only
    rng.shuffle(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["cert_code", "student_name", "reg_no"])
        w.writerows(rows[:n])
    return path


def main():
    init_db()
    with Session(engine) as session:
        made = ensure_users(session)
        print("Accounts created: " + (", ".join(made) or "none (already there)"))
        print(f"Bulk CSV written to {write_bulk_csv(session)}")


if __name__ == "__main__":
    main()
