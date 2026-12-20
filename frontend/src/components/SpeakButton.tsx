import { useAlerts } from "../alerts";
import { useI18n } from "../i18n";

/** Replays the spoken result; says plainly when the device has no voice for the language. */
export default function SpeakButton({ text }: { text: string }) {
  const { t, lang, langName } = useI18n();
  const { canSpeak, speak, sound } = useAlerts();
  if (!canSpeak) {
    return sound ? <p className="text-sm text-ink-soft mt-2">{t("verify.noVoice", { lang: langName(lang) })}</p> : null;
  }
  return (
    <button type="button" onClick={() => speak(text)}
      className="mt-2 inline-flex items-center gap-2 rounded-lg border border-line bg-sheet px-3 py-2 text-sm font-medium hover:border-uv hover:text-uv">
      <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M4 9v6h4l5 4V5L8 9H4z" /><path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12" />
      </svg>
      {t("verify.speakAgain")}
    </button>
  );
}
