import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { verifyCertificate, type VerifyResponse } from "../api";
import LightTable from "../components/LightTable";
import StepList, { PENDING_STEPS } from "../components/StepList";
import ResultDetails from "../components/ResultDetails";
import VerdictIcon from "../components/VerdictIcon";
import SpeakButton from "../components/SpeakButton";
import { useI18n, type Key } from "../i18n";
import { useAlerts } from "../alerts";
import { headline, stampText, toneOf } from "../verdict";

// Written by `python -m scripts.seed_demo` (issued on the current chain).
const SAMPLES: { file: string; label: Key }[] = [
  { file: "issued-certificate.png", label: "sample.issued" },
  { file: "issued-certificate.pdf", label: "sample.issuedPdf" },
  { file: "tampered-marks.png", label: "sample.marks" },
  { file: "tampered-name.png", label: "sample.name" },
  { file: "revoked-certificate.png", label: "sample.revoked" },
  { file: "unknown-id.png", label: "sample.unknown" },
  { file: "issued-memo.png", label: "sample.memo" },
  { file: "tampered-memo-grade.png", label: "sample.memoGrade" },
  { file: "tampered-memo-marks.png", label: "sample.memoMarks" },
  { file: "internship.png", label: "sample.internship" },
  { file: "internship-edited.png", label: "sample.internshipEdited" },
  { file: "diploma-mill.png", label: "sample.mill" },
  { file: "template-fake.png", label: "sample.template" },
  { file: "board-memo.png", label: "sample.board" },
  { file: "board-memo-edited.png", label: "sample.boardEdited" },
];

const ACCEPT = ".png,.jpg,.jpeg,.pdf,image/png,image/jpeg,application/pdf";

export default function VerifyPage() {
  const { user } = useAuth();
  const { t, lang, err } = useI18n();
  const { announce } = useAlerts();
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [result, setResult] = useState<VerifyResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const resultRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => () => { if (previewUrl) URL.revokeObjectURL(previewUrl); }, [previewUrl]);

  function choose(f: File) {
    setFile(f);
    setResult(null);
    setError(null);
    setPreviewUrl(URL.createObjectURL(f));
  }

  async function check(f = file) {
    if (!f || checking) return;
    setChecking(true);
    setResult(null);
    setError(null);
    try {
      const r = await verifyCertificate(f);
      setResult(r);
      const hl = headline(r, t);
      announce(toneOf(r.verdict), `${hl.title}. ${hl.body}`);
      requestAnimationFrame(() => {
        const el = resultRef.current;
        if (!el) return;
        el.focus({ preventScroll: true });
        // On one-column (narrow) layouts the result sits below the document.
        if (window.matchMedia("(max-width: 1023px)").matches) {
          const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
          el.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
        }
      });
    } catch (e) {
      const msg = err(e);
      setError(msg);
      announce("warn", `${t("verify.didntRun")}. ${msg}`);
    } finally {
      setChecking(false);
    }
  }

  async function trySample(name: string) {
    const res = await fetch(`/samples/${name}`);
    if (!res.ok) {
      setError(t("verify.samplesMissing"));
      return;
    }
    const blob = await res.blob();
    const f = new File([blob], name, { type: blob.type });
    choose(f);
    check(f);
  }

  const h = result ? headline(result, t) : null;
  // English keeps the server's fuller sentence; other languages use the one built from codes.
  const body = result && h ? (lang === "en" ? result.message : h.body) : "";
  const isPdf = !!file && (file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf"));

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)] gap-10 lg:gap-14 items-start">
      <section aria-labelledby="verify-title" className="space-y-6">
        <div className="space-y-3 max-w-[38rem]">
          <h1 id="verify-title" className="type-display text-[2rem] leading-tight sm:text-5xl">{t("verify.title")}</h1>
          <p className="text-base sm:text-lg text-ink-soft leading-relaxed">{t("verify.intro")}</p>
        </div>

        {(!user || user.role === "student") && <GuestNotice loggedIn={!!user} />}

        <LightTable
          previewUrl={previewUrl}
          isPdf={isPdf}
          filename={file?.name}
          checking={checking}
          verdict={result?.verdict ?? null}
          stampText={result ? stampText(result, t) : ""}
          onBrowse={() => inputRef.current?.click()}
          onDropFile={choose}
        />

        <input
          ref={inputRef}
          type="file"
          accept={ACCEPT}
          className="sr-only"
          aria-label={t("verify.fileLabel")}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) choose(f);
            e.target.value = "";
          }}
        />

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => check()}
            disabled={!file || checking}
            className="rounded-lg bg-uv text-white font-semibold px-6 py-3 hover:bg-[#4a2fc4] disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          >
            {checking ? t("verify.checking") : t("verify.check")}
          </button>
          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            disabled={checking}
            className="rounded-lg border border-line bg-sheet px-5 py-3 font-medium hover:border-ink-faint disabled:opacity-40 transition-colors"
          >
            {file ? t("verify.chooseAnother") : t("verify.chooseFile")}
          </button>
          {file && <span className="text-sm text-ink-soft truncate max-w-full sm:max-w-[16rem]" title={file.name}>{file.name}</span>}
        </div>

        <div>
          <h2 className="text-sm text-ink-soft mb-2">{t("verify.samples")}</h2>
          <div className="flex flex-wrap gap-2">
            {SAMPLES.map((s) => (
              <button
                key={s.file}
                type="button"
                disabled={checking}
                onClick={() => trySample(s.file)}
                className="rounded-full border border-line bg-panel px-3.5 py-1.5 text-sm hover:border-uv hover:text-uv disabled:opacity-40 transition-colors"
              >
                {t(s.label)}
              </button>
            ))}
          </div>
        </div>
      </section>

      <aside className="lg:sticky lg:top-24 rounded-2xl bg-panel border border-line p-4 sm:p-6 space-y-6" aria-live="polite">
        {error ? (
          <div role="alert" className="rounded-lg bg-warn-soft text-warn p-4 flex gap-3">
            <VerdictIcon tone="warn" size={24} />
            <div className="min-w-0">
              <p className="font-semibold">{t("verify.didntRun")}</p>
              <p className="text-sm mt-1 break-words">{error}</p>
            </div>
          </div>
        ) : h ? (
          <div className="flex gap-3">
            <VerdictIcon tone={toneOf(result!.verdict)} size={34} className="mt-0.5" />
            <div className="min-w-0">
              <h2 ref={resultRef} tabIndex={-1} className="text-2xl font-bold outline-none" style={{ fontStretch: "112%" }}>
                {h.title}
              </h2>
              <p className="text-ink-soft mt-1.5 leading-relaxed">{body}</p>
              <SpeakButton text={`${h.title}. ${h.body}`} />
            </div>
          </div>
        ) : (
          <div>
            <h2 className="text-2xl font-bold" style={{ fontStretch: "112%" }}>
              {checking ? t("verify.examining") : t("verify.howTitle")}
            </h2>
            <p className="text-ink-soft mt-1.5">
              {checking ? t("verify.usually") : t("verify.eachStep")}
            </p>
          </div>
        )}

        <StepList steps={result?.steps ?? PENDING_STEPS} checking={checking} idle={!result && !checking} audited={!!result?.audit} />

        {result && <ResultDetails result={result} />}
      </aside>
    </div>
  );
}

/** Uploads need an institution, employer or admin account; checking an ID is open to anyone. */
function GuestNotice({ loggedIn }: { loggedIn: boolean }) {
  const navigate = useNavigate();
  const { t, tn } = useI18n();
  const [code, setCode] = useState("");
  return (
    <div className="rounded-xl border border-line bg-sheet p-4 space-y-3 max-w-[38rem]">
      <p className="text-sm text-ink-soft">
        {loggedIn ? t("verify.guestLoggedIn") : tn("verify.guestNeed", {
          login: <Link to="/login" className="text-uv font-medium hover:underline">{t("app.login")}</Link>,
        })}{" "}{t("verify.anyone")}
      </p>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (code.trim()) navigate(`/verify/${encodeURIComponent(code.trim())}`); }}>
        <label htmlFor="guest-code" className="sr-only">{t("verify.certId")}</label>
        <input id="guest-code" value={code} onChange={(e) => setCode(e.target.value)} placeholder="CG-XXXXXX" maxLength={20}
          className="min-w-0 flex-1 rounded-lg border border-line bg-panel px-3 py-2 font-mono uppercase" />
        <button type="submit" disabled={!code.trim()}
          className="shrink-0 rounded-lg bg-ink text-white font-medium px-4 py-2 disabled:opacity-40">{t("verify.checkId")}</button>
      </form>
    </div>
  );
}
