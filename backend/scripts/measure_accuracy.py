"""Measure R2: OCR field accuracy, tamper detection and speed.

Run from the backend folder, with Ganache running:
    python -m scripts.measure_accuracy

It uses a throwaway contract and a temporary database, so the demo data is
never touched. It issues 20 certificates with fictional names, then verifies:
  * the 20 genuine certificates (as PNG),
  * the same 20 as "scan-like" copies (slight rotation, blur, JPEG),
  * 5 of them as PDFs,
  * 10 tampered copies (name, marks or date changed; the QR code is kept),
    half re-rendered and half painted over like a manual edit.
Then the same for marks memos: 20 memos with 7 subjects each, verified as
PNG, scan-like copy and PDF, plus 10 forged copies (a grade, marks-only,
the SGPA, or the name changed).
Results go to docs/evidence/accuracy.json and docs/evidence/accuracy.md.
"""
import json
import os
import random
import statistics
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="certiguard_measure_"))
os.environ["CERTIGUARD_DATABASE_URL"] = f"sqlite:///{(WORK / 'measure.db').as_posix()}"

from PIL import Image, ImageFilter  # noqa: E402
from sqlmodel import Session  # noqa: E402

from app import config  # noqa: E402
from app.db.database import engine, init_db  # noqa: E402
from app.db.models import Verdict  # noqa: E402
from app.services import blockchain, issuance, verifier  # noqa: E402
from app.services import certificates as C  # noqa: E402
from app.services import memos as M  # noqa: E402
from scripts import board_memos as BM  # noqa: E402
from scripts import audit_samples as AS  # noqa: E402

REQUIRED = ["student_name", "reg_no", "marks", "issue_date"]   # the four fields R2 names
FIRST = ["Aarav", "Diya", "Kiran", "Meera", "Rohan", "Sneha", "Vikram", "Lakshmi", "Arjun", "Pooja",
         "Nikhil", "Kavya", "Siddharth", "Ananya", "Harsha", "Divya", "Teja", "Swathi", "Manoj", "Bhavana"]
LAST = ["Reddy", "Sharma", "Varma", "Naidu", "Iyer", "Rao", "Kumar", "Patnaik", "Menon", "Chowdary"]
COURSES = ["B.Tech Computer Science and Engineering", "B.Tech Electronics and Communication",
           "B.Sc Physics", "MBA Finance", "B.Com Accounting", "M.Tech Data Science"]


def make_records(rng, n=20):
    out = []
    for i in range(n):
        style = i % 3
        marks = (f"{rng.randint(55, 99)}%" if style == 0 else
                 f"{rng.randint(6, 9)}.{rng.randint(10, 99)} CGPA" if style == 1 else
                 f"{rng.randint(280, 495)}/500")
        out.append({"student_name": f"{FIRST[i]} {rng.choice(LAST)}",
                    "reg_no": f"2{rng.randint(1, 5)}A91A{rng.randint(1, 9)}{rng.randint(100, 599)}",
                    "course": rng.choice(COURSES), "marks": marks,
                    "issue_date": date(2024, 1, 1) + timedelta(days=rng.randint(0, 900))})
    return out


def tampered_value(key, value, rng):
    if key == "student_name":
        return f"{rng.choice([f for f in FIRST if f not in value])} {value.split()[-1]}"
    if key == "marks":
        digits = [i for i, ch in enumerate(value) if ch.isdigit()]
        i = digits[0]
        return value[:i] + str(int(value[i]) % 9 + 1) + value[i + 1:]   # always a different digit
    return value + timedelta(days=rng.choice([1, 30, 365]))


def scan_like(img, rng):
    angle = rng.choice([-0.8, -0.5, 0.5, 0.8])
    img = img.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor="white")
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    w, h = img.size
    return img.resize((int(w * 0.85), int(h * 0.85)), Image.LANCZOS)


def make_memos(rng, n=20):
    from scripts.seed_demo import SUBJECTS, grade_for
    out = []
    for i in range(n):
        subs = []
        for code, name, credits in SUBJECTS:
            m = rng.randint(36, 99)
            subs.append({"subject_code": code, "subject_name": name, "credits": credits,
                         "marks": str(m), "grade": grade_for(m)})
        header = {"student_name": f"{FIRST[(i + 7) % len(FIRST)]} {rng.choice(LAST)}",
                  "reg_no": f"2{rng.randint(1, 5)}A91A{rng.randint(1, 9)}{rng.randint(100, 599)}",
                  "course": rng.choice(COURSES[:3]), "semester": rng.choice(["II", "III", "IV", "V", "VI"]),
                  "issue_date": date(2024, 1, 1) + timedelta(days=rng.randint(0, 900))}
        out.append({"header": header, "subjects": subs, "sgpa": M.compute_sgpa(subs)})
    return out


def _off(res):
    """The checks that didn't match, for the report."""
    return [{"label": f["label"], "read": f["read"], "note": f["note"], "readable": f["readable"]}
            for f in res.fields or [] if not f["match"]]


def measure_memos(session, rng, run):
    """Memo verification on 20 issued memos. Returns (summary, cases)."""
    memo_list = make_memos(rng)
    docs, tx = issuance.issue_memos(session, memo_list)
    print(f"Issued {len(docs)} marks memos in one transaction (block {tx['block_number']})")
    cases, rows = [], {"genuine": [0, 0], "scan_like": [0, 0]}

    def score_rows(res, memo, bucket):
        for f in res.fields or []:
            if f["key"].startswith("subject:"):
                rows[bucket][0] += f["match"]
                rows[bucket][1] += 1

    imgs = []
    for doc, memo in zip(docs, memo_list):
        img = M.render_memo(doc.cert_code, memo["header"], memo["subjects"], memo["sgpa"])
        imgs.append(img)
        p = WORK / f"{doc.cert_code}_memo.png"
        img.save(p)
        res = run(p)
        score_rows(res, memo, "genuine")
        cases.append({"set": "memo_genuine", "file": p.name, "verdict": res.verdict.value,
                      "ok": res.verdict == Verdict.GENUINE, "mismatched": res.mismatched, "off": _off(res), "ms": res.elapsed_ms})
    for doc, memo, img in zip(docs, memo_list, imgs):
        p = WORK / f"{doc.cert_code}_memo_scan.jpg"
        scan_like(img, rng).save(p, quality=80)
        res = run(p)
        score_rows(res, memo, "scan_like")
        cases.append({"set": "memo_scan_like", "file": p.name, "verdict": res.verdict.value,
                      "ok": res.verdict == Verdict.GENUINE, "mismatched": res.mismatched, "off": _off(res), "ms": res.elapsed_ms})
    for doc, memo in list(zip(docs, memo_list))[:5]:
        p = WORK / f"{doc.cert_code}_memo.pdf"
        p.write_bytes(M.render_bytes(doc.cert_code, memo["header"], memo["subjects"], memo["sgpa"], "PDF"))
        res = run(p)
        cases.append({"set": "memo_pdf", "file": p.name, "verdict": res.verdict.value,
                      "ok": res.verdict == Verdict.GENUINE, "mismatched": res.mismatched, "off": _off(res), "ms": res.elapsed_ms})

    plan = ["grade"] * 4 + ["marks"] * 3 + ["sgpa"] * 2 + ["student_name"]
    for i, what in enumerate(plan):
        doc, memo, img = docs[i], memo_list[i], imgs[i]
        row = rng.randrange(len(memo["subjects"]))
        sub = memo["subjects"][row]
        if what == "grade":            # a different grade, grade points fixed to match
            new = "O" if sub["grade"] != "O" else "A+"
            forged, expect, desc = M.paint_over(img, memo["subjects"], ("row", row, "grade"), new), \
                f"subject:{sub['subject_code']}", f"{sub['subject_code']} grade {sub['grade']} → {new}"
        elif what == "marks":          # marks only (grade left as is)
            m = int(sub["marks"])
            new = str(m + 20 if m <= 79 else m - 20)
            forged, expect, desc = M.paint_over(img, memo["subjects"], ("row", row, "marks"), new), \
                f"subject:{sub['subject_code']}", f"{sub['subject_code']} marks {sub['marks']} → {new}"
        elif what == "sgpa":
            v = float(memo["sgpa"])
            new = f"{v + 0.85:.2f}" if v + 0.85 <= 10 else f"{v - 0.85:.2f}"
            forged, expect, desc = M.paint_over(img, memo["subjects"], ("sgpa",), new), "sgpa", \
                f"SGPA {memo['sgpa']} → {new}"
        else:
            new = f"{rng.choice([f for f in FIRST if f not in memo['header']['student_name']])} " \
                  f"{memo['header']['student_name'].split()[-1]}"
            forged, expect, desc = M.paint_over(img, memo["subjects"], ("header", "student_name"), new), \
                "student_name", f"Name → {new}"
        p = WORK / f"{doc.cert_code}_memo_tampered_{what}.png"
        forged.save(p)
        res = run(p)
        cases.append({"set": "memo_tampered", "file": p.name, "changed": desc, "verdict": res.verdict.value,
                      "ok": res.verdict == Verdict.TAMPERED and expect in res.mismatched,
                      "mismatched": res.mismatched, "off": _off(res), "ms": res.elapsed_ms})

    def rate(name):
        sel = [c for c in cases if c["set"] == name]
        return {"passed": sum(c["ok"] for c in sel), "total": len(sel)}

    scans = [c for c in cases if c["set"] == "memo_scan_like"]
    summary = {
        "row_read_accuracy": {"correct": rows["genuine"][0], "total": rows["genuine"][1],
                              "accuracy": round(rows["genuine"][0] / rows["genuine"][1], 4)},
        "scan_row_read_accuracy": {"correct": rows["scan_like"][0], "total": rows["scan_like"][1],
                                   "accuracy": round(rows["scan_like"][0] / rows["scan_like"][1], 4)},
        "genuine_pass": rate("memo_genuine"),
        "scan_like_pass": rate("memo_scan_like"),
        "scan_like_unreadable": sum(c["verdict"] == "unreadable" for c in scans),
        "scan_like_false_tampered": sum(c["verdict"] == "tampered" for c in scans),
        "pdf_pass": rate("memo_pdf"),
        "tamper_detection": rate("memo_tampered"),
        "verify_time_ms": {"median": int(statistics.median(c["ms"] for c in cases)),
                           "max": max(c["ms"] for c in cases)},
    }
    return summary, cases


def _flags_row(res, data, edit):
    """Was the edited row the one flagged?"""
    import difflib
    if edit[0] == "grand":
        return "grand_total" in res.mismatched
    want = "".join(ch for ch in data["rows"][edit[0]]["subject"].upper() if ch.isalpha())
    for key in res.mismatched:
        got = "".join(ch for ch in key.upper() if ch.isalpha()).removeprefix("ROW")
        if difflib.SequenceMatcher(None, want, got).ratio() > 0.75:
            return True
    return False


def measure_board_memos(rng, run, n=10):
    """Memos with no CertiGuard ID (a board's own memo): the consistency check.
    n memos in each layout, a phone-photo copy of each, and a careless edit of
    each (one figure changed, nothing else) as a clean render and as a photo."""
    cases = []
    for i in range(2 * n):
        style = "parts" if i % 2 == 0 else "digits"
        data = BM.make(rng, style)
        edit, how = BM.edits_for(data, rng)
        variants = [("board_genuine", BM.render(data), None),
                    ("board_photo", BM.photo_like(BM.render(data), rng), None),
                    ("board_edited", BM.render(data, edit), edit),
                    ("board_edited_photo", BM.photo_like(BM.render(data, edit), rng), edit)]
        for set_name, img, e in variants:
            p = WORK / f"{set_name}_{i:02d}.{'jpg' if 'photo' in set_name else 'png'}"
            img.save(p)
            res = run(p)
            v = res.verdict
            if e is None:      # unread is reported, only a false "contradicts itself" is a failure
                ok = v == Verdict.CONSISTENT if set_name == "board_genuine" else v != Verdict.INCONSISTENT
            else:              # an edit must never pass as consistent
                ok = (v == Verdict.INCONSISTENT and _flags_row(res, data, e)) if set_name == "board_edited" \
                    else v != Verdict.CONSISTENT
            cases.append({"set": set_name, "file": p.name, "style": style, "verdict": v.value,
                          "changed": how if e else "", "mismatched": res.mismatched, "ok": ok,
                          "ms": res.elapsed_ms})

    def count(name, verdict=None):
        sel = [c for c in cases if c["set"] == name]
        return sum(c["verdict"] == verdict for c in sel) if verdict else len(sel)

    def rate(name):
        sel = [c for c in cases if c["set"] == name]
        return {"passed": sum(c["ok"] for c in sel), "total": len(sel)}

    summary = {
        "genuine_consistent": rate("board_genuine"),
        "edited_caught": rate("board_edited"),
        "photo_genuine": {v: count("board_photo", v) for v in ("consistent", "unreadable", "inconsistent")},
        "photo_edited": {v: count("board_edited_photo", v) for v in ("inconsistent", "unreadable", "consistent")},
        "verify_time_ms": {"median": int(statistics.median(c["ms"] for c in cases)),
                           "max": max(c["ms"] for c in cases)},
    }
    return summary, cases


def measure_audit(rng, run, n=10):
    """Documents with no CertiGuard ID: the audit. Fictional internship
    certificates (untouched, duration edited, dated in the future), the
    degree-mill and template samples, and a certificate with a CertiGuard ID
    that was never issued."""
    cases = []

    def add(set_name, path, expect_verdict, expect_flag=None):
        res = run(path)
        ok = res.verdict == expect_verdict and (expect_flag is None or expect_flag in res.mismatched)
        cases.append({"set": set_name, "file": Path(path).name, "verdict": res.verdict.value,
                      "mismatched": res.mismatched, "ok": ok, "ms": res.elapsed_ms})

    for i in range(n):
        data = AS.make(rng)
        p = WORK / f"audit_ok_{i:02d}.png"
        AS.render(data).save(p)
        add("audit_clean", p, Verdict.CONSISTENT)
        p = WORK / f"audit_days_{i:02d}.png"
        AS.render(data, stated_days=AS.wrong_days(data, rng)).save(p)
        add("audit_period", p, Verdict.INCONSISTENT, "period")
        if i < n // 2:
            p = WORK / f"audit_future_{i:02d}.png"
            AS.render(data, issued=AS.future_issue(data)).save(p)
            add("audit_future", p, Verdict.INCONSISTENT, "issue_date")
    samples = config.PROJECT_DIR / "frontend" / "public" / "samples"
    for name, flag in (("diploma-mill.png", "mill"), ("template-fake.png", "template")):
        if (samples / name).exists():
            add("audit_fake", samples / name, Verdict.INCONSISTENT, flag)
    p = WORK / "unknown_id.png"
    C.render_certificate("CG-ZZ7QXP", {"student_name": "Meera Chowdary", "reg_no": "22A91A0588",
                                       "course": "B.Tech", "marks": "9.10 CGPA", "issue_date": "2026-06-14"}).save(p)
    add("audit_unknown_id", p, Verdict.NOT_FOUND)

    def rate(name):
        sel = [c for c in cases if c["set"] == name]
        return {"passed": sum(c["ok"] for c in sel), "total": len(sel)}

    summary = {k: rate(k) for k in ("audit_clean", "audit_period", "audit_future", "audit_fake",
                                    "audit_unknown_id")}
    summary["verify_time_ms"] = {"median": int(statistics.median(c["ms"] for c in cases)),
                                 "max": max(c["ms"] for c in cases)}
    return summary, cases


def main():
    rng = random.Random(2026)
    init_db()
    address, _ = blockchain.deploy_contract()
    config.CONTRACT_ADDRESS = address           # throwaway contract for this run
    print(f"Throwaway contract {address}; working folder {WORK}")

    records = make_records(rng)
    with Session(engine) as session:
        certs, tx = issuance.issue(session, records)
        print(f"Issued {len(certs)} certificates in one transaction (block {tx['block_number']})")

        def run(path):
            return verifier.run_verification(str(path), session)

        cases, field_hits = [], {k: [0, 0] for k in C.FIELDS}

        def score_fields(res, truth):
            for f in res.fields or []:
                ok = f["read"] is not None and C.normalise(f["key"], f["read"]) == C.normalise(f["key"], truth[f["key"]])
                field_hits[f["key"]][0] += ok
                field_hits[f["key"]][1] += 1

        # 1. genuine PNGs
        for cert, truth in zip(certs, records):
            p = WORK / f"{cert.cert_code}.png"
            C.render_certificate(cert.cert_code, truth).save(p)
            res = run(p)
            score_fields(res, truth)
            cases.append({"set": "genuine", "file": p.name, "verdict": res.verdict.value,
                          "ok": res.verdict == Verdict.GENUINE, "mismatched": res.mismatched,
                          "ms": res.elapsed_ms})

        # 2. scan-like copies of the same 20
        scan_hits = {k: [0, 0] for k in C.FIELDS}
        for cert, truth in zip(certs, records):
            p = WORK / f"{cert.cert_code}_scan.jpg"
            scan_like(C.render_certificate(cert.cert_code, truth), rng).save(p, quality=80)
            res = run(p)
            for f in res.fields or []:
                ok = f["read"] is not None and C.normalise(f["key"], f["read"]) == C.normalise(f["key"], truth[f["key"]])
                scan_hits[f["key"]][0] += ok
                scan_hits[f["key"]][1] += 1
            cases.append({"set": "scan_like", "file": p.name, "verdict": res.verdict.value,
                          "ok": res.verdict == Verdict.GENUINE, "mismatched": res.mismatched,
                          "method": res.method.value if res.method else None, "ms": res.elapsed_ms})

        # 3. PDFs
        for cert, truth in list(zip(certs, records))[:5]:
            p = WORK / f"{cert.cert_code}.pdf"
            p.write_bytes(C.render_bytes(cert.cert_code, truth, "PDF"))
            res = run(p)
            cases.append({"set": "pdf", "file": p.name, "verdict": res.verdict.value,
                          "ok": res.verdict == Verdict.GENUINE, "mismatched": res.mismatched,
                          "ms": res.elapsed_ms})

        # 4. tampered: 4 name, 3 marks, 3 date; QR code kept
        plan = ["student_name"] * 4 + ["marks"] * 3 + ["issue_date"] * 3
        for i, key in enumerate(plan):
            cert, truth = certs[i], records[i]
            new = tampered_value(key, truth[key], rng)
            how = "re-rendered" if i % 2 == 0 else "painted over"
            img = (C.render_certificate(cert.cert_code, {**truth, key: new}) if how == "re-rendered"
                   else C.paint_over_field(C.render_certificate(cert.cert_code, truth), key, new))
            p = WORK / f"{cert.cert_code}_tampered_{key}.png"
            img.save(p)
            res = run(p)
            cases.append({"set": "tampered", "file": p.name, "changed": key, "how": how,
                          "from": str(truth[key]), "to": str(new), "verdict": res.verdict.value,
                          "ok": res.verdict == Verdict.TAMPERED and key in res.mismatched,
                          "mismatched": res.mismatched, "ms": res.elapsed_ms})

        # 5. revoked
        issuance.revoke(session, certs[19])
        res = run(WORK / f"{certs[19].cert_code}.png")
        cases.append({"set": "revoked", "file": f"{certs[19].cert_code}.png", "verdict": res.verdict.value,
                      "ok": res.verdict == Verdict.REVOKED, "mismatched": res.mismatched, "ms": res.elapsed_ms})

        # 6. marks memos
        memo_summary, memo_cases = measure_memos(session, rng, run)
        board_summary, board_cases = measure_board_memos(rng, run)
        audit_summary, audit_cases = measure_audit(rng, run)

    def rate(s):
        sel = [c for c in cases if c["set"] == s]
        return {"passed": sum(c["ok"] for c in sel), "total": len(sel)}

    req_hits = sum(field_hits[k][0] for k in REQUIRED)
    req_total = sum(field_hits[k][1] for k in REQUIRED)
    times = [c["ms"] for c in cases + memo_cases]
    summary = {
        "ocr_field_accuracy": {
            "required_fields": REQUIRED,
            "accuracy": round(req_hits / req_total, 4) if req_total else None,
            "correct": req_hits, "total": req_total,
            "per_field": {k: {"correct": v[0], "total": v[1]} for k, v in field_hits.items()},
        },
        "scan_like_field_accuracy": {k: {"correct": v[0], "total": v[1]} for k, v in scan_hits.items()},
        "genuine_pass": rate("genuine"),
        "scan_like_pass": rate("scan_like"),
        "pdf_pass": rate("pdf"),
        "tamper_detection": rate("tampered"),
        "revoked_detection": rate("revoked"),
        "verify_time_ms": {"median": int(statistics.median(times)), "max": max(times),
                           "under_3s": all(t < 3000 for t in times)},
        "batch_issue": {"count": len(certs), "transactions": 1},
        "memos": memo_summary,
        "board_memos": board_summary,
        "audit": audit_summary,
    }
    out_dir = config.PROJECT_DIR / "docs" / "evidence"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "accuracy.json").write_text(json.dumps({"summary": summary, "cases": cases + memo_cases + board_cases + audit_cases}, indent=2),
                                           encoding="utf-8")

    a = summary["ocr_field_accuracy"]
    lines = [
        "# R2 measurement: CertiGuard verification and tamper detection",
        "",
        "Generated by `python -m scripts.measure_accuracy` (throwaway contract, fictional data).",
        "",
        "| Check | Result | Target |",
        "|---|---|---|",
        f"| OCR field accuracy (name, register no., marks, date) on 20 certificates | "
        f"{a['correct']}/{a['total']} = {a['accuracy']:.1%} | ≥ 90% |",
        f"| Tampered certificates detected, with the changed field named | "
        f"{summary['tamper_detection']['passed']}/{summary['tamper_detection']['total']} | 10/10 |",
        f"| Genuine certificates passed (no false alarms) | "
        f"{summary['genuine_pass']['passed']}/{summary['genuine_pass']['total']} | 20/20 |",
        f"| Scan-like copies passed (rotated, blurred, JPEG) | "
        f"{summary['scan_like_pass']['passed']}/{summary['scan_like_pass']['total']} | — |",
        f"| PDFs passed | {summary['pdf_pass']['passed']}/{summary['pdf_pass']['total']} | — |",
        f"| Revoked certificate shows revoked | "
        f"{summary['revoked_detection']['passed']}/{summary['revoked_detection']['total']} | 1/1 |",
        f"| Verification time | median {summary['verify_time_ms']['median']} ms, "
        f"max {summary['verify_time_ms']['max']} ms | < 3000 ms |",
        "",
        "## Tampered cases",
        "",
        "| Field changed | How | From | To | Verdict | Fields flagged |",
        "|---|---|---|---|---|---|",
    ]
    for c in cases:
        if c["set"] == "tampered":
            lines.append(f"| {C.FIELDS[c['changed']]} | {c['how']} | {c['from']} | {c['to']} | "
                         f"{c['verdict']} | {', '.join(C.FIELDS[k] for k in c['mismatched']) or '—'} |")
    ms = memo_summary
    lines += [
        "",
        "## Marks memos (20 memos × 7 subjects)",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| Subject rows read correctly (credits, marks, grade) | {ms['row_read_accuracy']['correct']}/"
        f"{ms['row_read_accuracy']['total']} = {ms['row_read_accuracy']['accuracy']:.1%} |",
        f"| Forged memos detected, with the changed row named | "
        f"{ms['tamper_detection']['passed']}/{ms['tamper_detection']['total']} |",
        f"| Genuine memos passed | {ms['genuine_pass']['passed']}/{ms['genuine_pass']['total']} |",
        f"| PDFs passed | {ms['pdf_pass']['passed']}/{ms['pdf_pass']['total']} |",
        f"| Scan-like copies: subject rows read correctly | {ms['scan_row_read_accuracy']['correct']}/"
        f"{ms['scan_row_read_accuracy']['total']} = {ms['scan_row_read_accuracy']['accuracy']:.1%} |",
        f"| Scan-like copies: genuine / asked for a clearer scan / wrongly flagged | "
        f"{ms['scan_like_pass']['passed']} / {ms['scan_like_unreadable']} / {ms['scan_like_false_tampered']}"
        f" (of {ms['scan_like_pass']['total']}) |",
        f"| Verification time | median {ms['verify_time_ms']['median']} ms, max {ms['verify_time_ms']['max']} ms |",
        "",
        "| Forgery | Verdict | Flagged |",
        "|---|---|---|",
    ]
    for c in memo_cases:
        if c["set"] == "memo_tampered":
            lines.append(f"| {c['changed']} | {c['verdict']} | {', '.join(c['mismatched']) or '—'} |")
    bs = board_summary
    pg, pe = bs["photo_genuine"], bs["photo_edited"]
    lines += [
        "",
        "## Memos without a CertiGuard ID: consistency check (fictional board-style memos)",
        "",
        "A board's own memo has no issued record, so it is checked against itself: marks in figures vs",
        "words, theory + practical = total, grand total vs the subjects. This catches a careless edit,",
        "not a fully retyped forgery, and a consistent memo is not proof that it is real.",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| Untouched memos found consistent (2 layouts) | {bs['genuine_consistent']['passed']}/"
        f"{bs['genuine_consistent']['total']} |",
        f"| Edited memos caught, with the edited row named | {bs['edited_caught']['passed']}/"
        f"{bs['edited_caught']['total']} |",
        f"| Phone-photo copies, untouched: consistent / asked for a clearer photo / wrongly flagged | "
        f"{pg['consistent']} / {pg['unreadable']} / {pg['inconsistent']} |",
        f"| Phone-photo copies, edited: caught / asked for a clearer photo / missed | "
        f"{pe['inconsistent']} / {pe['unreadable']} / {pe['consistent']} |",
        f"| Verification time | median {bs['verify_time_ms']['median']} ms, max {bs['verify_time_ms']['max']} ms |",
    ]
    au = audit_summary

    def r(k):
        return f"{au[k]['passed']}/{au[k]['total']}"
    lines += [
        "",
        "## Documents without a CertiGuard ID: the audit",
        "",
        "Checked on the document itself (QR link, dates, red-flag wording, file details); the result is red",
        "flags or none, never \"genuine\".",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| Untouched certificates: no red flags | {r('audit_clean')} |",
        f"| Duration edited (stated days don't match the dates): flagged | {r('audit_period')} |",
        f"| Dated in the future: flagged | {r('audit_future')} |",
        f"| Degree-mill and unfilled-template samples: flagged | {r('audit_fake')} |",
        f"| Certificate showing a CertiGuard ID that was never issued: unknown ID | {r('audit_unknown_id')} |",
        f"| Verification time | median {au['verify_time_ms']['median']} ms, max {au['verify_time_ms']['max']} ms |",
    ]
    (out_dir / "accuracy.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[4:13]))
    print("\n".join(lines[lines.index("## Marks memos (20 memos × 7 subjects)"):][:12]))
    print("\n".join(lines[lines.index("## Memos without a CertiGuard ID: consistency check (fictional board-style memos)"):]))
    print(f"\nSaved {out_dir / 'accuracy.json'} and accuracy.md")
    # Scan-like memo copies may ask for a clearer scan; that is reported, not a failure.
    failed = [c for c in cases + memo_cases + board_cases + audit_cases
              if not c["ok"] and c["set"] != "memo_scan_like"]
    for c in failed + [c for c in memo_cases if c["set"] == "memo_scan_like" and not c["ok"]]:
        print("NOT OK:", c["set"], c["file"], c["verdict"], c.get("changed", ""), c.get("off", ""))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
