import { useEffect, useState } from "react";
import { getEvidence, getHealth, type Evidence, type Health } from "../api";
import { useI18n, type Key } from "../i18n";

const STEPS = [1, 2, 3, 4, 5, 6] as const;

export default function AboutPage() {
  const { t, tn } = useI18n();
  const [health, setHealth] = useState<Health | null>(null);
  const [ev, setEv] = useState<Evidence | null>(null);
  useEffect(() => {
    getHealth().then(setHealth).catch(() => {});
    getEvidence().then(setEv).catch(() => {});
  }, []);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] gap-12">
      <section className="space-y-6 max-w-[40rem]">
        <h1 className="type-display text-[2rem] sm:text-5xl">{t("about.title")}</h1>
        <ol className="space-y-5">
          {STEPS.map((n) => (
            <li key={n} className="flex gap-4">
              <span className="size-8 shrink-0 rounded-full bg-ink text-white grid place-items-center font-semibold">{n}</span>
              <div className="min-w-0">
                <h2 className="font-semibold text-lg">{t(`about.s${n}.t` as Key)}</h2>
                <p className="text-ink-soft leading-relaxed">{t(`about.s${n}.b` as Key)}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section className="space-y-6">
        <div className="rounded-2xl bg-panel border border-line p-4 sm:p-6 space-y-3">
          <h2 className="text-xl font-bold" style={{ fontStretch: "112%" }}>{t("about.acc")}</h2>
          {ev ? (
            <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 text-ink-soft">
              <dt>{t("about.a.fields")}</dt>
              <dd className="font-semibold text-ink tabular-nums">{ev.ocr_field_accuracy.correct}/{ev.ocr_field_accuracy.total}</dd>
              <dt>{t("about.a.tamper")}</dt>
              <dd className="font-semibold text-ink tabular-nums">{ev.tamper_detection.passed}/{ev.tamper_detection.total}</dd>
              <dt>{t("about.a.genuine")}</dt>
              <dd className="font-semibold text-ink tabular-nums">{ev.genuine_pass.passed}/{ev.genuine_pass.total}</dd>
              <dt>{t("about.a.scan")}</dt>
              <dd className="font-semibold text-ink tabular-nums">{ev.scan_like_pass.passed}/{ev.scan_like_pass.total}</dd>
              <dt>{t("about.a.time")}</dt>
              <dd className="font-semibold text-ink tabular-nums">{t("res.seconds", { n: (ev.verify_time_ms.median / 1000).toFixed(2) })}</dd>
              {ev.memos && (
                <>
                  <dt>{t("about.a.memoRows")}</dt>
                  <dd className="font-semibold text-ink tabular-nums">{ev.memos.row_read_accuracy.correct}/{ev.memos.row_read_accuracy.total}</dd>
                  <dt>{t("about.a.memoTamper")}</dt>
                  <dd className="font-semibold text-ink tabular-nums">{ev.memos.tamper_detection.passed}/{ev.memos.tamper_detection.total}</dd>
                  <dt>{t("about.a.memoGenuine")}</dt>
                  <dd className="font-semibold text-ink tabular-nums">{ev.memos.genuine_pass.passed}/{ev.memos.genuine_pass.total}</dd>
                </>
              )}
            </dl>
          ) : (
            <p className="text-ink-soft">{tn("about.run", { cmd: <code className="font-mono text-sm">python -m scripts.measure_accuracy</code> })}</p>
          )}
          <p className="text-sm text-ink-soft">{t("about.note")}</p>
        </div>
        <div className="rounded-2xl border border-line p-4 sm:p-6 space-y-3">
          <h2 className="text-xl font-bold" style={{ fontStretch: "112%" }}>{t("about.cant")}</h2>
          <ul className="list-disc pl-5 space-y-2 text-ink-soft leading-relaxed">
            <li>{t("about.cant1")}</li>
            <li>{t("about.cant2")}</li>
          </ul>
        </div>
        {health?.blockchain.address && (
          <p className="text-sm text-ink-soft">
            {tn("about.registry", {
              addr: <span className="font-mono break-all">{health.blockchain.address}</span>,
              chain: health.blockchain.chain_id, block: health.blockchain.block,
            })}
          </p>
        )}
      </section>
    </div>
  );
}
