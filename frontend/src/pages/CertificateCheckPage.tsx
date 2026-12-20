import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { verifyByCode, type VerifyResponse } from "../api";
import ResultDetails from "../components/ResultDetails";
import StepList, { PENDING_STEPS } from "../components/StepList";
import VerdictIcon from "../components/VerdictIcon";
import SpeakButton from "../components/SpeakButton";
import { useI18n } from "../i18n";
import { useAlerts } from "../alerts";
import { headline, stampText, toneOf } from "../verdict";

/** Where a certificate's QR code leads: checks the ID against the chain. */
export default function CertificateCheckPage() {
  const { code = "" } = useParams();
  const { t, tn, lang, err } = useI18n();
  const { announce } = useAlerts();
  const [result, setResult] = useState<VerifyResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setResult(null);
    setError(null);
    verifyByCode(code).then(setResult).catch((e) => setError(err(e)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [code]);

  // Speak once per result; browsers may hold the sound until the page has been tapped.
  useEffect(() => {
    if (!result) return;
    const hl = headline(result, t);
    announce(toneOf(result.verdict), `${hl.title}. ${hl.body}`);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [result]);

  const h = result ? headline(result, t) : null;
  const body = result && h ? (lang === "en" ? result.message : h.body) : "";

  return (
    <div className="max-w-[46rem] mx-auto space-y-6">
      <p className="text-ink-soft">
        {tn("check.cert", { code: <span className="font-mono text-ink break-all">{code.toUpperCase()}</span> })}
      </p>

      {error && <div role="alert" className="rounded-lg bg-bad-soft text-bad p-4">{error}</div>}

      <div className="rounded-2xl bg-panel border border-line p-4 sm:p-8 space-y-6" aria-live="polite">
        {result && h ? (
          <div className="flex flex-wrap items-center gap-x-6 gap-y-4">
            <span className="stamp text-2xl sm:text-3xl inline-flex items-center gap-[0.3em]" data-verdict={result.verdict}>
              <VerdictIcon tone={toneOf(result.verdict)} size={30} className="stamp-icon" />{stampText(result, t)}
            </span>
            <div className="min-w-0 flex-1 basis-64">
              <h1 className="text-2xl sm:text-3xl font-bold" style={{ fontStretch: "115%" }}>{h.title}</h1>
              <p className="text-ink-soft mt-1">{body}</p>
              <SpeakButton text={`${h.title}. ${h.body}`} />
            </div>
          </div>
        ) : (
          !error && <h1 className="text-2xl font-bold">{t("check.checking")}</h1>
        )}

        <StepList steps={result?.steps ?? PENDING_STEPS} checking={!result && !error} />
        {result && <ResultDetails result={result} />}
      </div>

      <p className="text-ink-soft">
        {t("check.note")}{" "}
        <Link to="/" className="text-uv underline underline-offset-4 font-medium">{t("check.upload")}</Link>
      </p>
    </div>
  );
}
