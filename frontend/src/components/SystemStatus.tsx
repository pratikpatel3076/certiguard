import { useEffect, useState } from "react";
import { getHealth, type Health } from "../api";
import { useI18n } from "../i18n";

/** Three small indicators: is OCR, the AI model and the blockchain ready? */
export default function SystemStatus() {
  const { t } = useI18n();
  const [health, setHealth] = useState<Health | null>(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    let alive = true;
    const load = () =>
      getHealth()
        .then((h) => alive && (setHealth(h), setOffline(false)))
        .catch(() => alive && setOffline(true));
    load();
    const id = setInterval(load, 15000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  if (offline) {
    return (
      <p className="flex items-center gap-2 text-sm text-bad" role="status">
        <Dot ok={false} /> <span className="hidden sm:inline">{t("status.offline")}</span><span className="sr-only sm:hidden">{t("status.offline")}</span>
      </p>
    );
  }
  if (!health) return <p className="text-sm text-ink-faint" role="status"><span className="sr-only">{t("status.checking")}</span><span aria-hidden="true">…</span></p>;

  const items = [
    { name: t("status.ocr"), check: health.ocr },
    { name: t("status.model"), check: health.model },
    { name: t("status.chain"), check: health.blockchain },
  ];
  return (
    <ul className="flex items-center gap-3 xl:gap-4 text-sm text-ink-soft" aria-label={t("status.label")}>
      {items.map((i) => (
        <li key={i.name} className="flex items-center gap-1.5 whitespace-nowrap" title={`${i.name}: ${i.check.detail}`}>
          <Dot ok={i.check.ok} />
          <span className="hidden xl:inline" aria-hidden="true">{i.name}</span>
          <span className="sr-only">{t(i.check.ok ? "status.ready" : "status.notReady", { name: i.name })}</span>
        </li>
      ))}
    </ul>
  );
}

function Dot({ ok }: { ok: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={`inline-block size-2 rounded-full ${ok ? "bg-ok" : "bg-bad"}`}
      style={{ boxShadow: `0 0 0 3px ${ok ? "var(--color-ok-soft)" : "var(--color-bad-soft)"}` }}
    />
  );
}
