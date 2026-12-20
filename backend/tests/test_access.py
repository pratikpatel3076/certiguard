"""R4: logins, roles (403), validation, rate limits (429), data protection and
the audit log. These need no blockchain."""
from app import config
from tests.conftest import PASSWORD, login


def test_login_gives_a_token_and_no_password_hash(client):
    r = client.post("/api/auth/login", json={"email": "employer@certiguard.demo", "password": PASSWORD})
    assert r.status_code == 200
    body = r.json()
    assert body["token"] and body["user"]["role"] == "employer"
    assert "password" not in r.text and "hash" not in r.text


def test_wrong_password_is_refused_without_saying_which_part_was_wrong(client):
    bad = client.post("/api/auth/login", json={"email": "employer@certiguard.demo", "password": "nope"})
    unknown = client.post("/api/auth/login", json={"email": "nobody@certiguard.demo", "password": "nope"})
    assert bad.status_code == unknown.status_code == 401
    assert bad.json() == unknown.json()


def test_no_token_is_401_and_a_forged_token_is_401(client):
    assert client.get("/api/verifications").status_code == 401
    forged = {"Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIiwicm9sZSI6ImFkbWluIn0.bad"}
    assert client.get("/api/admin/audit", headers=forged).status_code == 401


def test_each_role_gets_403_outside_its_job(client):
    student, employer, institution = login(client, "student"), login(client, "employer"), login(client, "institution")
    cert = {"student_name": "A B", "reg_no": "X1", "course": "C", "marks": "1", "issue_date": "2026-01-01"}
    assert client.post("/api/certificates", json=cert, headers=student).status_code == 403
    assert client.post("/api/certificates", json=cert, headers=employer).status_code == 403
    assert client.post("/api/certificates/CG-ABCDEF/revoke", headers=employer).status_code == 403
    assert client.get("/api/admin/audit", headers=employer).status_code == 403
    assert client.get("/api/admin/audit", headers=institution).status_code == 403
    files = {"file": ("x.csv", b"cert_code\nCG-ABCDEF\n", "text/csv")}
    assert client.post("/api/employer/bulk", files=files, headers=institution).status_code == 403
    assert client.post("/api/verify", files={"file": ("a.png", b"x", "image/png")}, headers=student).status_code == 403
    assert client.get("/api/student/certificates", headers=employer).status_code == 403
    assert client.get("/api/certificates", headers=student).status_code == 403


def test_admin_can_read_the_audit_log_and_it_records_refusals(client):
    employer = login(client, "employer")
    client.get("/api/admin/audit", headers=employer)               # refused, and logged
    client.post("/api/auth/login", json={"email": "admin@certiguard.demo", "password": "wrong"})
    admin = login(client, "admin")
    entries = client.get("/api/admin/audit", headers=admin).json()
    actions = {(e["action"], e["actor"]) for e in entries}
    assert ("access_denied", "employer@certiguard.demo") in actions
    assert ("login_failed", "admin@certiguard.demo") in actions
    assert ("login", "admin@certiguard.demo") in actions
    assert all("wrong" not in (e["detail"] or "") for e in entries)   # passwords are never logged
    assert all(e["created_at"] for e in entries)


def test_login_is_rate_limited_with_429(client):
    codes = [client.post("/api/auth/login", json={"email": "x@certiguard.demo", "password": "p"}).status_code
             for _ in range(config.RATE_LIMITS["login"] + 2)]
    assert codes[:config.RATE_LIMITS["login"]] == [401] * config.RATE_LIMITS["login"]
    assert codes[-1] == 429
    r = client.post("/api/auth/login", json={"email": "x@certiguard.demo", "password": "p"})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_bad_input_is_rejected_cleanly(client):
    assert client.post("/api/auth/login", json={"email": "", "password": ""}).status_code == 422
    assert client.post("/api/auth/login", content=b"not json",
                       headers={"Content-Type": "application/json"}).status_code == 422
    employer = login(client, "employer")
    assert client.get("/api/verifications?limit=0", headers=employer).status_code == 422
    files = {"file": ("x.txt", b"hello", "text/plain")}
    assert client.post("/api/employer/bulk", files=files, headers=employer).status_code == 415
    files = {"file": ("x.csv", b"name\nnobody\n", "text/csv")}
    assert client.post("/api/employer/bulk", files=files, headers=employer).status_code == 422
    files = {"file": ("x.csv", b"\xff\xfe\x00bad", "text/csv")}
    assert client.post("/api/employer/bulk", files=files, headers=employer).status_code == 422
    student = login(client, "student")
    assert client.post("/api/student/consents", json={"cert_code": "CG-ABCDEF", "employer_id": 0},
                       headers=student).status_code == 422


def test_accounts_list_never_includes_password_hashes(client):
    admin = login(client, "admin")
    r = client.get("/api/admin/users", headers=admin)
    assert r.status_code == 200 and len(r.json()) >= 4
    assert "password" not in r.text and "$2b$" not in r.text


def test_signing_secret_is_not_in_the_code():
    from pathlib import Path
    src = "".join(p.read_text(encoding="utf-8") for p in (Path(config.APP_DIR)).rglob("*.py"))
    assert config.JWT_SECRET not in src
