import { useState } from "react";
import type { Audit, AuditState, FieldCheck, VerifyResponse } from "../api";
import { useI18n } from "../i18n";
import { auditLabel, fieldName, noteText, readText } from "../verdict";
import VerdictIcon from "./VerdictIcon";
import type { Tone } from "../alerts";

/** Printed fields vs the issued record; any field that differs is highlighted. */
export function FieldTable({ fields, memo, selfCheck }: { fields: FieldCheck[]; memo: boolean; selfCheck?: boolean }) {
  const { t } = useI18n();
  return (
    <div className="rounded-lg border border-line bg-sheet overflow-hidden">
      <table className="w-full text-sm ft-stack">
        <caption className="text-left px-4 pt-3 pb-2 text-ink-soft">
          {selfCheck ? t("ft.captionSelf") : t("ft.caption", { doc: t(memo ? "doc.memo" : "doc.certificate") })}
        </caption>
        <thead className="sr-only">
          <tr><th>{t("ft.field")}</th><th>{t("ft.printed")}</th><th>{t("ft.result")}</th></tr>
        </thead>
        <tbody>
          {fields.map((f) => {
            const changed = f.readable && !f.match;
            const unread = !f.readable;
            return (
              <tr
                key={f.key}
                className={`border-t border-line ${changed ? "bg-bad-soft" : unread ? "bg-warn-soft" : ""}`}
                data-mismatch={changed ? "true" : undefined}
              >
                <th scope="row" className={`text-left font-medium px-3 sm:px-4 py-2.5 align-top ${memo ? "w-28 sm:w-56" : "w-24 sm:w-36"} ${
                  changed ? "text-bad border-l-4 border-bad" : unread ? "border-l-4 border-warn" : ""}`}>
                  {fieldName(f.key, f.label, t)}
                </th>
                <td className={`px-2 py-2.5 align-top break-words ${changed ? "text-bad font-semibold" : ""}`}>
                  {f.read ? readText(f.read, t) : <span className="italic text-ink-soft">{t("ft.couldntRead")}</span>}
                </td>
                <td className="px-3 sm:px-4 py-2.5 text-right align-top">
                  {f.match ? (
                    <span className="text-ok font-medium inline-flex items-center gap-1"><VerdictIcon tone="ok" size={16} label={false} />{t(selfCheck ? "ft.addsUp" : "ft.matches")}</span>
                  ) : changed ? (
                    <span className="text-bad font-semibold inline-flex items-start gap-1 text-left"><VerdictIcon tone="bad" size={16} label={false} className="mt-0.5" />{noteText(f, t)}</span>
                  ) : (
                    <span className="text-warn font-medium inline-flex items-start gap-1 text-left"><VerdictIcon tone="warn" size={16} label={false} className="mt-0.5" />{noteText(f, t)}</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

const auditTone: Record<AuditState, Tone> = { fail: "bad", warn: "warn", pass: "ok", info: "info" };

const safeLink = (u: string | null) => (u && /^https?:\/\//i.test(u) ? u : null);

/** Audit of a document CertiGuard didn't issue: checks first, then what it says. */
export function AuditPanel({ audit }: { audit: Audit }) {
  const { t } = useI18n();
  const link = safeLink(audit.verify_url);
  return (
    <div className="space-y-5">
      <section aria-labelledby="audit-title" className="rounded-lg border border-line bg-sheet">
        <h3 id="audit-title" className="px-4 pt-3 pb-2 text-ink-soft text-sm">{t("audit.title")}</h3>
        <ul>
          {audit.checks.map((c) => (
            <li key={c.key} className={`flex gap-3 px-4 py-3 border-t border-line text-sm ${
              c.state === "fail" ? "bg-bad-soft" : c.state === "warn" ? "bg-warn-soft" : ""}`}>
              <VerdictIcon tone={auditTone[c.state]} size={20} className="mt-0.5" />
              <div className="min-w-0">
                <p className={`font-medium ${c.state === "fail" ? "text-bad" : "text-ink"}`}>{auditLabel(c, t)}</p>
                <p className="text-ink-soft mt-0.5 break-words">{c.detail}</p>
                {c.key === "qr" && link && (
                  <a href={link} target="_blank" rel="noopener noreferrer"
                    className="inline-block mt-1.5 text-uv font-medium hover:underline break-all">
                    {t("audit.openIssuer")}
                  </a>
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>
      {audit.facts.length > 0 && (
        <section aria-labelledby="facts-title">
          <h3 id="facts-title" className="text-sm text-ink-soft mb-2">{t("audit.facts")}</h3>
          <dl className="grid grid-cols-[auto_1fr] gap-x-5 gap-y-2 text-sm rounded-lg bg-sheet border border-line p-4">
            {audit.facts.map((f, i) => (
              <Row key={i} label={f.label} value={f.value} href={safeLink(f.link)} />
            ))}
          </dl>
        </section>
      )}
    </div>
  );
}

export default function ResultDetails({ result }: { result: VerifyResponse }) {
  const { t, date } = useI18n();
  const h = result.holder;
  const showHolder = h && (result.verdict === "genuine" || result.verdict === "revoked");

  return (
    <div className="space-y-5">
      {result.audit && <AuditPanel audit={result.audit} />}

      {result.fields && (
        <FieldTable fields={result.fields} memo={result.doc_type === "memo"} selfCheck={!!result.audit} />
      )}

      {showHolder && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-5 gap-y-2 text-sm rounded-lg bg-sheet border border-line p-4">
          <Row label={t("res.awardedTo")} value={h.student_name} />
          <Row label={t("field.course")} value={h.course} />
          <Row label={t("res.issuedOn")} value={h.issue_date} />
          {h.institution && <Row label={t("res.issuedBy")} value={h.institution} />}
        </dl>
      )}

      <dl className="grid grid-cols-[auto_1fr] gap-x-5 gap-y-2.5 text-sm">
        {result.cert_code && <Row label={t(result.doc_type === "memo" ? "res.memoId" : "res.certId")} value={result.cert_code} mono />}
        {result.block_number !== null && <Row label={t("res.block")} value={String(result.block_number)} mono />}
        {result.tx_hash && <Row label={t("res.tx")} value={result.tx_hash} mono copy />}
        {result.cert_hash && <Row label={t("res.fingerprint")} value={result.cert_hash} mono copy />}
        {result.registered_at && <Row label={t("res.anchoredOn")} value={date(result.registered_at)} />}
        {result.revoked_at && <Row label={t("res.revokedOn")} value={date(result.revoked_at)} />}
        <Row label={t("res.checkedIn")} value={t("res.seconds", { n: (result.elapsed_ms / 1000).toFixed(2) })} />
      </dl>

      {result.ocr_text.trim() && (
        <details className="rounded-lg border border-line bg-sheet">
          <summary className="cursor-pointer select-none px-4 py-2.5 text-sm font-medium text-ink-soft hover:text-ink">
            {t("res.allText")}
          </summary>
          <pre className="px-4 pb-4 text-[13px] leading-relaxed whitespace-pre-wrap break-words font-mono text-ink-soft max-h-64 overflow-auto">
            {result.ocr_text.trim()}
          </pre>
        </details>
      )}
    </div>
  );
}

function Row({ label, value, mono, copy, href }: { label: string; value: string; mono?: boolean; copy?: boolean; href?: string | null }) {
  const { t } = useI18n();
  const [copied, setCopied] = useState(false);
  return (
    <>
      <dt className="text-ink-soft">{label}</dt>
      <dd className="min-w-0 flex items-start gap-2">
        {href ? (
          <a href={href} target="_blank" rel="noopener noreferrer" className="break-all text-uv hover:underline">{value}</a>
        ) : (
          <span className={`break-all ${mono ? "font-mono text-[13px]" : ""}`}>{value}</span>
        )}
        {copy && (
          <button
            type="button"
            onClick={() => navigator.clipboard?.writeText(value).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1200); })}
            className="shrink-0 text-xs text-uv hover:underline py-1"
            aria-label={t("res.copyLabel", { label })}
          >
            {copied ? t("res.copied") : t("res.copy")}
          </button>
        )}
      </dd>
    </>
  );
}
