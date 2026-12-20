"""R3: bulk verification of 50 certificates, consent-based sharing, every
verification logged with the employer, and the PDF report. Needs Ganache (a
throwaway contract is deployed for the run)."""
import csv
import io

from tests.conftest import login

STUDENT_REG = "22A91A0512"


def _name(i):
    return f"Candidate {chr(65 + i // 26)}{chr(97 + i % 26)}"     # letters only, as names must be


def _issue_batch(client, chain, n=50):
    institution = login(client, "institution")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["student_name", "reg_no", "course", "marks", "issue_date"])
    for i in range(n):
        w.writerow([_name(i), STUDENT_REG if i == 0 else f"24TEST{i:04d}", "B.Tech CSE",
                    "8.1 CGPA", "2026-06-14"])
    r = client.post("/api/certificates/batch", headers=institution,
                    files={"file": ("batch.csv", buf.getvalue().encode(), "text/csv")})
    assert r.status_code == 201, r.text
    return institution, r.json()["certificates"]


def test_bulk_verify_50_under_a_minute_logged_and_exported(client, chain):
    institution, certs = _issue_batch(client, chain)
    revoked = certs[1]["cert_code"]
    assert client.post(f"/api/certificates/{revoked}/revoke", headers=institution).status_code == 200

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["cert_code", "student_name", "reg_no"])
    for c in certs[:46]:
        w.writerow([c["cert_code"], c["student_name"], c["reg_no"]])
    w.writerow([certs[46]["cert_code"], "Wrong Name", ""])
    w.writerow(["CG-Z9Z9Z9", "", ""])
    w.writerow(["not-an-id", "", ""])
    w.writerow([certs[47]["cert_code"], "", ""])

    employer = login(client, "employer")
    r = client.post("/api/employer/bulk", headers=employer,
                    files={"file": ("candidates.csv", buf.getvalue().encode(), "text/csv")})
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["total"] == 50
    assert job["elapsed_ms"] < 60_000
    assert job["summary"] == {"valid": 46, "revoked": 1, "details_differ": 1, "unknown": 1, "invalid": 1}
    by_code = {row["cert_code"]: row for row in job["rows"]}
    assert by_code[revoked]["result"] == "revoked"
    # The record's own name is never sent back to the employer.
    assert _name(46) not in r.text

    # Every row is in the verification log with the employer and a time.
    history = client.get("/api/verifications?limit=100", headers=employer).json()
    bulk_rows = [h for h in history if h["method"] == "bulk"]
    assert len(bulk_rows) >= 50
    assert all(h["actor"] == "employer@certiguard.demo (employer)" and h["created_at"] for h in bulk_rows)

    pdf = client.get(f"/api/employer/bulk/{job['id']}/report.pdf", headers=employer)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert pdf.headers["content-type"] == "application/pdf"

    other = login(client, "employer2")
    assert client.get(f"/api/employer/bulk/{job['id']}/report.pdf", headers=other).status_code == 404

    admin = login(client, "admin")
    actions = [e["action"] for e in client.get("/api/admin/audit", headers=admin).json()]
    for a in ("batch_issue", "revoke", "bulk_verify", "report_exported"):
        assert a in actions


def test_employer_sees_a_certificate_only_after_the_student_consents(client, chain):
    _, certs = _issue_batch(client, chain, n=2)
    code = certs[0]["cert_code"]               # belongs to the demo student
    student, employer = login(client, "student"), login(client, "employer")

    assert client.get(f"/api/certificates/{code}", headers=employer).status_code == 403
    assert client.post(f"/api/employer/shared/{code}/verify", headers=employer).status_code == 403
    anon = client.get(f"/api/certificates/{code}/verify").json()
    assert anon["verdict"] == "genuine" and anon["holder"] is None      # public QR check: verdict only

    mine = client.get("/api/student/certificates", headers=student).json()
    assert code in [m["certificate"]["cert_code"] for m in mine]
    employers = client.get("/api/student/employers", headers=student).json()
    emp_id = next(e["id"] for e in employers if e["name"] == "Priya Nair")
    other_code = certs[1]["cert_code"]        # not the student's
    assert client.post("/api/student/consents", json={"cert_code": other_code, "employer_id": emp_id},
                       headers=student).status_code == 404
    r = client.post("/api/student/consents", json={"cert_code": code, "employer_id": emp_id}, headers=student)
    assert r.status_code == 201
    consent_id = r.json()["id"]

    assert client.get(f"/api/certificates/{code}", headers=employer).status_code == 200
    shared = client.get("/api/employer/shared", headers=employer).json()
    assert code in [s["certificate"]["cert_code"] for s in shared]
    v = client.post(f"/api/employer/shared/{code}/verify", headers=employer).json()
    assert v["verdict"] == "genuine" and v["holder"]["student_name"]
    # Another employer still can't see it.
    assert client.get(f"/api/certificates/{code}", headers=login(client, "employer2")).status_code == 403

    assert client.delete(f"/api/student/consents/{consent_id}", headers=student).status_code == 200
    assert client.get(f"/api/certificates/{code}", headers=employer).status_code == 403

    admin = login(client, "admin")
    actions = [e["action"] for e in client.get("/api/admin/audit", headers=admin).json()]
    assert "consent_given" in actions and "consent_withdrawn" in actions
