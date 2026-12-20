import { useEffect, useState } from "react";
import { getAuditLog, type AuditRow } from "../api";
import { useI18n, type Key } from "../i18n";
import VerdictIcon from "../components/VerdictIcon";

const ACTIONS = ["login", "login_failed", "access_denied", "rate_limited", "issue", "batch_issue", "memo_issue", "revoke",
  "consent_given", "consent_withdrawn", "bulk_verify", "report_exported"];
const ALERT = new Set(["login_failed", "access_denied", "rate_limited", "revoke"]);

export default function AuditLogPage() {
  const { t, err, date } = useI18n();
  const label = (a: string) => (ACTIONS.includes(a) ? t(`act.${a}` as Key) : a);
  const role = (r: string) => (["institution", "student", "employer", "admin"].includes(r) ? t(`role.${r}` as Key) : r);
  const [rows, setRows] = useState<AuditRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("all");

  const load = () => getAuditLog(300).then(setRows).catch((e) => setError(err(e)));
  useEffect(() => { load(); }, []);

  const actions = rows ? Array.from(new Set(rows.map((r) => r.action))) : [];
  const shown = (rows ?? []).filter((r) => filter === "all" || r.action === filter);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-4">
        <div>
          <h1 className="type-display text-[2rem] sm:text-4xl">{t("al.title")}</h1>
          <p className="mt-2 text-ink-soft max-w-2xl">{t("al.intro")}</p>
        </div>
        <div className="sm:ml-auto flex flex-wrap gap-2">
          <label className="sr-only" htmlFor="audit-filter">{t("al.show")}</label>
          <select id="audit-filter" value={filter} onChange={(e) => setFilter(e.target.value)}
            className="min-w-0 rounded-lg border border-line bg-sheet px-3 py-2">
            <option value="all">{t("al.all")}</option>
            {actions.map((a) => <option key={a} value={a}>{label(a)}</option>)}
          </select>
          <button type="button" onClick={load} className="rounded-lg border border-line bg-sheet px-4 py-2 hover:bg-bench">{t("al.refresh")}</button>
        </div>
      </div>
      {error && <p role="alert" className="rounded-lg bg-bad-soft text-bad px-3 py-2 text-sm">{error}</p>}
      {!rows ? <p className="text-ink-soft">{t("common.loading")}</p> : (
        <div className="rounded-xl border border-line bg-sheet px-4 sm:px-0 overflow-hidden">
          <table className="w-full text-sm stack-sm">
            <thead>
              <tr className="text-left text-ink-faint border-b border-line">
                <th className="font-medium px-4 py-3">{t("al.th.when")}</th>
                <th className="font-medium px-4 py-3">{t("al.th.who")}</th>
                <th className="font-medium px-4 py-3">{t("al.th.action")}</th>
                <th className="font-medium px-4 py-3">{t("al.th.on")}</th>
                <th className="font-medium px-4 py-3">{t("al.th.details")}</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id} className="border-b border-line last:border-0 align-top">
                  <td data-label={t("al.th.when")} className="px-4 py-2.5 whitespace-nowrap text-ink-soft">{date(r.created_at)}</td>
                  <td data-label={t("al.th.who")} className="px-4 py-2.5 break-all">
                    <span className="block">{r.actor}</span>
                    {r.role && <span className="block text-ink-soft">{role(r.role)}</span>}
                  </td>
                  <td data-label={t("al.th.action")} className="px-4 py-2.5">
                    <span className={`inline-flex items-center gap-1.5 rounded-full pl-1 pr-2.5 py-0.5 font-medium whitespace-nowrap ${ALERT.has(r.action) ? "bg-bad-soft text-bad" : "bg-uv-soft text-uv"}`}>
                      <VerdictIcon tone={ALERT.has(r.action) ? "bad" : "info"} size={16} label={false} />
                      {label(r.action)}
                    </span>
                  </td>
                  <td data-label={t("al.th.on")} className="px-4 py-2.5 font-mono text-[13px] whitespace-nowrap">{r.target ?? "—"}</td>
                  <td data-label={t("al.th.details")} className="px-4 py-2.5 text-ink-soft sm:min-w-[18rem] break-words">{r.detail ?? ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
