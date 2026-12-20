"""Sample files to import during the R3/R4 demo (all data fictional).

    python -m scripts.make_import_samples        (from backend; Ganache not needed)

Writes CertiGuard/sample-data/: CSVs for the institution's Issue page, the
employer's bulk verify, and invalid files that show R4's input validation.
The employer files use the certificate IDs issued right now, so re-run this
after every demo reset (seed_demo runs it for you).
"""
import csv
import io
import random
from datetime import date, timedelta
from pathlib import Path

from sqlmodel import Session, select

from app import config
from app.db.database import engine, init_db
from app.db.models import Certificate, CertificateStatus

OUT = config.PROJECT_DIR / "sample-data"
STUDENT = ("Ananya Raghavan", "22A91A0512")          # the demo student account

FIRST = ["Aditi", "Rohan", "Sahana", "Vikram", "Lakshmi", "Farhan", "Ishita", "Naveen",
         "Pooja", "Karthik", "Meghana", "Sameer", "Tanvi", "Uday", "Varsha", "Yash"]
LAST = ["Kulkarni", "Reddy", "Bose", "Pillai", "Saxena", "Qureshi", "Joshi", "Nambiar",
        "Ghosh", "Varma", "Shetty", "Malhotra"]
COURSES = ["B.Tech Computer Science and Engineering", "B.Tech Mechanical Engineering",
           "B.Sc Mathematics", "BBA", "M.Tech Data Science", "B.Com Honours"]
MARKS = ["8.12 CGPA", "9.05 CGPA", "7.48 CGPA", "78%", "86%", "412/500"]


def _write(path: Path, header, rows, encoding="utf-8"):
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    if header:
        w.writerow(header)
    w.writerows(rows)
    path.write_bytes(buf.getvalue().encode(encoding))
    return path


def institution_files(rng):
    today = date.today()
    day = lambda n: (today - timedelta(days=n)).isoformat()
    people = [STUDENT] + [(f"{rng.choice(FIRST)} {rng.choice(LAST)}", f"24A91A{rng.randint(1000, 9999)}")
                          for _ in range(9)]
    rows = [[n, r, rng.choice(COURSES), rng.choice(MARKS), day(rng.randint(5, 60))] for n, r in people]
    rows[0][2:4] = ["B.Tech Computer Science and Engineering", "8.91 CGPA"]
    _write(OUT / "institution" / "issue-batch-10.csv",
           ["student_name", "reg_no", "course", "marks", "issue_date"], rows)

    # R1: "issue 3 certificates and revoke one", and a 50-row batch in one step.
    head = ["student_name", "reg_no", "course", "marks", "issue_date"]
    fresh = lambda: [f"{rng.choice(FIRST)} {rng.choice(LAST)}", f"25A91A{rng.randint(1000, 9999)}",
                     rng.choice(COURSES), rng.choice(MARKS), day(rng.randint(5, 90))]
    _write(OUT / "institution" / "issue-3-certificates.csv", head, [fresh() for _ in range(3)])
    _write(OUT / "institution" / "issue-batch-50.csv", head, [fresh() for _ in range(50)])

    # R4 validation: every row breaks one rule, so the whole batch is refused (422).
    _write(OUT / "institution" / "issue-batch-with-errors.csv",
           ["student_name", "reg_no", "course", "marks", "issue_date"], [
               ["Rahul Verma 2", "24A91A1111", "B.Sc Physics", "8.0 CGPA", day(10)],     # digit in name
               ["Sneha Iyer", "24 A9#1", "B.Sc Physics", "8.0 CGPA", day(10)],            # bad register no.
               ["Arjun Das", "24A91A2222", "B.Sc Physics", "8.0 CGPA", "2099-01-01"],     # future date
               ["Neha Kapoor", "24A91A3333", "B.Sc Physics", "8.0 CGPA", "31/31/2025"],   # not a date
               ["Kabir Sethi", "24A91A4444", "X", "8.0 CGPA", day(10)],                  # course too short
           ])

    subjects = [("CS301", "Operating Systems", 4), ("CS302", "Database Systems", 4),
                ("CS303", "Computer Networks", 3), ("CS304", "Software Engineering", 3),
                ("HS301", "Professional Ethics", 2), ("CS305", "Networks Lab", 2)]
    grades = [(92, "O"), (84, "A+"), (76, "A"), (68, "B+"), (61, "B")]
    memo_rows = []
    for name, reg in [STUDENT, (f"{rng.choice(FIRST)} {rng.choice(LAST)}", f"24A91A{rng.randint(1000, 9999)}")]:
        for code, title, credits in subjects:
            m, g = rng.choice(grades)
            memo_rows.append([name, reg, "B.Tech Computer Science and Engineering", "V", day(20),
                              code, title, credits, m, g])
    _write(OUT / "institution" / "memos-2-students.csv",
           ["student_name", "reg_no", "course", "semester", "issue_date",
            "subject_code", "subject_name", "credits", "marks", "grade"], memo_rows)


def employer_files(session, rng):
    certs = session.exec(select(Certificate).where(Certificate.doc_type == "certificate")).all()
    active = [c for c in certs if c.status == CertificateStatus.ACTIVE]
    revoked = [c for c in certs if c.status == CertificateStatus.REVOKED]
    if len(active) < 20:
        raise SystemExit("Fewer than 20 active certificates: run python -m scripts.seed_demo first.")
    head = ["cert_code", "student_name", "reg_no"]
    row = lambda c: [c.cert_code, c.student_name, c.reg_no]

    _write(OUT / "employer" / "bulk-20-all-valid.csv", head, [row(c) for c in rng.sample(active, 20)])

    mixed = [row(c) for c in rng.sample(active, 40)]
    for c in rng.sample(active, 3):                      # someone else's name on a real ID
        mixed.append([c.cert_code, "Rahul Verma", c.reg_no])
    for c in rng.sample(active, 2):                      # right name, wrong register number
        mixed.append([c.cert_code, c.student_name, "22A91A0000"])
    mixed += [row(c) for c in revoked[:1]]
    mixed += [["CG-Z9Z9Z9", "Kiran Rao", "22A91A7777"], ["CG-ZZ7QXP", "Meera Shah", "22A91A8888"]]
    mixed += [["CG-12", "Dev Patel", "22A91A9999"], ["not-an-id", "Asha Nair", "22A91A6666"]]
    while len(mixed) < 50:
        mixed.append(row(rng.choice(active)))
    rng.shuffle(mixed)
    _write(OUT / "employer" / "bulk-50-mixed.csv", head, mixed[:50])

    _write(OUT / "employer" / "bulk-ids-only.csv", ["cert_code"],
           [[c.cert_code] for c in rng.sample(active, 15)])
    _write(OUT / "employer" / "bulk-other-column-names.csv", ["Certificate_ID", "Student_Name", "Reg_No"],
           [row(c) for c in rng.sample(active, 10)])
    _write(OUT / "employer" / "bulk-500-rows.csv", head, [row(rng.choice(active)) for _ in range(500)])

    # R4 validation: each of these is refused with a clear message, nothing is checked.
    _write(OUT / "invalid" / "bulk-missing-cert-code-column.csv", ["student_name", "reg_no"],
           [[c.student_name, c.reg_no] for c in active[:5]])
    _write(OUT / "invalid" / "bulk-501-rows-too-many.csv", head, [row(rng.choice(active)) for _ in range(501)])
    _write(OUT / "invalid" / "bulk-header-only-empty.csv", head, [])
    _write(OUT / "invalid" / "bulk-not-utf8.csv", head,
           [[active[0].cert_code, "Zoë Fernández", active[0].reg_no]], encoding="latin-1")
    (OUT / "invalid" / "bulk-wrong-file-type.txt").write_text(
        "cert_code\n" + "\n".join(c.cert_code for c in active[:5]) + "\n", encoding="utf-8")


def main():
    init_db()
    rng = random.Random(2026)
    institution_files(rng)
    with Session(engine) as session:
        employer_files(session, rng)
    print(f"Sample import files written to {OUT}")


if __name__ == "__main__":
    main()
