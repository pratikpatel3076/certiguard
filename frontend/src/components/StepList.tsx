import type { Step, StepState } from "../api";
import { useI18n } from "../i18n";
import { stepDetail, stepLabel } from "../verdict";

export const PENDING_STEPS: Step[] = [
  { key: "ocr", label: "Read the document", state: "skipped", detail: "" },
  { key: "id", label: "Find the CertiGuard ID", state: "skipped", detail: "" },
  { key: "record", label: "Look up the issued record", state: "skipped", detail: "" },
  { key: "chain", label: "Check the blockchain", state: "skipped", detail: "" },
  { key: "fields", label: "Compare every field", state: "skipped", detail: "" },
];

const look: Record<StepState, { mark: string; cls: string }> = {
  done: { mark: "✓", cls: "bg-ok text-white" },
  found: { mark: "✓", cls: "bg-ok text-white" },
  not_found: { mark: "–", cls: "bg-ink-soft text-white" },
  warning: { mark: "!", cls: "bg-warn text-white" },
  failed: { mark: "✕", cls: "bg-bad text-white" },
  skipped: { mark: "", cls: "bg-transparent border border-line text-ink-soft" },
};

/** The pipeline is a real sequence, so the steps are numbered. */
export default function StepList({ steps, checking, idle = false, audited = false }:
  { steps: Step[]; checking: boolean; idle?: boolean; audited?: boolean }) {
  const { t } = useI18n();
  return (
    <ol className="space-y-0" aria-label={t("step.listLabel")}>
      {steps.map((s, i) => {
        const l = look[s.state];
        const ran = !checking && s.state !== "skipped";
        return (
          <li key={s.key} className="flex gap-4 py-3 border-b border-line last:border-b-0">
            <span
              className={`mt-0.5 size-7 shrink-0 rounded-full grid place-items-center text-sm font-semibold ${
                checking ? "border border-uv text-uv animate-pulse" : l.cls
              }`}
              aria-hidden="true"
            >
              {checking || !l.mark ? i + 1 : l.mark}
            </span>
            <div className="min-w-0">
              <p className={`font-medium ${ran || checking ? "text-ink" : "text-ink-soft"}`}>
                {stepLabel(s, audited, t)}
                {!idle && <span className="sr-only"> — {checking ? t("step.inProgress") : t(`stepstate.${s.state}`)}</span>}
              </p>
              {!checking && s.detail && (
                <p className={`text-sm break-words ${s.state === "failed" ? "text-bad" : "text-ink-soft"}`}>{stepDetail(s.detail, t)}</p>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
