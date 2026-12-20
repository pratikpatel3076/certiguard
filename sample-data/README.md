# Sample files to import (R1–R4)

All names and companies are fictional. The employer files use the certificate IDs issued
right now; after a demo reset, `python -m scripts.seed_demo` rebuilds them (or run
`python -m scripts.make_import_samples` from `backend`).

## Institution: Issue page

| File | Import with | Expected result |
|---|---|---|
| institution/issue-3-certificates.csv | Batch issue | R1: 3 certificates in one transaction; revoke one afterwards |
| institution/issue-batch-50.csv | Batch issue | R1: 50 certificates in one step, one transaction |
| institution/issue-batch-10.csv | Batch issue | 10 certificates issued in one transaction; the first is the demo student's |
| institution/memos-2-students.csv | Marks memos | 2 memos (6 subjects each); one is the demo student's |
| institution/issue-batch-with-errors.csv | Batch issue | Refused, nothing issued: 5 rows, each with its error named (R4 input validation) |

## Employer: Employer portal, Bulk verify

| File | Expected result |
|---|---|
| employer/bulk-50-mixed.csv | 50 rows: 40 valid, 5 details differ, 1 revoked, 2 unknown IDs, 2 invalid rows |
| employer/bulk-20-all-valid.csv | 20 valid |
| employer/bulk-ids-only.csv | 15 valid (only the cert_code column) |
| employer/bulk-other-column-names.csv | 10 valid (headers Certificate_ID, Student_Name, Reg_No are accepted) |
| employer/bulk-500-rows.csv | 500 valid, the maximum, in about 12 s |

## Invalid files (R4): each is refused with a clear message

| File | Answer |
|---|---|
| invalid/bulk-missing-cert-code-column.csv | 422: needs a cert_code column |
| invalid/bulk-501-rows-too-many.csv | 422: at most 500 certificates per file |
| invalid/bulk-header-only-empty.csv | 422: no rows to check |
| invalid/bulk-not-utf8.csv | 422: not a UTF-8 CSV |
| invalid/bulk-wrong-file-type.txt | 415: upload a .csv file |

Documents to upload on the Verify page (PNG and PDF) are in `demo-certificates/`.

Institution files can be imported again at any time: each import issues new certificates with new IDs.
