"""R1: issuance and on-chain anchoring, one test per "Done when" check.

1. An institution issues a certificate; its SHA-256 hash is stored on chain.
2. A verification QR code is printed on each certificate.
3. Batch issuance of 50 certificates works in one step from a CSV.
4. A revoked certificate is marked on chain and shows "revoked" when verified.

The chain tests need Ganache (a throwaway contract is deployed for the run).
"""
import csv
import io

import cv2
import numpy as np

from app import config
from app.services import blockchain
from app.services.certificates import canonical_hash, parse_date, read_qr, verify_url
from tests.conftest import login

FIELDS = ["student_name", "reg_no", "course", "marks", "issue_date"]


def _one(i=0, **over):
    row = {"student_name": f"Test Student {chr(65 + i % 26)}", "reg_no": f"24R1T{i:04d}",
           "course": "B.Tech CSE", "marks": "8.4 CGPA", "issue_date": "2026-06-14"}
    row.update(over)
    return row


def _csv(rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode()


def _issue_one(client, headers, i=0):
    r = client.post("/api/certificates", json=_one(i), headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


# --- check 1 -----------------------------------------------------------------
def test_issued_certificate_has_its_sha256_hash_on_chain(client, chain):
    institution = login(client, "institution")
    result = _issue_one(client, institution, 1)
    cert = result["certificates"][0]

    assert result["count"] == 1 and result["tx_hash"].startswith("0x")
    assert len(cert["cert_hash"]) == 64 and int(cert["cert_hash"], 16) >= 0   # SHA-256 hex
    on_chain = blockchain.get_record(bytes.fromhex(cert["cert_hash"]))
    assert on_chain is not None and on_chain["revoked"] is False
    assert on_chain["issuer"].lower() == blockchain.get_default_account().lower()

    # The stored hash is the SHA-256 of the certificate's own fields...
    fields = {**_one(1), "reg_no": "24R1T0001", "issue_date": parse_date("2026-06-14")}
    assert canonical_hash(cert["cert_code"], fields, config.INSTITUTION_NAME) == cert["cert_hash"]
    # ...so changing any field gives a hash the chain has never seen.
    altered = canonical_hash(cert["cert_code"], {**fields, "marks": "9.9 CGPA"}, config.INSTITUTION_NAME)
    assert altered != cert["cert_hash"]
    assert blockchain.get_record(bytes.fromhex(altered)) is None

    admin = login(client, "admin")
    actions = [(e["action"], e["target"]) for e in client.get("/api/admin/audit", headers=admin).json()]
    assert ("issue", cert["cert_code"]) in actions


# --- check 2 -----------------------------------------------------------------
def test_every_certificate_carries_a_qr_code_that_opens_its_verify_page(client, chain):
    institution = login(client, "institution")
    code = _issue_one(client, institution, 2)["certificates"][0]["cert_code"]

    pdf = client.get(f"/api/certificates/{code}/file?fmt=pdf", headers=institution)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    png = client.get(f"/api/certificates/{code}/file?fmt=png", headers=institution)
    assert png.status_code == 200
    image = cv2.imdecode(np.frombuffer(png.content, np.uint8), cv2.IMREAD_COLOR)
    assert read_qr(image) == verify_url(code)

    # Anyone scanning the QR gets a verdict, with no login.
    r = client.get(f"/api/certificates/{code}/verify")
    assert r.status_code == 200 and r.json()["verdict"] == "genuine"


# --- check 3 -----------------------------------------------------------------
def test_batch_of_50_from_a_csv_is_issued_in_one_transaction(client, chain):
    institution = login(client, "institution")
    rows = [_one(100 + i, student_name=f"Batch Student {chr(65 + i // 26)}{chr(97 + i % 26)}")
            for i in range(50)]
    r = client.post("/api/certificates/batch", headers=institution,
                    files={"file": ("batch.csv", _csv(rows), "text/csv")})
    assert r.status_code == 201, r.text
    result = r.json()

    assert result["count"] == 50
    certs = result["certificates"]
    assert len({c["cert_code"] for c in certs}) == 50
    assert {c["tx_hash"] for c in certs} == {result["tx_hash"]}          # one step: one transaction
    assert len({c["batch_id"] for c in certs}) == 1
    assert all(blockchain.verify_hash(bytes.fromhex(c["cert_hash"])) for c in certs)


def test_a_bad_row_rejects_the_whole_batch_and_nothing_is_anchored(client, chain):
    institution = login(client, "institution")
    before = len(client.get("/api/certificates?limit=1000", headers=institution).json())
    rows = [_one(300), _one(301, issue_date="2099-01-01"), _one(302, student_name="")]
    r = client.post("/api/certificates/batch", headers=institution,
                    files={"file": ("bad.csv", _csv(rows), "text/csv")})
    assert r.status_code == 422
    errors = r.json()["detail"]["errors"]
    assert {(e["row"], e["field"]) for e in errors} == {(2, "issue_date"), (3, "student_name")}
    assert len(client.get("/api/certificates?limit=1000", headers=institution).json()) == before


# --- check 4 + "Show in demo: issue 3 certificates and revoke one" ------------
def test_issue_three_revoke_one_and_it_verifies_as_revoked(client, chain):
    institution = login(client, "institution")
    codes = [_issue_one(client, institution, 400 + i)["certificates"][0] for i in range(3)]
    target = codes[2]

    r = client.post(f"/api/certificates/{target['cert_code']}/revoke", headers=institution)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "revoked"

    assert blockchain.get_record(bytes.fromhex(target["cert_hash"]))["revoked"] is True
    assert blockchain.verify_hash(bytes.fromhex(target["cert_hash"])) is False
    assert client.get(f"/api/certificates/{target['cert_code']}/verify").json()["verdict"] == "revoked"
    for c in codes[:2]:
        assert client.get(f"/api/certificates/{c['cert_code']}/verify").json()["verdict"] == "genuine"

    # Revoking twice is refused, and the audit log has the revoke.
    assert client.post(f"/api/certificates/{target['cert_code']}/revoke", headers=institution).status_code == 409
    admin = login(client, "admin")
    actions = [(e["action"], e["target"]) for e in client.get("/api/admin/audit", headers=admin).json()]
    assert ("revoke", target["cert_code"]) in actions


# --- roles (no chain needed: the role check comes first) ----------------------
def test_only_an_institution_can_issue_or_revoke(client):
    for who in ("student", "employer", "admin"):
        h = login(client, who)
        assert client.post("/api/certificates", json=_one(500), headers=h).status_code == 403
        assert client.post("/api/certificates/CG-AAAAAA/revoke", headers=h).status_code == 403
    assert client.post("/api/certificates", json=_one(500)).status_code == 401
