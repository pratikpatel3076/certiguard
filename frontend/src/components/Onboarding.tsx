import { useEffect, useRef, useState } from "react";
import { LANGS, useI18n, type Key } from "../i18n";
import VerdictIcon from "./VerdictIcon";

const SEEN = "certiguard.tour";
const STEPS = 5;

export const tourSeen = () => localStorage.getItem(SEEN) === "done";

/** The first-run introduction: five short steps, replayable from the header's Tour button. */
export default function Onboarding({ onClose }: { onClose: () => void }) {
  const { t, lang, setLang } = useI18n();
  const [step, setStep] = useState(1);
  const box = useRef<HTMLDivElement>(null);
  const primary = useRef<HTMLButtonElement>(null);
  const opener = useRef<Element | null>(document.activeElement);

  const close = () => {
    localStorage.setItem(SEEN, "done");
    onClose();
    (opener.current as HTMLElement | null)?.focus?.();
  };

  useEffect(() => { primary.current?.focus(); }, [step]);

  // Esc closes; Tab stays inside the dialog.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); close(); return; }
      if (e.key !== "Tab" || !box.current) return;
      const items = box.current.querySelectorAll<HTMLElement>("button, [href], select, input");
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const last = step === STEPS;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-ink/55 p-3 sm:p-6">
      <div ref={box} role="dialog" aria-modal="true" aria-labelledby="tour-title" aria-describedby="tour-body"
        className="w-full max-w-md rounded-2xl bg-sheet shadow-2xl p-5 sm:p-7 space-y-5 max-h-[calc(100vh-1.5rem)] overflow-y-auto">
        <div className="flex items-center justify-between gap-3">
          <p className="text-sm text-ink-soft">{t("tour.step", { n: step, total: STEPS })}</p>
          <button type="button" onClick={close} className="text-sm text-ink-soft hover:text-ink underline underline-offset-4 py-1">
            {t("tour.skip")}
          </button>
        </div>

        <div className="flex gap-1.5" aria-hidden="true">
          {Array.from({ length: STEPS }, (_, i) => (
            <span key={i} className={`h-1.5 flex-1 rounded-full ${i < step ? "bg-uv" : "bg-line"}`} />
          ))}
        </div>

        <div className="space-y-3">
          <h2 id="tour-title" className="text-2xl font-bold" style={{ fontStretch: "112%" }}>{t(`tour.${step}.t` as Key)}</h2>
          <p id="tour-body" className="text-ink-soft leading-relaxed">{t(`tour.${step}.b` as Key)}</p>
        </div>

        {step === 1 && (
          <div className="flex flex-wrap gap-2" role="group" aria-label={t("app.language")}>
            {LANGS.map((l) => (
              <button key={l.code} type="button" lang={l.code} aria-pressed={lang === l.code} onClick={() => setLang(l.code)}
                className={`rounded-lg px-4 py-2 font-medium border ${lang === l.code ? "bg-ink text-white border-ink" : "bg-panel border-line hover:border-uv"}`}>
                {l.name}
              </button>
            ))}
          </div>
        )}
        {step === 4 && (
          <ul className="grid grid-cols-3 gap-2 text-center text-sm">
            <li className="rounded-lg bg-ok-soft text-ok p-3 flex flex-col items-center gap-1.5"><VerdictIcon tone="ok" size={30} label={false} />{t("stamp.genuine")}</li>
            <li className="rounded-lg bg-bad-soft text-bad p-3 flex flex-col items-center gap-1.5"><VerdictIcon tone="bad" size={30} label={false} />{t("stamp.tampered")}</li>
            <li className="rounded-lg bg-warn-soft text-warn p-3 flex flex-col items-center gap-1.5"><VerdictIcon tone="warn" size={30} label={false} />{t("stamp.rescan")}</li>
          </ul>
        )}

        <div className="flex flex-wrap items-center gap-3 pt-1">
          {step > 1 && (
            <button type="button" onClick={() => setStep(step - 1)}
              className="rounded-lg border border-line px-4 py-2.5 font-medium hover:bg-bench">{t("tour.back")}</button>
          )}
          <button ref={primary} type="button" onClick={() => (last ? close() : setStep(step + 1))}
            className="ml-auto rounded-lg bg-uv text-white font-semibold px-5 py-2.5 hover:bg-[#4a2fc4]">
            {last ? t("tour.done") : t("tour.next")}
          </button>
        </div>
      </div>
    </div>
  );
}
