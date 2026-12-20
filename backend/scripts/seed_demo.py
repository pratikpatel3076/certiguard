"""Issue the demo certificates and marks memos on the CURRENT chain and write
the website's "Try a sample" files, a 50-student certificate CSV and a
10-student marks-memo CSV for batch issuance.

Run from the backend folder after `python -m scripts.deploy_contract`
(re-run it whenever Ganache starts a fresh chain):
    python -m scripts.seed_demo

All names are fictional.
"""
import csv
import io
import random
from datetime import date, timedelta

from sqlmodel import Session

from app import config
from app.db.database import engine, init_db
from app.services import certificates as C
from app.services import issuance
from app.services import memos as M

OUT = config.PROJECT_DIR / "frontend" / "public" / "samples"

DEMO = [
    {"student_name": "Ananya Raghavan", "reg_no": "22A91A0512", "course": "B.Tech Computer Science and Engineering",
     "marks": "8.72 CGPA", "issue_date": "2026-06-14"},
    {"student_name": "Rohit Kumar Varma", "reg_no": "22A91A0447", "course": "B.Tech Electronics and Communication",
     "marks": "78%", "issue_date": "2026-06-14"},
]

FIRST = ["Aarav", "Diya", "Kiran", "Meera", "Rohan", "Sneha", "Vikram", "Lakshmi", "Arjun", "Pooja", "Nikhil",
         "Kavya", "Siddharth", "Harsha", "Divya", "Teja", "Swathi", "Manoj", "Bhavana", "Ravi", "Anjali", "Varun",
         "Keerthi", "Sai", "Nandini"]
LAST = ["Reddy", "Sharma", "Varma", "Naidu", "Iyer", "Rao", "Kumar", "Patnaik", "Menon", "Chowdary"]
COURSES = ["B.Tech Computer Science and Engineering", "B.Tech Electronics and Communication",
           "B.Tech Mechanical Engineering", "B.Sc Physics", "MBA Finance"]


# Fictional semester-III subjects for the memo demo.
SUBJECTS = [("CS201", "Data Structures", "4"), ("CS202", "Digital Logic Design", "3"),
            ("MA201", "Probability and Statistics", "4"), ("CS203", "Object Oriented Programming", "3"),
            ("CS204", "Database Management Systems", "3"), ("HS201", "Professional Communication", "2"),
            ("CS205", "Data Structures Lab", "1.5")]


def grade_for(marks):
    for cut, g in ((90, "O"), (80, "A+"), (70, "A"), (60, "B+"), (50, "B"), (45, "C"), (40, "P")):
        if marks >= cut:
            return g
    return "F"


def memo_rows(name, reg, marks_list, semester="III", issued="2026-06-20",
              course="B.Tech Computer Science and Engineering"):
    return [{"student_name": name, "reg_no": reg, "course": course, "semester": semester,
             "issue_date": issued, "subject_code": c, "subject_name": n, "credits": cr,
             "marks": str(m), "grade": grade_for(m)} for (c, n, cr), m in zip(SUBJECTS, marks_list)]


def write_memo_csv(path, n=10, seed=10):
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        name = f"{FIRST[i % len(FIRST)]} {rng.choice(LAST)}"
        rows += memo_rows(name, f"23A91A{rng.randint(1000, 9999)}", [rng.randint(42, 98) for _ in SUBJECTS])
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=M.CSV_COLUMNS)
        w.writeheader()
        w.writerows(rows)


def write_batch_csv(path, n=50, seed=50):
    rng = random.Random(seed)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(list(C.FIELDS))
        for i in range(n):
            marks = (f"{rng.randint(60, 98)}%" if i % 2 else f"{rng.randint(6, 9)}.{rng.randint(10, 99)} CGPA")
            w.writerow([f"{FIRST[i % len(FIRST)]} {rng.choice(LAST)}", f"23A91A{rng.randint(1000, 9999)}",
                        rng.choice(COURSES), marks,
                        (date(2026, 5, 1) + timedelta(days=rng.randint(0, 40))).isoformat()])


def write_board_samples(seed=19):
    """Two fictional board-style memos with no CertiGuard ID, for the
    consistency check: one untouched, one with a mark edited (73 -> 93 in
    figures, words left as SEVENTY THREE)."""
    from scripts import board_memos as BM
    data = BM.make(random.Random(seed), "parts")
    data["name"], data["roll"] = "KAVYA REDDY", "24816093"
    row = data["rows"][1]
    row["theory"], row["prac"], row["total"] = 43, 30, 73
    BM.render(data).save(OUT / "board-memo.png")
    BM.render(data, (1, "total", 93)).save(OUT / "board-memo-edited.png")


def write_audit_samples(seed=23):
    """Documents with no CertiGuard record, for the audit: a fictional
    internship certificate, the same one with its duration edited and with a
    future date of issue, and a certificate showing a CertiGuard ID that was
    never issued."""
    from sqlmodel import select
    from app.db.models import Certificate
    from scripts import audit_samples as AS
    data = AS.make(random.Random(seed))
    AS.render(data).save(OUT / "internship.png")
    AS.render(data, stated_days=AS.wrong_days(data, random.Random(seed))).save(OUT / "internship-edited.png")
    AS.render(data, issued=AS.future_issue(data)).save(OUT / "internship-future.png")
    with Session(engine) as session:
        code = "CG-ZZ7QXP"
        while session.exec(select(Certificate).where(Certificate.cert_code == code)).first():
            code = C.new_cert_code()
    fields = {"student_name": "Meera Chowdary", "reg_no": "22A91A0588",
              "course": "B.Tech Computer Science and Engineering", "marks": "9.10 CGPA", "issue_date": "2026-06-14"}
    C.render_certificate(code, fields).save(OUT / "unknown-id.png")


# The demo set: every outcome, numbered in the order to show them.
DEMO_SET = [
    ("issued-certificate.png", "01-genuine-certificate.png"),
    ("issued-certificate.pdf", "02-genuine-certificate.pdf"),
    ("tampered-marks.png", "03-tampered-marks-changed.png"),
    ("tampered-name.png", "04-tampered-name-changed.png"),
    ("revoked-certificate.png", "05-revoked-certificate.png"),
    ("unknown-id.png", "06-unknown-certiguard-id.png"),
    ("issued-memo.png", "07-genuine-marks-memo.png"),
    ("tampered-memo-grade.png", "08-tampered-memo-grade-changed.png"),
    ("tampered-memo-marks.png", "09-tampered-memo-marks-changed.png"),
    ("genuine-degree.png", "10-no-id-degree-no-red-flags.png"),
    ("internship.png", "11-no-id-internship-no-red-flags.png"),
    ("internship-edited.png", "12-no-id-internship-duration-edited.png"),
    ("internship-future.png", "13-no-id-internship-future-date.png"),
    ("diploma-mill.png", "14-no-id-diploma-mill.png"),
    ("template-fake.png", "15-no-id-unfilled-template.png"),
    ("board-memo.png", "16-no-id-board-memo-consistent.png"),
    ("board-memo-edited.png", "17-no-id-board-memo-mark-edited.png"),
    ("blank-scan.png", "18-unreadable-blank-scan.png"),
    ("employer-bulk-50.csv", "19-employer-bulk-50.csv"),
]


def write_demo_folder():
    """Copy every sample into demo-certificates/ with names that say what each shows."""
    import shutil
    folder = config.PROJECT_DIR / "demo-certificates"
    folder.mkdir(exist_ok=True)
    for src, dst in DEMO_SET:
        if (OUT / src).exists():
            shutil.copyfile(OUT / src, folder / dst)
    print(f"Demo set ({len(DEMO_SET)} files) written to {folder}")


def main():
    init_db()
    OUT.mkdir(parents=True, exist_ok=True)
    with Session(engine) as session:
        certs, tx = issuance.issue(session, DEMO)
        good, to_revoke = certs
        print(f"Issued {good.cert_code} and {to_revoke.cert_code} (block {tx['block_number']})")

        fields = issuance.record_fields(good)
        img = C.render_certificate(good.cert_code, fields)
        img.save(OUT / "issued-certificate.png")
        (OUT / "issued-certificate.pdf").write_bytes(C.render_bytes(good.cert_code, fields, "PDF"))
        # Forgeries of the genuine one: same QR code, one detail changed.
        C.render_certificate(good.cert_code, {**fields, "marks": "9.72 CGPA"}).save(OUT / "tampered-marks.png")
        C.paint_over_field(img, "student_name", "Rahul Verma").save(OUT / "tampered-name.png")

        C.render_certificate(to_revoke.cert_code, issuance.record_fields(to_revoke)).save(
            OUT / "revoked-certificate.png")
        issuance.revoke(session, to_revoke)
        print(f"Revoked {to_revoke.cert_code}")

        # Marks memos: one genuine (plus two forged copies), one more for the list.
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=M.CSV_COLUMNS)
        w.writeheader()
        w.writerows(memo_rows("Ananya Raghavan", "22A91A0512", [86, 74, 91, 68, 79, 83, 95]))
        w.writerows(memo_rows("Rohit Kumar Varma", "22A91A0447", [64, 58, 71, 52, 77, 69, 88]))
        memo_list = M.parse_csv(buf.getvalue().encode("utf-8"))
        issued_memos, tx = issuance.issue_memos(session, memo_list)
        memo = issued_memos[0]
        subs, header = M.load_subjects(memo), M.memo_header(memo)
        print(f"Issued memos {', '.join(m.cert_code for m in issued_memos)} (block {tx['block_number']})")
        img = M.render_memo(memo.cert_code, header, subs, memo.marks)
        img.save(OUT / "issued-memo.png")
        # Grade raised A -> O on Digital Logic Design (GP fixed too, as a careful forger would).
        M.paint_over(img, subs, ("row", 1, "grade"), "O").save(OUT / "tampered-memo-grade.png")
        # Marks raised 68 -> 88 on Object Oriented Programming.
        M.paint_over(img, subs, ("row", 3, "marks"), "88").save(OUT / "tampered-memo-marks.png")

        # Demo accounts (one per role) and the employer's 50-row bulk CSV (R3, R4).
        from scripts import seed_users
        seed_users.ensure_users(session)
        seed_users.write_bulk_csv(session)
        print("Demo accounts ready (password: CERTIGUARD_DEMO_PASSWORD in .env); employer-bulk-50.csv written")

    write_board_samples()
    write_audit_samples()
    write_batch_csv(OUT / "batch-50.csv")
    write_memo_csv(OUT / "memos-10.csv")
    print(f"Samples, batch-50.csv and memos-10.csv written to {OUT}")
    write_demo_folder()
    from scripts import make_import_samples      # sample-data/ uses the IDs issued above
    make_import_samples.main()


if __name__ == "__main__":
    main()
