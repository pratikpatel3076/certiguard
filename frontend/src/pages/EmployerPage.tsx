import { useEffect, useRef, useState } from "react";
import {
  bulkReportPath, bulkVerify, downloadFile, getBulkJob, getShared, listBulkJobs, verifyShared,
  type BulkJob, type BulkResult, type SharedCertificate, type VerifyResponse,
} from "../api";
import { useI18n } from "../i18n";
import { useAlerts, type Tone } from "../alerts";
import VerdictIcon from "../components/VerdictIcon";
import { headline, stampText, toneOf } from "../verdict";

const RESULT_STYLE: Record<BulkResult, string> = {
  valid: "bg-ok-soft text-ok",
  details_differ: "bg-warn-soft text-warn",
  revoked: "bg-bad-soft text-bad",
  unknown: "bg-bad-soft text-bad",
  tampered: "bg-bad-soft text-bad",
  invalid: "bg-panel text-ink-soft border border-line",
  error: "bg-panel text-ink-soft border border-line",
};
const RESULT_TONE: Record<BulkResult, Tone> = {
  valid: "ok", details_differ: "warn", revoked: "bad", unknown: "bad", tampered: "bad", invalid: "warn", error: "warn",
};
const ORDER: BulkResult[] = ["valid", "details_differ", "revoked", "unknown", "tampered", "invalid", "error"];

export default function EmployerPage() {
  const { t } = useI18n();
  const [tab, setTab] = useState<"bulk" | "shared">("bulk");
  return (
    <div className="space-y-8">
      <div>
        <h1 className="type-display text-[2rem] sm:text-4xl">{t("emp.title")}</h1>
        <p className="mt-2 text-ink-soft max-w-2xl">{t("emp.intro")}</p>
      </div>
      <div role="tablist" aria-label={t("emp.tools")} className="flex flex-wrap gap-2">
        {([["bulk", "emp.tabBulk"], ["shared", "emp.tabShared"]] as const).map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} type="button" onClick={() => setTab(k)}
            className={`rounded-lg px-4 py-2 font-medium ${tab === k ? "bg-ink text-white" : "bg-sheet border border-line text-ink-soft hover:text-ink"}`}>
            {t(label)}
          </button>
        ))}
      </div>
      {tab === "bulk" ? <BulkPanel /> : <SharedPanel />}
    </div>
  );
}

function BulkPanel() {
  const { t, tn, err, date } = useI18n();
  const { announce } = useAlerts();
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [job, setJob] = useState<BulkJob | null>(null);
  const [past, setPast] = useState<BulkJob[]>([]);
  const ref = useRef<HTMLInputElement>(null);

  const refresh = () => listBulkJobs().then(setPast).catch(() => {});
  useEffect(() => { refresh(); }, []);

  async function run(f: File) {
    setBusy(true); setError(null); setJob(null);
    try {
      const j = await bulkVerify(f);
      setJob(j);
      const bad = j.total - (j.summary.valid ?? 0);
      announce(bad ? "bad" : "ok", bad ? t("speak.bulkBad", { n: j.total, bad }) : t("speak.bulkOk", { n: j.total }));
      refresh();
    } catch (e) {
      const msg = err(e);
      setError(msg);
      announce("warn", msg);
    } finally { setBusy(false); }
  }

  async function useSample() {
    const res = await fetch("/samples/employer-bulk-50.csv");
    if (!res.ok) { setError(t("emp.sampleMissing")); return; }
    const f = new File([await res.blob()], "employer-bulk-50.csv", { type: "text/csv" });
    setFile(f);
    run(f);
  }

  async function pdf(id: number) {
    try { await downloadFile(bulkReportPath(id), `certiguard-report-${id}.pdf`); }
    catch { setError(t("emp.pdfFailed")); }
  }

  const code = (c: string) => <code className="font-mono">{c}</code>;

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-line bg-sheet p-4 sm:p-6 space-y-4">
        <div>
          <h2 className="text-xl font-bold" style={{ fontStretch: "112%" }}>{t("emp.listTitle")}</h2>
          <p className="text-ink-soft text-sm mt-1">
            {tn("emp.listHelp", { col: code("cert_code"), name: code("student_name"), reg: code("reg_no") })}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <input ref={ref} type="file" accept=".csv,text/csv" className="sr-only" id="bulk-csv"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <label htmlFor="bulk-csv" className="cursor-pointer rounded-lg border border-line bg-panel px-5 py-3 font-medium hover:border-uv">
            {file ? t("emp.chooseAnother") : t("emp.chooseCsv")}
          </label>
          <button type="button" disabled={!file || busy} onClick={() => file && run(file)}
            className="rounded-lg bg-uv text-white font-semibold px-6 py-3 hover:bg-[#4a2fc4] disabled:opacity-40">
            {busy ? t("emp.checking") : t("emp.verifyAll")}
          </button>
          <button type="button" disabled={busy} onClick={useSample}
            className="rounded-lg border border-line px-4 py-3 text-ink-soft hover:text-ink hover:bg-bench disabled:opacity-40">
            {t("emp.trySample")}
          </button>
          {file && <span className="text-sm text-ink-soft break-all">{file.name}</span>}
        </div>
        {error && (
          <p role="alert" className="rounded-lg bg-bad-soft text-bad px-3 py-2 text-sm flex gap-2">
            <VerdictIcon tone="bad" size={18} className="mt-0.5" /><span className="break-words min-w-0">{error}</span>
          </p>
        )}
      </section>

      {job && <JobResult job={job} onPdf={() => pdf(job.id)} />}

      {past.length > 0 && (
        <section>
          <h2 className="font-semibold mb-2">{t("emp.earlier")}</h2>
          <ul className="rounded-xl border border-line bg-sheet divide-y divide-line">
            {past.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 text-sm">
                <span className="font-medium">{t("emp.report", { id: p.id })}</span>
                <span className="text-ink-soft break-all">{p.filename}</span>
                <span className="text-ink-soft">{t("emp.nCerts", { n: p.total })}</span>
                <span className="text-ink-soft">{date(p.created_at)}</span>
                <span className="ml-auto flex gap-1">
                  <button type="button" className="text-uv hover:underline px-2 py-1.5"
                    onClick={() => getBulkJob(p.id).then(setJob).catch((e) => setError(err(e)))}>{t("emp.view")}</button>
                  <button type="button" className="text-uv hover:underline px-2 py-1.5" onClick={() => pdf(p.id)}>{t("emp.pdf")}</button>
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function JobResult({ job, onPdf }: { job: BulkJob; onPdf: () => void }) {
  const { t, lang } = useI18n();
  const [filter, setFilter] = useState<BulkResult | "all">("all");
  const rows = (job.rows ?? []).filter((r) => filter === "all" || r.result === filter);
  return (
    <section aria-labelledby="job-title" className="rounded-2xl border border-line bg-sheet">
      <div className="flex flex-wrap items-end gap-4 p-4 sm:p-6 border-b border-line">
        <div className="min-w-0">
          <h2 id="job-title" className="text-xl font-bold" style={{ fontStretch: "112%" }}>
            {t("emp.checkedIn", { n: job.total, s: (job.elapsed_ms / 1000).toFixed(1) })}
          </h2>
          <p className="text-sm text-ink-soft break-all">{t("emp.report", { id: job.id })} · {job.filename}</p>
        </div>
        <button type="button" onClick={onPdf}
          className="sm:ml-auto rounded-lg bg-ink text-white font-semibold px-5 py-2.5 hover:bg-ink/90">
          {t("emp.downloadPdf")}
        </button>
      </div>
      <div className="flex flex-wrap gap-2 px-4 sm:px-6 pt-4" role="group" aria-label={t("emp.filter")}>
        <FilterChip active={filter === "all"} onClick={() => setFilter("all")} label={t("emp.all", { n: job.total })} />
        {ORDER.filter((k) => job.summary[k]).map((k) => (
          <FilterChip key={k} active={filter === k} onClick={() => setFilter(k)} tone={RESULT_TONE[k]}
            label={`${t(`bulk.${k}`)} ${job.summary[k]}`} cls={RESULT_STYLE[k]} />
        ))}
      </div>
      <div className="p-4 sm:p-6 pt-4">
        <table className="w-full text-sm stack-sm">
          <thead>
            <tr className="text-left text-ink-soft border-b border-line">
              <th className="font-medium py-2 pr-4">{t("emp.row")}</th>
              <th className="font-medium py-2 pr-4">{t("emp.cert")}</th>
              <th className="font-medium py-2 pr-4">{t("emp.result")}</th>
              <th className="font-medium py-2">{t("emp.details")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.row} className="border-b border-line last:border-0 align-top">
                <td data-label={t("emp.row")} className="py-2 pr-4 tabular-nums text-ink-soft">{r.row}</td>
                <td data-label={t("emp.cert")} className="py-2 pr-4 font-mono text-[13px] break-all">{r.cert_code}</td>
                <td data-label={t("emp.result")} className="py-2 pr-4">
                  <span className={`inline-flex items-center gap-1.5 rounded-full pl-1 pr-2.5 py-0.5 font-medium whitespace-nowrap ${RESULT_STYLE[r.result]}`}>
                    <VerdictIcon tone={RESULT_TONE[r.result]} size={16} label={false} />{t(`bulk.${r.result}`)}
                  </span>
                </td>
                <td data-label={t("emp.details")} className="py-2 text-ink-soft">{lang === "en" ? r.detail : t(`bulkd.${r.result}`)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function FilterChip({ active, onClick, label, cls = "", tone }:
  { active: boolean; onClick: () => void; label: string; cls?: string; tone?: Tone }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={active}
      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-medium ${active ? "ring-2 ring-ink" : ""} ${cls || "bg-panel border border-line"}`}>
      {tone && <VerdictIcon tone={tone} size={16} label={false} />}
      {label}
    </button>
  );
}

function SharedPanel() {
  const { t, err, date } = useI18n();
  const { announce } = useAlerts();
  const [items, setItems] = useState<SharedCertificate[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checks, setChecks] = useState<Record<string, VerifyResponse>>({});

  useEffect(() => { getShared().then(setItems).catch((e) => setError(err(e))); }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  async function check(code: string) {
    try {
      const r = await verifyShared(code);
      setChecks((c) => ({ ...c, [code]: r }));
      const hl = headline(r, t);
      announce(toneOf(r.verdict), `${hl.title}. ${hl.body}`);
    } catch (e) { setError(err(e)); }
  }

  if (error) return <p role="alert" className="rounded-lg bg-bad-soft text-bad px-3 py-2 text-sm">{error}</p>;
  if (!items) return <p className="text-ink-soft">{t("common.loading")}</p>;
  if (!items.length)
    return <div className="rounded-2xl border border-dashed border-line p-8 text-ink-soft max-w-xl">{t("emp.noShared")}</div>;
  return (
    <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {items.map(({ certificate: c, shared_at, consent_id }) => {
        const v = checks[c.cert_code];
        return (
          <li key={consent_id} className="rounded-2xl border border-line bg-sheet p-5 space-y-3">
            <div className="flex flex-wrap items-start gap-3">
              <div className="min-w-0">
                <p className="font-semibold text-lg">{c.student_name}</p>
                <p className="text-sm text-ink-soft">{c.course}</p>
              </div>
              <span className="ml-auto font-mono text-[13px] text-ink-soft">{c.cert_code}</span>
            </div>
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
              <dt className="text-ink-soft">{t("emp.regNo")}</dt><dd>{c.reg_no}</dd>
              <dt className="text-ink-soft">{t(c.doc_type === "memo" ? "field.sgpa" : "field.marks")}</dt><dd>{c.marks}</dd>
              <dt className="text-ink-soft">{t("emp.issued")}</dt><dd>{c.issue_date}</dd>
              <dt className="text-ink-soft">{t("emp.shared")}</dt><dd>{date(shared_at)}</dd>
            </dl>
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" onClick={() => check(c.cert_code)}
                className="rounded-lg bg-uv text-white font-semibold px-4 py-2 hover:bg-[#4a2fc4]">{t("emp.verifyChain")}</button>
              {v && (
                <span role="status" className={`inline-flex items-center gap-1.5 rounded-full pl-1 pr-3 py-1 text-sm font-medium ${v.verdict === "genuine" ? "bg-ok-soft text-ok" : "bg-bad-soft text-bad"}`}>
                  <VerdictIcon tone={toneOf(v.verdict)} size={18} label={false} />{stampText(v, t)}
                </span>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
