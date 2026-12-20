import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getHistory, getStats, type Stats, type Verdict, type VerificationRow } from "../api";
import { useI18n, type I18n, type Key } from "../i18n";
import type { Tone } from "../alerts";
import VerdictIcon from "../components/VerdictIcon";

const badge: Record<Verdict, string> = {
  genuine: "bg-ok-soft text-ok",
  tampered: "bg-bad-soft text-bad",
  revoked: "bg-bad-soft text-bad",
  not_found: "bg-bad-soft text-bad",
  unreadable: "bg-warn-soft text-warn",
  consistent: "bg-uv-soft text-uv",
  inconsistent: "bg-bad-soft text-bad",
  error: "bg-warn-soft text-warn",
};
const FIELD_KEYS = ["student_name", "reg_no", "course", "marks", "issue_date", "semester", "sgpa", "grand_total"];
const AUDIT_KEYS = ["mill", "template", "wording", "blank", "period", "issued_early", "dob", "qr", "file"];

/** Older checks stored "not_found" for any document without a CertiGuard ID. */
function rowLabel(r: VerificationRow, t: I18n["t"]) {
  if (r.verdict === "not_found") return r.cert_code ? t("vl.not_found") : t("his.oldNoId");
  return t(`vl.${r.verdict}` as Key);
}

function changedLabel(key: string, t: I18n["t"]) {
  if (key.startsWith("subject:")) return key.slice("subject:".length);   // memo row: subject code
  if (key.startsWith("row:")) return key.slice("row:".length);           // board memo row: subject name
  if (FIELD_KEYS.includes(key)) return t(`field.${key}` as Key);
  if (AUDIT_KEYS.includes(key)) return t(`ac.${key}` as Key);
  return key;
}

const TONE: Record<Verdict, Tone> = {
  genuine: "ok", consistent: "info", tampered: "bad", revoked: "bad", not_found: "bad", inconsistent: "bad",
  unreadable: "warn", error: "warn",
};

export default function HistoryPage() {
  const { t, tn, err, date } = useI18n();
  const [rows, setRows] = useState<VerificationRow[] | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([getHistory(100), getStats()])
      .then(([r, s]) => { setRows(r); setStats(s); })
      .catch((e) => setError(err(e)));
  }, []);

  return (
    <div className="space-y-8">
      <div className="max-w-[40rem] space-y-2">
        <h1 className="type-display text-[2rem] sm:text-4xl">{t("his.title")}</h1>
        <p className="text-ink-soft text-lg">{t("his.intro")}</p>
      </div>

      {error && <p role="alert" className="rounded-lg bg-bad-soft text-bad p-4">{error}</p>}

      {stats && (
        <dl className="flex flex-wrap gap-x-10 gap-y-3 text-ink-soft">
          <Stat label={t("his.issued")} value={stats.issued} />
          <Stat label={t("his.revoked")} value={stats.revoked} />
          <Stat label={t("his.checks")} value={stats.total} />
          <Stat label={t("his.caught")} value={stats.by_verdict.tampered} />
        </dl>
      )}

      {rows && rows.length === 0 && (
        <div className="rounded-2xl border border-dashed border-line p-10 text-center">
          <p className="text-lg font-medium">{t("his.empty")}</p>
          <p className="text-ink-soft mt-1">
            {tn("his.emptyHint", { link: <Link to="/" className="text-uv underline underline-offset-4">{t("his.emptyLink")}</Link> })}
          </p>
        </div>
      )}

      {rows && rows.length > 0 && (
        <div className="rounded-2xl border border-line bg-panel px-4 sm:px-0 overflow-hidden">
          <table className="w-full text-sm stack-sm">
            <thead className="text-left text-ink-soft border-b border-line">
              <tr>
                <th className="font-medium px-5 py-3">{t("his.th.file")}</th>
                <th className="font-medium px-5 py-3">{t("his.th.certId")}</th>
                <th className="font-medium px-5 py-3">{t("his.th.result")}</th>
                <th className="font-medium px-5 py-3">{t("his.th.foundBy")}</th>
                <th className="font-medium px-5 py-3">{t("his.th.checkedBy")}</th>
                <th className="font-medium px-5 py-3">{t("his.th.time")}</th>
                <th className="font-medium px-5 py-3">{t("his.th.checked")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-b border-line last:border-b-0 align-top">
                  <td data-label={t("his.th.file")} className="px-5 py-3 font-medium sm:max-w-[14rem] truncate" title={r.filename}>{r.filename}</td>
                  <td data-label={t("his.th.certId")} className="px-5 py-3 font-mono text-[13px]">{r.cert_code ?? "—"}</td>
                  <td data-label={t("his.th.result")} className="px-5 py-3">
                    <span className={`inline-flex items-center gap-1.5 rounded-full pl-1 pr-2.5 py-0.5 font-medium whitespace-nowrap ${
                      r.verdict === "not_found" && !r.cert_code ? "bg-panel text-ink-soft border border-line" : badge[r.verdict]}`}>
                      <VerdictIcon tone={r.verdict === "not_found" && !r.cert_code ? "info" : TONE[r.verdict]} size={16} label={false} />
                      {rowLabel(r, t)}
                    </span>
                    {r.mismatched_fields && (
                      <p className="text-bad mt-1">
                        {r.verdict === "inconsistent" ? t("his.flags") : t("his.changed")}: {r.mismatched_fields.split(",").map((k) => changedLabel(k, t)).join(", ")}
                      </p>
                    )}
                  </td>
                  <td data-label={t("his.th.foundBy")} className="px-5 py-3 text-ink-soft">{r.method ? t(`method.${r.method}`) : "—"}</td>
                  <td data-label={t("his.th.checkedBy")} className="px-5 py-3 text-ink-soft sm:max-w-[13rem] truncate" title={r.actor ?? ""}>{r.actor ?? "—"}</td>
                  <td data-label={t("his.th.time")} className="px-5 py-3 text-ink-soft tabular-nums">{r.elapsed_ms !== null ? t("res.seconds", { n: (r.elapsed_ms / 1000).toFixed(2) }) : "—"}</td>
                  <td data-label={t("his.th.checked")} className="px-5 py-3 text-ink-soft whitespace-nowrap">{date(r.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="flex items-baseline gap-2">
      <dd className="text-3xl font-bold text-ink tabular-nums" style={{ fontStretch: "115%" }}>{value}</dd>
      <dt>{label}</dt>
    </div>
  );
}
