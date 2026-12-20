// Typed client for the CertiGuard FastAPI backend (proxied at /api by Vite).

export type Verdict = "genuine" | "tampered" | "revoked" | "not_found" | "unreadable" | "consistent" | "inconsistent" | "error";
export type StepState = "done" | "found" | "not_found" | "skipped" | "failed" | "warning";
export type Method = "qr" | "ocr" | "link" | "bulk";
export type Role = "institution" | "student" | "employer" | "admin";

/* ---- login token (sessionStorage: gone when the tab closes) ---- */
const TOKEN_KEY = "certiguard.token";
export const getToken = () => sessionStorage.getItem(TOKEN_KEY);
export const setToken = (t: string | null) =>
  t ? sessionStorage.setItem(TOKEN_KEY, t) : sessionStorage.removeItem(TOKEN_KEY);
/** Fired when the server says the login is no longer valid. */
export const LOGOUT_EVENT = "certiguard:logout";

function withAuth(init?: RequestInit): RequestInit {
  const token = getToken();
  if (!token) return init ?? {};
  const headers = new Headers(init?.headers);
  headers.set("Authorization", `Bearer ${token}`);
  return { ...init, headers };
}

export interface Step {
  key: string;
  label: string;
  state: StepState;
  detail: string;
}

export interface FieldCheck {
  key: string;
  label: string;
  read: string | null;
  match: boolean;
  /** false: couldn't be read (asks for a clearer scan; never counted as tampering) */
  readable: boolean;
  /** which part of a memo subject row differs, e.g. "Grade doesn't match" */
  note: string | null;
}

export type DocType = "certificate" | "memo";

export interface VerifyResponse {
  id: number;
  filename: string;
  verdict: Verdict;
  message: string;
  method: Method | null;
  cert_code: string | null;
  doc_type: DocType | null;
  fields: FieldCheck[] | null;
  mismatched: string[];
  holder: { student_name: string; course: string; issue_date: string; institution: string | null } | null;
  cert_hash: string | null;
  tx_hash: string | null;
  block_number: number | null;
  issuer: string | null;
  registered_at: string | null;
  revoked_at: string | null;
  ai_prob_original: number | null;
  audit: Audit | null;
  ocr_text: string;
  steps: Step[];
  elapsed_ms: number;
  checked_at: string;
}

/** A document with no CertiGuard ID is audited on its own. */
export type AuditState = "pass" | "warn" | "fail" | "info";
export interface AuditCheck { key: string; label: string; state: AuditState; detail: string }
export interface AuditFact { label: string; value: string; link: string | null }
export interface Audit { checks: AuditCheck[]; facts: AuditFact[]; verify_url: string | null }

export interface Subject {
  subject_code: string;
  subject_name: string;
  credits: string;
  marks: string;
  grade: string;
}

export interface Certificate {
  cert_code: string;
  doc_type: DocType;
  semester: string | null;
  subjects: Subject[] | null;
  student_name: string;
  reg_no: string;
  course: string;
  marks: string;
  issue_date: string;
  status: "active" | "revoked";
  cert_hash: string;
  tx_hash: string | null;
  block_number: number | null;
  batch_id: string | null;
  verify_url: string;
  created_at: string;
  revoked_at: string | null;
  revoke_tx_hash: string | null;
}

export interface CertificateInput {
  student_name: string;
  reg_no: string;
  course: string;
  marks: string;
  issue_date: string;
}

export interface IssueResult {
  count: number;
  tx_hash: string;
  block_number: number;
  elapsed_ms: number;
  certificates: Certificate[];
}

export interface FieldError {
  row: number | null;
  field: string;
  message: string;
}

export interface VerificationRow {
  id: number;
  filename: string;
  cert_code: string | null;
  verdict: Verdict;
  method: Method | null;
  mismatched_fields: string | null;
  message: string | null;
  elapsed_ms: number | null;
  actor: string | null;
  created_at: string;
}

interface Check {
  ok: boolean;
  detail: string;
}

export interface Health {
  ok: boolean;
  ocr: Check;
  model: Check & { held_out_accuracy: number | null; samples: number | null };
  blockchain: Check & { address?: string; chain_id?: number; block?: number };
}

export interface Stats {
  total: number;
  by_verdict: Record<Verdict, number>;
  issued: number;
  revoked: number;
}

export interface Evidence {
  ocr_field_accuracy: { accuracy: number; correct: number; total: number };
  tamper_detection: { passed: number; total: number };
  genuine_pass: { passed: number; total: number };
  scan_like_pass: { passed: number; total: number };
  verify_time_ms: { median: number; max: number };
  memos?: {
    row_read_accuracy: { correct: number; total: number; accuracy: number };
    tamper_detection: { passed: number; total: number };
    genuine_pass: { passed: number; total: number };
    scan_like_pass: { passed: number; total: number };
    verify_time_ms: { median: number; max: number };
  };
}

/** An API error; `fieldErrors` is filled for invalid certificate details. */
export class ApiError extends Error {
  fieldErrors: FieldError[];
  status: number;
  constructor(message: string, fieldErrors: FieldError[] = [], status = 0) {
    super(message);
    this.fieldErrors = fieldErrors;
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, withAuth(init));
  } catch {
    throw new ApiError("Can't reach the CertiGuard server. Start the backend on port 8000.");
  }
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    let fieldErrors: FieldError[] = [];
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (body.detail?.message) {
        detail = body.detail.message;
        fieldErrors = body.detail.errors ?? [];
      }
    } catch {
      /* keep status text */
    }
    if (res.status === 401 && getToken()) {
      setToken(null);
      window.dispatchEvent(new Event(LOGOUT_EVENT));
    }
    if (res.status >= 500 && res.status !== 503 && !detail.startsWith("Something went wrong")) {
      detail = "The server isn't responding. Check that the backend is running on port 8000.";
    }
    throw new ApiError(detail, fieldErrors, res.status);
  }
  return res.json() as Promise<T>;
}

export function verifyCertificate(file: File): Promise<VerifyResponse> {
  const body = new FormData();
  body.append("file", file);
  return request<VerifyResponse>("/api/verify", { method: "POST", body });
}

export const verifyByCode = (code: string) =>
  request<VerifyResponse>(`/api/certificates/${encodeURIComponent(code)}/verify`);

export const issueCertificate = (input: CertificateInput) =>
  request<IssueResult>("/api/certificates", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });

export function issueBatch(file: File): Promise<IssueResult> {
  const body = new FormData();
  body.append("file", file);
  return request<IssueResult>("/api/certificates/batch", { method: "POST", body });
}

/** Marks memos from a CSV: one row per subject; rows sharing reg_no + semester form one memo. */
export function issueMemos(file: File): Promise<IssueResult> {
  const body = new FormData();
  body.append("file", file);
  return request<IssueResult>("/api/memos/batch", { method: "POST", body });
}

export const listCertificates = () => request<Certificate[]>("/api/certificates");
export const revokeCertificate = (code: string) =>
  request<Certificate>(`/api/certificates/${encodeURIComponent(code)}/revoke`, { method: "POST" });
export const certificateFileUrl = (code: string, fmt: "pdf" | "png" = "pdf") =>
  `/api/certificates/${encodeURIComponent(code)}/file?fmt=${fmt}`;

/** Download a protected file (the login token can't ride on a plain link). */
export async function downloadFile(path: string, filename: string) {
  let res: Response;
  try {
    res = await fetch(path, withAuth());
  } catch {
    throw new ApiError("Can't reach the CertiGuard server.");
  }
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try { const b = await res.json(); if (typeof b.detail === "string") detail = b.detail; } catch { /* keep */ }
    throw new ApiError(detail, [], res.status);
  }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const getHealth = () => request<Health>("/api/health");
export const getHistory = (limit = 50) => request<VerificationRow[]>(`/api/verifications?limit=${limit}`);
export const getStats = () => request<Stats>("/api/stats");
export const getEvidence = () => request<Evidence>("/api/evidence");

/* ---------------------------------------------------------------- accounts */
export interface User { id: number; email: string; name: string; role: Role; organisation: string | null }

export async function login(email: string, password: string): Promise<User> {
  const r = await request<{ token: string; user: User }>("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  setToken(r.token);
  return r.user;
}
export const getMe = () => request<User>("/api/auth/me");

/* ----------------------------------------------------------------- student */
export interface Share { id: number; employer: string; organisation: string | null; shared_at: string }
export interface StudentCertificate { certificate: Certificate; shares: Share[] }
export interface Employer { id: number; name: string; organisation: string | null }

export const getMyCertificates = () => request<StudentCertificate[]>("/api/student/certificates");
export const getEmployers = () => request<Employer[]>("/api/student/employers");
export const giveConsent = (cert_code: string, employer_id: number) =>
  request<{ id: number; already: boolean }>("/api/student/consents", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cert_code, employer_id }),
  });
export const withdrawConsent = (id: number) =>
  request<{ ok: boolean }>(`/api/student/consents/${id}`, { method: "DELETE" });

/* ---------------------------------------------------------------- employer */
export type BulkResult = "valid" | "details_differ" | "revoked" | "unknown" | "tampered" | "invalid" | "error";
export interface BulkRow {
  row: number; cert_code: string; result: BulkResult; detail: string; issuer: string | null; on_chain: boolean;
}
export interface BulkJob {
  id: number; filename: string; total: number; elapsed_ms: number; created_at: string;
  summary: Partial<Record<BulkResult, number>>; labels: Record<BulkResult, string>; rows?: BulkRow[];
}
export interface SharedCertificate { consent_id: number; shared_at: string; certificate: Certificate }

export function bulkVerify(file: File): Promise<BulkJob> {
  const body = new FormData();
  body.append("file", file);
  return request<BulkJob>("/api/employer/bulk", { method: "POST", body });
}
export const listBulkJobs = () => request<BulkJob[]>("/api/employer/bulk");
export const getBulkJob = (id: number) => request<BulkJob>(`/api/employer/bulk/${id}`);
export const bulkReportPath = (id: number) => `/api/employer/bulk/${id}/report.pdf`;
export const getShared = () => request<SharedCertificate[]>("/api/employer/shared");
export const verifyShared = (code: string) =>
  request<VerifyResponse>(`/api/employer/shared/${encodeURIComponent(code)}/verify`, { method: "POST" });

/* ------------------------------------------------------------------- admin */
export interface AuditRow {
  id: number; actor: string; role: Role | null; action: string; target: string | null;
  detail: string | null; ip: string | null; created_at: string;
}
export const getAuditLog = (limit = 200) => request<AuditRow[]>(`/api/admin/audit?limit=${limit}`);
export const getUsers = () => request<User[]>("/api/admin/users");
