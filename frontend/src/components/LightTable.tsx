import type { Verdict } from "../api";
import { useI18n } from "../i18n";
import { toneOf } from "../verdict";
import VerdictIcon from "./VerdictIcon";

interface Props {
  previewUrl: string | null;
  isPdf: boolean;
  filename?: string;
  checking: boolean;
  verdict: Verdict | null;
  stampText: string;
  onBrowse: () => void;
  onDropFile: (f: File) => void;
}

/** The document under the examination lamp: preview, UV sweep, verdict stamp. */
export default function LightTable({
  previewUrl, isPdf, filename, checking, verdict, stampText, onBrowse, onDropFile,
}: Props) {
  const { t } = useI18n();
  return (
    <div
      className="light-table relative rounded-2xl aspect-[4/3] grid place-items-center overflow-hidden p-6 sm:p-10"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        const f = e.dataTransfer.files?.[0];
        if (f) onDropFile(f);
      }}
    >
      {previewUrl ? (
        <figure className="relative h-full w-full grid place-items-center">
          <div className="relative max-h-full max-w-full shadow-[0_18px_40px_-18px_rgba(20,33,61,0.45)] bg-sheet">
            {isPdf ? (
              <iframe
                title={t("light.preview", { name: filename ?? "" })}
                src={`${previewUrl}#toolbar=0&navpanes=0`}
                className="block w-[min(68vw,520px)] aspect-[1.4/1] pointer-events-none"
              />
            ) : (
              <img src={previewUrl} alt={t("light.alt", { name: filename ?? "" })} className="block max-h-[min(52vh,440px)] max-w-full object-contain" />
            )}
            {checking && (
              <div className="absolute inset-0 overflow-hidden" aria-hidden="true">
                <div className="absolute inset-0 uv-wash" />
                <div className="uv-scan" />
              </div>
            )}
          </div>
          {verdict && !checking && (
            <div className="absolute inset-0 grid place-items-center pointer-events-none">
              <span className="stamp text-3xl sm:text-5xl inline-flex items-center gap-[0.3em]" data-verdict={verdict}>
                <VerdictIcon tone={toneOf(verdict)} size={40} className="stamp-icon" />{stampText}
              </span>
            </div>
          )}
          <figcaption className="sr-only">{filename}</figcaption>
        </figure>
      ) : (
        <button
          type="button"
          onClick={onBrowse}
          className="group flex flex-col items-center gap-4 text-center rounded-xl px-6 sm:px-10 py-8 sm:py-12 border-2 border-dashed border-line hover:border-uv transition-colors"
        >
          <svg width="56" height="56" viewBox="0 0 56 56" aria-hidden="true" className="text-ink-soft group-hover:text-uv transition-colors">
            <rect x="12" y="6" width="32" height="42" rx="3" fill="none" stroke="currentColor" strokeWidth="2.5" />
            <path d="M19 18h18M19 25h18M19 32h11" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
            <circle cx="38" cy="40" r="9" fill="var(--color-bench)" stroke="currentColor" strokeWidth="2.5" />
            <path d="M38 36v8M34 40h8" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
          </svg>
          <span className="text-lg font-semibold">{t("verify.drop")}</span>
          <span className="text-ink-soft">{t("verify.dropHint")}</span>
        </button>
      )}
    </div>
  );
}
