import { useEffect, useRef, useState } from "react";
import {
  certificateFileUrl, downloadFile, issueBatch, issueCertificate, issueMemos, listCertificates, revokeCertificate,
  ApiError, type Certificate, type CertificateInput, type FieldError, type IssueResult,
} from "../api";
import { useI18n, type Key } from "../i18n";
import { useAlerts } from "../alerts";
import VerdictIcon from "../components/VerdictIcon";

const EMPTY: CertificateInput = { student_name: "", reg_no: "", course: "", marks: "", issue_date: "" };
const FORM_FIELDS: { key: keyof CertificateInput; hint: boolean; type?: string }[] = [
  { key: "student_name", hint: true },
  { key: "reg_no", hint: true },
  { key: "course", hint: true },
  { key: "marks", hint: true },
  { key: "issue_date", hint: false, type: "date" },
];

export default function IssuePage() {
  const { t, tn, err } = useI18n();
  const { announce } = useAlerts();
  const [form, setForm] = useState<CertificateInput>(EMPTY);
  const [fieldErrors, setFieldErrors] = useState<FieldError[]>([]);
  const [busy, setBusy] = useState<"one" | "batch" | "memo" | null>(null);
  const [notice, setNotice] = useState<{ kind: "ok" | "bad"; text: string; errors?: FieldError[] } | null>(null);
  const [certs, setCerts] = useState<Certificate[] | null>(null);
  const [csv, setCsv] = useState<File | null>(null);
  const csvRef = useRef<HTMLInputElement>(null);
  const [memoCsv, setMemoCsv] = useState<File | null>(null);
  const memoRef = useRef<HTMLInputElement>(null);

  const refresh = () => listCertificates().then(setCerts).catch((e) => setNotice({ kind: "bad", text: err(e) }));
  useEffect(() => { refresh(); }, []);

  function issued(r: IssueResult) {
    const memo = r.certificates[0]?.doc_type === "memo";
    const what = r.count === 1
      ? t(memo ? "iss.oneMemo" : "iss.oneCert", { code: r.certificates[0].cert_code })
      : t(memo ? "iss.manyMemo" : "iss.manyCert", { n: r.count });
    setNotice({ kind: "ok", text: t("iss.anchored", { what, block: r.block_number ?? "", s: (r.elapsed_ms / 1000).toFixed(1) }) });
    announce("ok", what);
    refresh();
  }

  function failed(e: unknown) {
    const fe = e instanceof ApiError ? e.fieldErrors : [];
    setNotice({ kind: "bad", text: err(e), errors: fe.filter((f) => f.row !== null) });
    setFieldErrors(fe.filter((f) => f.row === null));
    announce("bad", t("speak.issueFailed"));
  }

  async function submitOne(e: React.FormEvent) {
    e.preventDefault();
    setBusy("one"); setNotice(null); setFieldErrors([]);
    try {
      issued(await issueCertificate(form));
      setForm(EMPTY);
    } catch (err) { failed(err); } finally { setBusy(null); }
  }

  async function submitBatch() {
    if (!csv) return;
    setBusy("batch"); setNotice(null); setFieldErrors([]);
    try {
      issued(await issueBatch(csv));
      setCsv(null);
      if (csvRef.current) csvRef.current.value = "";
    } catch (err) { failed(err); } finally { setBusy(null); }
  }

  async function submitMemos() {
    if (!memoCsv) return;
    setBusy("memo"); setNotice(null); setFieldErrors([]);
    try {
      issued(await issueMemos(memoCsv));
      setMemoCsv(null);
      if (memoRef.current) memoRef.current.value = "";
    } catch (err) { failed(err); } finally { setBusy(null); }
  }

  async function revoke(c: Certificate) {
    if (!window.confirm(t("iss.confirmRevoke", { doc: t(c.doc_type === "memo" ? "doc.memo" : "doc.certificate"), code: c.cert_code, name: c.student_name }))) return;
    try {
      await revokeCertificate(c.cert_code);
      const text = t("iss.revokedOk", { code: c.cert_code });
      setNotice({ kind: "ok", text });
      announce("info", text);
      refresh();
    } catch (err) { failed(err); }
  }

  const errFor = (k: string) => fieldErrors.find((f) => f.field === k)?.message;

  return (
    <div className="space-y-10">
      <div className="max-w-[42rem] space-y-2">
        <h1 className="type-display text-[2rem] sm:text-5xl">{t("iss.title")}</h1>
        <p className="text-base sm:text-lg text-ink-soft leading-relaxed">{t("iss.intro")}</p>
      </div>

      {notice && (
        <div role={notice.kind === "bad" ? "alert" : "status"}
             className={`rounded-lg p-4 flex gap-3 ${notice.kind === "ok" ? "bg-ok-soft text-ok" : "bg-bad-soft text-bad"}`}>
          <VerdictIcon tone={notice.kind === "ok" ? "ok" : "bad"} size={22} className="mt-0.5" />
          <div className="min-w-0">
          <p className="font-medium break-words">{notice.text}</p>
          {notice.errors && notice.errors.length > 0 && (
            <ul className="mt-2 text-sm list-disc pl-5 space-y-0.5 max-h-48 overflow-auto">
              {notice.errors.map((f, i) => <li key={i}>{t("iss.row", { n: f.row ?? "", msg: f.message })}</li>)}
            </ul>
          )}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 items-start">
        <form onSubmit={submitOne} className="rounded-2xl bg-panel border border-line p-4 sm:p-6 space-y-4" noValidate>
          <h2 className="text-xl font-bold" style={{ fontStretch: "112%" }}>{t("iss.one")}</h2>
          {FORM_FIELDS.map((f) => (
            <div key={f.key}>
              <label htmlFor={f.key} className="block font-medium mb-1">{t(`iss.f.${f.key}` as Key)}</label>
              <input
                id={f.key}
                type={f.type ?? "text"}
                value={form[f.key]}
                max={f.type === "date" ? new Date().toISOString().slice(0, 10) : undefined}
                onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                aria-invalid={!!errFor(f.key)}
                aria-describedby={`${f.key}-hint`}
                className={`w-full rounded-lg border bg-sheet px-3 py-2 ${errFor(f.key) ? "border-bad" : "border-line"}`}
              />
              <p id={`${f.key}-hint`} className={`text-sm mt-1 ${errFor(f.key) ? "text-bad" : "text-ink-soft"}`}>
                {errFor(f.key) ?? (f.hint ? t(`iss.h.${f.key}` as Key) : "")}
              </p>
            </div>
          ))}
          <button type="submit" disabled={busy !== null}
                  className="rounded-lg bg-uv text-white font-semibold px-6 py-3 hover:bg-[#4a2fc4] disabled:opacity-40">
            {busy === "one" ? t("iss.issuing") : t("iss.issue")}
          </button>
        </form>

        <div className="rounded-2xl bg-panel border border-line p-4 sm:p-6 space-y-4">
          <h2 className="text-xl font-bold" style={{ fontStretch: "112%" }}>{t("iss.batch")}</h2>
          <p className="text-ink-soft break-words">
            {tn("iss.batchHelp", { cols: <code className="font-mono text-sm">student_name, reg_no, course, marks, issue_date</code> })}
          </p>
          <a href="/samples/batch-50.csv" download className="inline-block text-uv underline underline-offset-4">
            {t("iss.sample50")}
          </a>
          <div>
            <label htmlFor="csv" className="block font-medium mb-1">{t("iss.csvFile")}</label>
            <input id="csv" ref={csvRef} type="file" accept=".csv,text/csv"
                   onChange={(e) => setCsv(e.target.files?.[0] ?? null)}
                   className="block w-full text-sm file:mr-3 file:rounded-lg file:border file:border-line file:bg-sheet file:px-4 file:py-2 file:font-medium" />
          </div>
          <button type="button" onClick={submitBatch} disabled={!csv || busy !== null}
                  className="rounded-lg bg-uv text-white font-semibold px-6 py-3 hover:bg-[#4a2fc4] disabled:opacity-40">
            {busy === "batch" ? t("iss.issuingBatch") : t("iss.issueBatch")}
          </button>
        </div>
      </div>

      <div className="rounded-2xl bg-panel border border-line p-4 sm:p-6 grid grid-cols-1 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] gap-6 items-end">
        <div className="space-y-3 min-w-0">
          <h2 className="text-xl font-bold" style={{ fontStretch: "112%" }}>{t("iss.memos")}</h2>
          <p className="text-ink-soft break-words">
            {tn("iss.memosHelp", { cols: <code className="font-mono text-sm">student_name, reg_no, course, semester, issue_date, subject_code, subject_name, credits, marks, grade</code> })}
          </p>
          <a href="/samples/memos-10.csv" download className="inline-block text-uv underline underline-offset-4">
            {t("iss.sample10")}
          </a>
        </div>
        <div className="space-y-4">
          <div>
            <label htmlFor="memo-csv" className="block font-medium mb-1">{t("iss.memoCsv")}</label>
            <input id="memo-csv" ref={memoRef} type="file" accept=".csv,text/csv"
                   onChange={(e) => setMemoCsv(e.target.files?.[0] ?? null)}
                   className="block w-full text-sm file:mr-3 file:rounded-lg file:border file:border-line file:bg-sheet file:px-4 file:py-2 file:font-medium" />
          </div>
          <button type="button" onClick={submitMemos} disabled={!memoCsv || busy !== null}
                  className="rounded-lg bg-uv text-white font-semibold px-6 py-3 hover:bg-[#4a2fc4] disabled:opacity-40">
            {busy === "memo" ? t("iss.issuingMemos") : t("iss.issueMemos")}
          </button>
        </div>
      </div>

      <section aria-labelledby="issued-title" className="space-y-3">
        <h2 id="issued-title" className="text-2xl font-bold" style={{ fontStretch: "112%" }}>
          {t("iss.issuedTitle")}{certs ? ` (${certs.length})` : ""}
        </h2>
        {certs && certs.length === 0 && (
          <p className="rounded-2xl border border-dashed border-line p-8 text-center text-ink-soft">
            {t("iss.nothing")}
          </p>
        )}
        {certs && certs.length > 0 && (
          <div className="rounded-2xl border border-line bg-panel px-4 sm:px-0">
            <table className="w-full text-sm stack-sm">
              <thead className="text-left text-ink-soft border-b border-line">
                <tr>
                  <th className="font-medium px-4 py-3">{t("iss.th.id")}</th>
                  <th className="font-medium px-4 py-3">{t("iss.th.student")}</th>
                  <th className="font-medium px-4 py-3">{t("iss.th.course")}</th>
                  <th className="font-medium px-4 py-3">{t("iss.th.issued")}</th>
                  <th className="font-medium px-4 py-3">{t("iss.th.status")}</th>
                  <th className="font-medium px-4 py-3">{t("iss.th.block")}</th>
                  <th className="font-medium px-4 py-3"><span className="sr-only">{t("iss.th.actions")}</span></th>
                </tr>
              </thead>
              <tbody>
                {certs.map((c) => (
                  <tr key={c.cert_code} className="border-b border-line last:border-b-0">
                    <td data-label={t("iss.th.id")} className="px-4 py-2.5 font-mono text-[13px] whitespace-nowrap">
                      <a href={`/verify/${c.cert_code}`} className="text-uv hover:underline">{c.cert_code}</a>
                    </td>
                    <td data-label={t("iss.th.student")} className="px-4 py-2.5">
                      <span className="font-medium">{c.student_name}</span>
                      <span className="block text-ink-soft">{c.reg_no}</span>
                    </td>
                    <td data-label={t("iss.th.course")} className="px-4 py-2.5 sm:max-w-[16rem]">
                      {c.course}
                      {c.doc_type === "memo" && (
                        <span className="block text-ink-soft">
                          {t("iss.memoLine", { sem: c.semester ?? "", n: c.subjects?.length ?? 0, sgpa: c.marks })}
                        </span>
                      )}
                    </td>
                    <td data-label={t("iss.th.issued")} className="px-4 py-2.5 whitespace-nowrap">{c.issue_date}</td>
                    <td data-label={t("iss.th.status")} className="px-4 py-2.5">
                      <span className={`inline-flex items-center gap-1.5 rounded-full pl-1 pr-2.5 py-0.5 font-medium whitespace-nowrap ${
                        c.status === "active" ? "bg-ok-soft text-ok" : "bg-bad-soft text-bad"}`}>
                        <VerdictIcon tone={c.status === "active" ? "ok" : "bad"} size={16} label={false} />
                        {c.status === "active" ? t("iss.active") : t("iss.revoked")}
                      </span>
                    </td>
                    <td data-label={t("iss.th.block")} className="px-4 py-2.5 font-mono text-[13px]">{c.block_number}</td>
                    <td className="px-4 py-2.5 whitespace-nowrap sm:text-right space-x-1">
                      {(["pdf", "png"] as const).map((fmt) => (
                        <button key={fmt} type="button" className="text-uv hover:underline px-2 py-1.5"
                          onClick={() => downloadFile(certificateFileUrl(c.cert_code, fmt), `${c.cert_code}.${fmt}`)
                            .catch((e) => setNotice({ kind: "bad", text: err(e) }))}>
                          {fmt.toUpperCase()}
                        </button>
                      ))}
                      {c.status === "active" && (
                        <button type="button" onClick={() => revoke(c)} className="text-bad hover:underline px-2 py-1.5">
                          {t("iss.revoke")}<span className="sr-only"> {c.cert_code}</span>
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
