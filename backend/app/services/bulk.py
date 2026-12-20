"""Employer bulk verification (R3): a CSV of certificate IDs checked against
the issued records and the blockchain, and a PDF report of the results.

CSV columns (header row required):
  cert_code      required, e.g. CG-EB2SDA
  student_name   optional: checked against the record if given
  reg_no         optional: checked against the record if given

The employer learns only whether each certificate is valid and whether the
details they supplied match. The record's own values (name, register
number, marks) are never sent back: an employer sees those only when the
student has shared the certificate with them.
"""
import csv
import io
import re
import time
from datetime import datetime

from app import config
from app.db.models import Certificate, Verdict
from app.services import verifier
from app.services.certificates import find_code_in_text

CODE_HEADERS = ("cert_code", "certificate_id", "certificate_code", "code", "id")

RESULTS = {
    "valid": "Valid",
    "details_differ": "Details differ",
    "revoked": "Revoked",
    "unknown": "Unknown ID",
    "tampered": "Record altered",
    "invalid": "Invalid row",
    "error": "Not checked",
}


class BulkError(ValueError):
    pass


def _norm(s):
    return re.sub(r"\s+", " ", (s or "").strip()).casefold()


def parse_csv(data: bytes):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise BulkError("The file isn't a UTF-8 CSV.")
    reader = csv.DictReader(io.StringIO(text))
    headers = {(h or "").strip().lower(): h for h in (reader.fieldnames or [])}
    code_col = next((headers[h] for h in CODE_HEADERS if h in headers), None)
    if code_col is None:
        raise BulkError("The CSV needs a cert_code column (the certificate IDs to check).")
    name_col, reg_col = headers.get("student_name"), headers.get("reg_no")
    rows = []
    for i, rec in enumerate(reader, start=2):        # row 1 is the header
        if not any((v or "").strip() for v in rec.values() if isinstance(v, str)):
            continue
        rows.append({"row": i, "cert_code": (rec.get(code_col) or "").strip(),
                     "student_name": (rec.get(name_col) or "").strip() if name_col else "",
                     "reg_no": (rec.get(reg_col) or "").strip() if reg_col else ""})
        if len(rows) > config.MAX_BULK_ROWS:
            raise BulkError(f"At most {config.MAX_BULK_ROWS} certificates per file.")
    if not rows:
        raise BulkError("The CSV has no rows to check.")
    return rows


def check_row(session, row):
    """One CSV row -> result dict, plus the verifier result (None if not run)."""
    out = {"row": row["row"], "cert_code": row["cert_code"].upper() or "-", "result": "invalid",
           "detail": "", "issuer": None, "on_chain": False}
    code = find_code_in_text(row["cert_code"]) if len(row["cert_code"]) <= 20 else None
    if code is None:
        out["detail"] = "Not a CertiGuard ID (expected CG- and 6 characters)"
        return out, None
    out["cert_code"] = code
    r = verifier.check_code(code, session)
    out["issuer"] = r.issuer
    if r.verdict == Verdict.GENUINE:
        cert = session.get(Certificate, r.certificate_id)
        differ = []
        if row["student_name"] and _norm(row["student_name"]) != _norm(cert.student_name):
            differ.append("name")
        if row["reg_no"] and _norm(row["reg_no"]) != _norm(cert.reg_no):
            differ.append("register number")
        out["on_chain"] = True
        if differ:
            out["result"] = "details_differ"
            out["detail"] = f"The {' and '.join(differ)} you gave don't match the issued record"
        else:
            given = [k for k, v in (("name", row["student_name"]), ("register number", row["reg_no"])) if v]
            out["result"] = "valid"
            out["detail"] = ("Issued and valid on the blockchain"
                             + (f"; {' and '.join(given)} match" if given else ""))
    elif r.verdict == Verdict.REVOKED:
        out["result"], out["detail"] = "revoked", "Issued, then revoked by the institution"
    elif r.verdict == Verdict.NOT_FOUND:
        out["result"], out["detail"] = "unknown", "No certificate with this ID was ever issued"
    elif r.verdict == Verdict.TAMPERED:
        out["result"], out["detail"] = "tampered", "The stored record no longer matches the blockchain"
    else:
        out["result"], out["detail"] = "error", r.message or "Couldn't be checked"
    return out, r


def summarise(results):
    counts = {k: 0 for k in RESULTS}
    for r in results:
        counts[r["result"]] += 1
    return {k: v for k, v in counts.items() if v}


# ------------------------------------------------------------- PDF report --
def _latin(s):
    return str(s if s is not None else "").encode("latin-1", "replace").decode("latin-1")


def report_pdf(job, rows, summary, employer, contract_address=None) -> bytes:
    from fpdf import FPDF

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_title(f"CertiGuard verification report #{job.id}")
    pdf.set_author("CertiGuard")
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(20, 33, 61)
    pdf.cell(0, 10, "CertiGuard verification report", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(80, 84, 96)
    created = job.created_at.strftime("%d %b %Y, %H:%M UTC") if isinstance(job.created_at, datetime) else job.created_at
    meta = [("Report", f"#{job.id}  ({_latin(job.filename)})"),
            ("Checked by", _latin(f"{employer.name}" + (f", {employer.organisation}" if employer.organisation else "")
                                  + f"  <{employer.email}>")),
            ("Checked at", created),
            ("Certificates", f"{job.total} checked in {job.elapsed_ms / 1000:.1f} s")]
    if contract_address:
        meta.append(("Blockchain registry", contract_address))
    for k, v in meta:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(38, 6, k)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, _latin(v), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(20, 33, 61)
    pdf.cell(0, 7, "Summary", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(40, 40, 48)
    pdf.cell(0, 6, _latin("   ".join(f"{RESULTS[k]}: {v}" for k, v in summary.items())),
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    widths = (12, 28, 34, 116)
    colours = {"valid": (29, 122, 75), "details_differ": (154, 98, 16), "revoked": (184, 50, 42),
               "unknown": (184, 50, 42), "tampered": (184, 50, 42), "invalid": (95, 98, 110),
               "error": (95, 98, 110)}

    def header():
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_fill_color(234, 236, 242)
        pdf.set_text_color(20, 33, 61)
        for w, h in zip(widths, ("Row", "Certificate", "Result", "Details")):
            pdf.cell(w, 7, h, border=0, fill=True)
        pdf.ln(7)

    header()
    for r in rows:
        if pdf.get_y() > 270:
            pdf.add_page()
            header()
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(40, 40, 48)
        pdf.cell(widths[0], 6, str(r["row"]))
        pdf.set_font("Courier", "", 9)
        pdf.cell(widths[1], 6, _latin(r["cert_code"])[:12])
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(*colours.get(r["result"], (40, 40, 48)))
        pdf.cell(widths[2], 6, RESULTS.get(r["result"], r["result"]))
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(40, 40, 48)
        pdf.cell(widths[3], 6, _latin(r["detail"])[:80], new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(230, 232, 238)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + sum(widths), pdf.get_y())

    pdf.ln(5)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(110, 114, 126)
    pdf.multi_cell(0, 4.5, _latin(
        "Each certificate ID was looked up in CertiGuard's issued records and its SHA-256 fingerprint checked "
        "on the blockchain registry. Every check is recorded in CertiGuard's audit log with the employer and "
        "time. Issued records' personal details are not included in this report."))
    return bytes(pdf.output())


def timed(fn, *a, **k):
    t = time.perf_counter()
    out = fn(*a, **k)
    return out, int((time.perf_counter() - t) * 1000)
