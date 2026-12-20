"""R2: verification and tamper detection, through the real upload endpoint.

Issued certificates and marks memos are rendered, uploaded, then edited the way
a forger would and uploaded again. Documents with no CertiGuard ID go through
the audit (no red flags / red flags), never "genuine".

The issued-document tests need Ganache (a throwaway contract is deployed).
"""
import io
import pathlib
from datetime import date

import pytest
from PIL import Image
from sqlmodel import Session

from app.db.database import engine
from app.services import certificates as C
from app.services import issuance
from app.services import memos as M
from scripts.seed_demo import SUBJECTS, grade_for
from tests.conftest import login

DEMO = pathlib.Path(__file__).resolve().parents[2] / "demo-certificates"


def _upload(client, headers, name, data):
    r = client.post("/api/verify", files={"file": (name, data)}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


# --- issued certificates -------------------------------------------------------
@pytest.fixture(scope="module")
def issued_cert(client, chain):
    institution = login(client, "institution")
    record = {"student_name": "Meera Kulkarni", "reg_no": "24R1V0007", "course": "B.Tech CSE",
              "marks": "8.4 CGPA", "issue_date": "2026-06-14"}
    r = client.post("/api/certificates", json=record, headers=institution)
    assert r.status_code == 201, r.text
    code = r.json()["certificates"][0]["cert_code"] if "certificates" in r.json() else r.json()["cert_code"]
    png = client.get(f"/api/certificates/{code}/file?fmt=png", headers=institution)
    assert png.status_code == 200
    return code, record, Image.open(io.BytesIO(png.content)).convert("RGB")


def test_an_untouched_certificate_verifies_as_genuine(client, issued_cert):
    code, _, img = issued_cert
    res = _upload(client, login(client, "employer"), "genuine.png", _png(img))
    assert res["verdict"] == "genuine"
    assert res["cert_code"] == code
    assert all(f["match"] for f in res["fields"])


@pytest.mark.parametrize("key,new", [("marks", "9.9 CGPA"), ("student_name", "Meena Kulkarni")])
def test_an_edited_field_is_caught_and_named(client, issued_cert, key, new):
    _, _, img = issued_cert
    forged = C.paint_over_field(img, key, new)
    res = _upload(client, login(client, "employer"), f"forged-{key}.png", _png(forged))
    assert res["verdict"] == "tampered"
    assert key in res["mismatched"]


def test_a_revoked_certificate_verifies_as_revoked(client, chain):
    institution = login(client, "institution")
    record = {"student_name": "Arjun Menon", "reg_no": "24R1V0008", "course": "B.Tech ECE",
              "marks": "7.9 CGPA", "issue_date": "2026-06-14"}
    body = client.post("/api/certificates", json=record, headers=institution).json()
    code = body["certificates"][0]["cert_code"] if "certificates" in body else body["cert_code"]
    assert client.post(f"/api/certificates/{code}/revoke", headers=institution).status_code == 200
    png = client.get(f"/api/certificates/{code}/file?fmt=png", headers=institution).content
    res = _upload(client, login(client, "employer"), "revoked.png", png)
    assert res["verdict"] == "revoked"


# --- issued marks memos --------------------------------------------------------
@pytest.fixture(scope="module")
def issued_memo(client, chain):
    marks = [91, 78, 66, 84, 72, 58, 95]
    subjects = [{"subject_code": c, "subject_name": n, "credits": cr, "marks": str(m), "grade": grade_for(m)}
                for (c, n, cr), m in zip(SUBJECTS, marks)]
    header = {"student_name": "Kavya Reddy", "reg_no": "23A91A0512", "course": "B.Tech Computer Science and Engineering",
              "semester": "III", "issue_date": date(2026, 6, 20)}
    memo = {"header": header, "subjects": subjects, "sgpa": M.compute_sgpa(subjects)}
    with Session(engine) as s:
        docs, _ = issuance.issue_memos(s, [memo])
        code = docs[0].cert_code
    return code, memo, M.render_memo(code, header, subjects, memo["sgpa"])


def test_an_untouched_marks_memo_verifies_as_genuine(client, issued_memo):
    _, _, img = issued_memo
    res = _upload(client, login(client, "employer"), "memo.png", _png(img))
    assert res["verdict"] == "genuine", res["mismatched"]


def test_a_changed_memo_grade_is_caught_on_its_subject_row(client, issued_memo):
    _, memo, img = issued_memo
    row = 2                                            # MA201, grade B+
    forged = M.paint_over(img, memo["subjects"], ("row", row, "grade"), "O")
    res = _upload(client, login(client, "employer"), "memo-forged.png", _png(forged))
    assert res["verdict"] == "tampered"
    assert f"subject:{memo['subjects'][row]['subject_code']}" in res["mismatched"]


def test_a_memo_pdf_verifies_like_the_png(client, issued_memo):
    code, memo, _ = issued_memo
    pdf = M.render_bytes(code, memo["header"], memo["subjects"], memo["sgpa"], "PDF")
    res = _upload(client, login(client, "employer"), "memo.pdf", pdf)
    assert res["verdict"] == "genuine", res["mismatched"]


# --- documents with no CertiGuard ID: audited, never "genuine" -----------------
NO_ID = [
    ("10-no-id-degree-no-red-flags.png", "consistent"),
    ("11-no-id-internship-no-red-flags.png", "consistent"),
    ("12-no-id-internship-duration-edited.png", "inconsistent"),
    ("13-no-id-internship-future-date.png", "inconsistent"),
    ("14-no-id-diploma-mill.png", "inconsistent"),
    ("15-no-id-unfilled-template.png", "inconsistent"),
    ("16-no-id-board-memo-consistent.png", "consistent"),
    ("17-no-id-board-memo-mark-edited.png", "inconsistent"),
    ("18-unreadable-blank-scan.png", "unreadable"),
]


@pytest.mark.parametrize("name,expected", NO_ID)
def test_documents_without_an_id_get_an_audit_verdict(client, name, expected):
    res = _upload(client, login(client, "employer"), name, (DEMO / name).read_bytes())
    assert res["verdict"] == expected, (res["verdict"], res.get("mismatched"))
    assert res["verdict"] != "genuine"


def test_an_id_that_was_never_issued_is_unknown(client, chain):
    img = C.render_certificate("CG-ZZZZZZ", {"student_name": "Nobody Here", "reg_no": "00X0000",
                                             "course": "B.Sc", "marks": "70%", "issue_date": "2026-01-01"})
    res = _upload(client, login(client, "employer"), "unknown.png", _png(img))
    assert res["verdict"] == "not_found"


# --- upload guards ---------------------------------------------------------------
def test_wrong_file_type_is_refused(client):
    r = client.post("/api/verify", files={"file": ("notes.txt", b"hello")}, headers=login(client, "employer"))
    assert r.status_code == 415


def test_a_guest_cannot_upload(client):
    r = client.post("/api/verify", files={"file": ("x.png", b"\x89PNG")})
    assert r.status_code == 401
