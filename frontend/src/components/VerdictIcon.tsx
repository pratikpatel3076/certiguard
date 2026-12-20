import type { Tone } from "../alerts";
import { useI18n } from "../i18n";

/* The shape tells the result even without colour: a tick in a circle (passed),
   a cross in an octagon (problem), a ! in a triangle (look again), an i (note). */
const COLOR: Record<Tone, string> = { ok: "text-ok", bad: "text-bad", warn: "text-warn", info: "text-uv" };

export default function VerdictIcon({ tone, size = 28, label = true, className = "" }:
  { tone: Tone; size?: number; label?: boolean; className?: string }) {
  const { t } = useI18n();
  const name = t(`tone.${tone}`);
  return (
    <span className={`inline-flex shrink-0 ${COLOR[tone]} ${className}`}>
      <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        {tone === "ok" && (
          <>
            <circle cx="12" cy="12" r="11" fill="currentColor" />
            <path d="M7 12.5l3.2 3.2L17.2 8.6" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
          </>
        )}
        {tone === "bad" && (
          <>
            <path d="M7.4 1h9.2L23 7.4v9.2L16.6 23H7.4L1 16.6V7.4z" fill="currentColor" />
            <path d="M8 8l8 8M16 8l-8 8" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" />
          </>
        )}
        {tone === "warn" && (
          <>
            <path d="M12 1.5L23 21.5H1z" fill="currentColor" strokeLinejoin="round" />
            <path d="M12 8.5v6" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" />
            <circle cx="12" cy="18" r="1.5" fill="#fff" />
          </>
        )}
        {tone === "info" && (
          <>
            <circle cx="12" cy="12" r="11" fill="currentColor" />
            <path d="M12 10.5v7" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" />
            <circle cx="12" cy="6.8" r="1.6" fill="#fff" />
          </>
        )}
      </svg>
      {label && <span className="sr-only">{name}</span>}
    </span>
  );
}
