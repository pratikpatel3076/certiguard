# CertiGuard

Certificates are issued with their fingerprint anchored on a blockchain, and
copies are checked field by field so any edit is caught.

**Phase-2 status: R1, R2, R3, R4, R5 and NFR complete.** Every requirement is
mapped to its code, test, screenshot and video time in [EVIDENCE.md](EVIDENCE.md).
Backend tests: 36 passed, 78% coverage (`.\test.ps1`). Measured accuracy:
[docs/evidence/accuracy.md](docs/evidence/accuracy.md). Accessibility:
[docs/evidence/r5-accessibility.md](docs/evidence/r5-accessibility.md).

| Need | Command |
|---|---|
| Set up and start everything | `.\start.ps1` |
| Run every test (unit + API + coverage, type check, E2E) | `.\test.ps1` |
| Reproduce the accuracy numbers | `cd backend; ..\venv\Scripts\python.exe -m scripts.measure_accuracy` |

**Issuing (R1).** An institution issues certificates one at a time or as a CSV
batch (up to 200, one transaction). Each certificate gets an ID (`CG-XXXXXX`)
and a SHA-256 fingerprint of its details, which is stored in the
`CertificateRegistry` contract on Ganache. The PDF/PNG has a QR code linking to
`/verify/<ID>`. Revoking marks it on chain.

**Verifying (R2).** An uploaded certificate is read with Tesseract OCR and its
QR code decoded. The issued record is looked up, its fingerprint checked on
chain, and every printed field (name, register no., course, marks, date)
compared with what was issued. Results: **genuine**, **tampered** (the changed
field is named and highlighted), **revoked**, **unknown ID** (it shows a
CertiGuard ID that was never issued), or **unreadable**. Checking never writes
to the blockchain. Documents without a CertiGuard ID are audited instead (see
below).

**Marks memos.** A semester grade sheet (one row per subject: code, name,
credits, marks, grade and grade points, plus the SGPA) is issued the same way,
from a CSV with one row per subject. Rows sharing `reg_no` + `semester` form one
memo; the SGPA is worked out from the grades (O 10, A+ 9, A 8, B+ 7, B 6, C 5,
P 4, F/Ab 0). Its fingerprint covers the header, every subject row and the SGPA.
When a memo is checked, every subject row is compared, and the changed row is
named (for example, "CS203: Marks doesn't match"). A detail OCR can't read asks
for a clearer scan; it is never passed as genuine or counted as tampering.

```
student_name,reg_no,course,semester,issue_date,subject_code,subject_name,credits,marks,grade
Ananya Raghavan,22A91A0512,B.Tech Computer Science and Engineering,III,2026-06-20,CS201,Data Structures,4,86,A+
```

**Documents without a CertiGuard ID are audited.** Most certificates people
hold (a course certificate, an internship letter, a board's marks memo) were
never issued through CertiGuard, so there is no record to compare them with.
Instead, the document is audited on its own
(`backend/app/services/audit.py`):
- what it says, as read: title, issuer, holder, its own IDs (certificate,
  roll, registration numbers, the ID in an issuer's QR link) and dates;
- its QR code: the issuer's verification link is shown (never opened by the
  server; only http/https links are shown), and the site's name must be printed
  on the document; shortened links are flagged;
- red-flag wording: degree-mill sales lines ("life experience", "no exams
  required", "money back"), unfilled template text, a SAMPLE watermark;
- dates: an issue date in the future, a period whose stated length doesn't
  match its dates ("45 days" vs 18 May to 1 July), a date of birth whose figures
  and words disagree;
- the file: the software that made it, and whether a PDF was saved again long
  after its printed date of issue;
- an AI text-style hint, which never decides the result.

The verdict is **Red flags** or **No red flags**, never "genuine". A
document showing a CertiGuard ID that was never issued is reported as
**Unknown ID**, a red flag.

**Board memos without a CertiGuard ID.** On a memo printed by a school board
(CBSE, a state SSC board), the audit also checks the marks table: each subject's marks in figures against the
same marks in words ("071 / SEVENTY ONE", "94 / NINE FOUR"), theory + practical
= total, and the grand total against the subjects. A figure is only called a
contradiction after its cell has been re-read on its own and two of three reads
agree; anything unclear asks for a sharper photo. The verdict is **Consistent**
or **Contradicts itself**, never "genuine": this catches a careless edit to a
real memo, not a fully retyped forgery, and only the board can confirm a memo
is real. Positional grades (A1, C2...) are not checked, since they come from
rank, not from marks.

Measured with `python -m scripts.measure_accuracy` (fictional data, see
`docs/evidence/accuracy.md`):
- **Certificates:** 80/80 fields read correctly on 20 certificates, 10/10
  tampered certificates caught, 20/20 genuine and 20/20 scan-like copies passed.
- **Marks memos:** 140/140 subject rows read correctly on 20 memos, 10/10
  forged memos caught (grade, marks, SGPA or name changed), 20/20 genuine and
  5/5 PDF memos passed. On scan-like copies, 18–20 of 20 passed and the rest
  asked for a clearer scan; none was wrongly flagged as tampered.
- **Board memos (no CertiGuard ID), consistency check:** on fictional memos in
  two layouts, 20/20 untouched memos found consistent and 20/20 edited memos
  caught with the edited row named; on phone-photo copies, 20/20 consistent and
  20/20 edits caught, none wrongly flagged.
- **Audit of documents with no CertiGuard ID:** on fictional internship
  certificates, 10/10 untouched ones gave no red flags, 10/10 with the stated
  duration edited and 5/5 dated in the future were flagged, the degree-mill and
  unfilled-template samples were flagged (2/2), and a certificate showing a
  CertiGuard ID that was never issued was reported as unknown ID (1/1).
- **Speed:** checks take about 1 s (max ~2.4 s); a real phone photo of a board
  memo takes about 1.5–3 s.

## Architecture

```
            Institution            Student              Employer              Admin
                 │                    │                     │                    │
                 └──────────┬─────────┴──────────┬──────────┴─────────┬──────────┘
                            ▼                    ▼                    ▼
          ┌──────────────────────────────────────────────────────────────────────┐
          │  React + Vite + Tailwind web app (frontend/)                         │
          │  Verify · Issue · Employer bulk · My certificates · Audit log        │
          │  i18n en/te/hi · sound + voice alerts · 360 px · 5-step tour         │
          └───────────────────────────────┬──────────────────────────────────────┘
                                          │ HTTPS/JSON, JWT bearer token
          ┌───────────────────────────────▼──────────────────────────────────────┐
          │  FastAPI (backend/app/main.py, portal.py)                            │
          │  security.py: JWT, bcrypt, role checks (401/403), rate limits (429)  │
          ├──────────────┬───────────────┬────────────────┬──────────────────────┤
          │ issuance.py  │ verifier.py   │ bulk.py        │ audit.py             │
          │ certificates │ ocr.py        │ CSV → PDF      │ memo_selfcheck.py    │
          │ memos.py     │ (Tesseract,   │ report         │ fraud_model.py       │
          │ SHA-256 + QR │  QR decode)   │                │ (advisory AI only)   │
          └──────┬───────┴───────┬───────┴────────┬───────┴──────────┬───────────┘
                 │ anchor/revoke │ read hash      │                  │
          ┌──────▼───────────────▼──────┐   ┌─────▼──────────────────▼───────────┐
          │ Ganache (local Ethereum)    │   │ SQLite via SQLModel                │
          │ CertificateRegistry.sol     │   │ users, certificates, consents,     │
          │ hash → issued / revoked     │   │ verifications, audit log           │
          └─────────────────────────────┘   └────────────────────────────────────┘
```

**Issue:** institution submits one certificate or a CSV → canonical SHA-256 of
the fields → anchored in `CertificateRegistry` (one transaction per batch) →
PDF/PNG rendered with a QR code to `/verify/<CG-ID>`.
**Verify:** upload or QR scan → OCR + QR decode → issued record looked up →
hash checked on chain → every printed field compared → verdict (genuine,
tampered with the field named, revoked, unknown ID, unreadable) → logged.
The blockchain is never written to during a check.

## Project structure

```
CertiGuard/
├── contracts/
│   └── CertificateRegistry.sol  # smart contract (issuers, store/batch store, verify, revoke)
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI web API (issue, revoke, verify, history, health)
│   │   ├── config.py            # all settings (overridable with env vars)
│   │   ├── services/
│   │   │   ├── ocr.py           # file loading (images, PDF) + Tesseract
│   │   │   ├── hashing.py       # SHA-256 file fingerprint
│   │   │   ├── blockchain.py    # contract access, deploy, store/batch/revoke/verify
│   │   │   ├── certificates.py  # IDs, fingerprint, certificate PDF/PNG + QR, field reading
│   │   │   ├── memos.py         # marks memos: CSV, SGPA, memo PDF/PNG, row-by-row reading
│   │   │   ├── memo_selfcheck.py # board memos with no CertiGuard ID: figures vs words vs totals
│   │   │   ├── audit.py         # documents with no CertiGuard ID: QR link, dates, wording, file checks
│   │   │   ├── issuance.py      # validation, CSV batches, issue and revoke
│   │   │   ├── fraud_model.py   # ML classifier: train, evaluate, predict
│   │   │   ├── training_data.py # synthetic training-data generator
│   │   │   └── verifier.py      # verification: QR/ID -> record -> chain -> field compare
│   │   ├── db/                  # SQLite tables: institutions, certificates, verifications
│   │   └── artifacts/           # trained model, metrics, dataset, compiled contract
│   ├── scripts/                 # deploy_contract, seed_demo, measure_accuracy, make_samples
│   ├── desktop/main.py          # PyQt6 desktop UI (temporary)
│   ├── data/                    # machine-local: SQLite DB, contract address (git-ignored)
│   └── requirements.txt
├── frontend/                    # React + Vite + Tailwind website
│   ├── src/                     # pages, components, API client
│   └── public/samples/          # demo certificates, memos + batch CSVs (from seed_demo)
├── demo-certificates/           # 18 numbered demo files, one per outcome (from seed_demo)
├── docs/evidence/               # accuracy.md / accuracy.json (R2 measurement)
└── venv/                        # local virtual environment (not committed)
```

## Quick start (one command)

With Ganache installed, from the project root in PowerShell:

```powershell
.\start.ps1
```

It sets up whatever is missing, then opens the website at http://localhost:5173:
1. The Python environment and packages, and the website packages.
2. A `.env` with fresh secrets. The demo password is `CERTIGUARD_DEMO_PASSWORD` in `.env`.
3. Ganache: started if it isn't running. Open the **subdued-produce** workspace (or Quickstart).
4. The contract and demo data, deployed and seeded when missing or when Ganache was reset.
5. The API (port 8000) and the website (port 5173), each in its own window.

`.\start.ps1 -Reset` wipes and reseeds the demo data. The old database is kept as a dated backup.

## Tests (one command)

```powershell
.\test.ps1
```

| Step | What it checks |
|---|---|
| Backend tests (36) | Issuance, chain anchoring, revocation, verification and tamper detection, memos, the no-ID audit, roles, rate limits, consent, bulk checks. Fails if coverage drops below 60% (currently 78%). Needs Ganache; uses a throwaway contract. |
| Type check | The website code, including a missing Telugu or Hindi string. |
| End-to-end test | In Chrome at phone width: first-run tour, employer login, a forged certificate caught, the result in Telugu, no sideways scrolling. Needs `.\start.ps1` running; skipped with a note otherwise. |

The coverage report is written to `docs/evidence/coverage/index.html`.

The manual steps below do the same thing as `start.ps1`, one at a time.

## Prerequisites

- Python 3.12+ (tested on 3.14)
- [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) at
  `C:\Program Files\Tesseract-OCR\` or on PATH (or set `CERTIGUARD_TESSERACT_CMD`)
- [Ganache](https://archive.trufflesuite.com/ganache/) on `http://127.0.0.1:7545`
- [Node.js](https://nodejs.org/) 20+ for the website

## Setup (Windows PowerShell, from the project root)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
cd backend
python -m app.db.database          # creates backend\data\certiguard.db
python -m scripts.deploy_contract  # deploys the contract to Ganache
cd ..\frontend
npm install
```

## Run

With Ganache running, open two terminals in the project root.

API (http://127.0.0.1:8000, interactive docs at `/docs`):

```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000
```

Website (http://localhost:5173, forwards `/api` to the API):

```powershell
npm run dev --prefix frontend
```

Pages: **Verify** (`/`), **Log in** (`/login`), the QR link page (`/verify/<ID>`) and **How it works**
for everyone; after logging in, **Issue** (institution), **Employer portal** (employer), **My certificates**
(student), **History** (institution, employer, admin) and **Audit log** (admin).

**Every time Ganache starts with a fresh chain** (e.g. Quickstart), run from
`backend`, with the API stopped:

```powershell
Remove-Item data\certiguard.db -ErrorAction SilentlyContinue
python -m scripts.deploy_contract
python -m scripts.seed_demo
```

`seed_demo` issues two demo certificates (revoking one) and two marks memos,
and writes the website's sample files plus `batch-50.csv` and `memos-10.csv`
to `frontend/public/samples`. It also copies every sample into
`demo-certificates/`, numbered in demo order and named after the result each
one shows (genuine, tampered, revoked, unknown ID, the no-ID audits and an
unreadable scan).
`python -m scripts.measure_accuracy` re-measures R2 on a throwaway contract
and database (it leaves the demo untouched).

The old desktop app still works: `cd backend` then `python -m desktop.main`.
Saving Ganache as a workspace keeps the chain (and the contract) between restarts.

## Training the model

```powershell
python -m app.services.fraud_model
```

This regenerates the synthetic dataset, evaluates, retrains and saves
`certificate_classifier.joblib`, `model_metrics.json` and `training_data.csv`.

The model is word + character n-gram TF-IDF with logistic regression, trained on
**2,000 synthetic samples** (9 genuine and 8 fake certificate styles, with
simulated OCR noise). Evaluation:

| Test | Accuracy |
|---|---|
| Random 80/20 split (styles seen in training) | 100% (memorisation, not meaningful) |
| Held-out styles (4-fold, styles never seen) | ~76% |

## Accounts, roles and the employer portal (R3, R4)

Copy `.env.example` to `.env` and set `CERTIGUARD_JWT_SECRET` and `CERTIGUARD_DEMO_PASSWORD`; secrets live only there.
`python -m scripts.seed_demo` creates these fictional accounts, all with the demo password:

| Account | Role | Can do |
|---|---|---|
| institution@certiguard.demo | Institution | Issue, batch-issue, revoke; see its own certificates and History |
| student@certiguard.demo | Student | See own certificates; share one with an employer, or stop sharing |
| employer@certiguard.demo, employer2@certiguard.demo | Employer | Upload checks, bulk-verify a CSV, PDF report, see what students shared |
| admin@certiguard.demo | Admin | Audit log, users, all History |

- Every API route checks the role: no login gives 401, the wrong role gives 403 (and an audit entry).
- Scanning a QR code stays public, but shows the holder's details only to people allowed to see them.
- Logins, uploads, bulk checks and writes are rate-limited per IP; past the limit the API answers 429 with `Retry-After`.
- Passwords are bcrypt hashes; no response includes a hash or the signing secret.
- The audit log records logins, failed logins, refused requests, rate-limit hits, issuing, revoking, consent, bulk checks and report exports.
- Bulk verify: a CSV with `cert_code` and optionally `student_name`, `reg_no` (up to 500 rows). The sample
  `frontend/public/samples/employer-bulk-50.csv` (also `demo-certificates/19-employer-bulk-50.csv`) checks in about a second.

**Tests**: run `.\test.ps1` from the project root (see "Tests (one command)" above). To run only the backend tests, from `backend` with Ganache running: `python -m pytest tests`.

## Languages, alerts and accessibility (R5)

- **Language switch.** The globe menu in the top bar switches every screen between English, తెలుగు and हिंदी. The choice is remembered on that browser. Results are built from codes rather than English sentences, so verdicts, steps, fields and bulk results read naturally in each language. Strings live in `frontend/src/i18n/{en,te,hi}.ts`. A missing Telugu or Hindi string fails `npm run typecheck`.
- **Alerts without reading.** Every result has a shape and colour: a green circle with a tick for genuine, a red octagon with a cross for tampered, revoked or unknown, and an amber triangle for "scan again". It also plays a sound: a rising chime, a double buzz or a single tone. With the speaker button on, the result is read aloud in the chosen language.
- **Voices.** Speech uses the browser's voices. **Demo the Telugu and Hindi voice in Microsoft Edge**, which has online te-IN and hi-IN voices. Chrome on Windows usually has none. When a voice is missing, the page says so and still plays the sound cue.
- **Phones.** Every screen works at 360 px wide without sideways scrolling. Navigation folds into a menu, and tables become one labelled card per row.
- **Onboarding.** A 5-step tour opens on the first visit and can be replayed any time from **Tour** in the top bar (or the menu on phones). Esc closes it.
- **Evidence.** Lighthouse accessibility reports at 360 px are in `docs/evidence/lighthouse/` (all four public pages score 100). The checklist is in `docs/evidence/r5-accessibility.md`.

## Known limitations

- **Only CertiGuard-issued certificates can be proven.** Others are audited for
  red flags; the AI text check inside the audit (synthetic training data, ~76% on
  unseen styles) is a hint, never a verdict.
- **Field comparison relies on OCR.** Very poor photos can leave a field
  unreadable, which is flagged rather than passed.
- **The audit can't prove a document is real.** It catches careless edits and
  obvious fakes (contradicting numbers, impossible dates, template or
  degree-mill text); a carefully retyped forgery with consistent details gets
  "no red flags". Only the issuer's own records can confirm a document.
- **Marks memos are compared row by row only on CertiGuard's own memo layout.**
  A board's own memo gets the consistency check, which expects the marks also
  written in words.
  Heavily degraded memo scans may ask for a clearer scan (about 1 in 10 in
  testing), most often on a lone F grade.
- **Accuracy was measured on CertiGuard's own certificate layout** with
  fictional data, including rotated/blurred/JPEG copies, not on real scans.
- **Changing the database or redeploying** loses the link between issued
  records and the chain; re-seed after a Ganache reset.

## Configuration

| Environment variable           | Default                                               |
|--------------------------------|-------------------------------------------------------|
| `CERTIGUARD_TESSERACT_CMD`     | `C:\Program Files\Tesseract-OCR\tesseract.exe`, else PATH |
| `CERTIGUARD_GANACHE_URL`       | `http://127.0.0.1:7545`                               |
| `CERTIGUARD_CONTRACT_ADDRESS`  | read from `backend/data/contract_deployment.json`     |
| `CERTIGUARD_MODEL_PATH`        | `backend/app/artifacts/certificate_classifier.joblib` |
| `CERTIGUARD_DATABASE_URL`      | `sqlite:///backend/data/certiguard.db`                |
| `CERTIGUARD_INSTITUTION_NAME`  | `Northbridge Institute of Technology` (fictional)     |
| `CERTIGUARD_PUBLIC_URL`        | `http://localhost:5173` (base of the QR-code links)   |
