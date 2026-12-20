import { useEffect, useState } from "react";
import {
  certificateFileUrl, downloadFile, getEmployers, getMyCertificates, giveConsent, withdrawConsent,
  type Employer, type StudentCertificate,
} from "../api";
import { useI18n } from "../i18n";
import { useAlerts } from "../alerts";
import VerdictIcon from "../components/VerdictIcon";

export default function StudentPage() {
  const { t, err, date } = useI18n();
  const { announce } = useAlerts();
  const [items, setItems] = useState<StudentCertificate[] | null>(null);
  const [employers, setEmployers] = useState<Employer[]>([]);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  const refresh = () => getMyCertificates().then(setItems).catch((e) => setNotice({ ok: false, text: err(e) }));
  useEffect(() => {
    refresh();
    getEmployers().then(setEmployers).catch(() => {});
  }, []);

  async function share(code: string, employerId: number) {
    const emp = employers.find((e) => e.id === employerId);
    try {
      const r = await giveConsent(code, employerId);
      const who = emp?.organisation ?? emp?.name ?? "";
      const text = r.already ? t("stu.already", { who }) : t("stu.nowVisible", { code, who });
      setNotice({ ok: true, text });
      announce("ok", text);
      refresh();
    } catch (e) { setNotice({ ok: false, text: err(e) }); }
  }

  async function stop(id: number, who: string) {
    try {
      await withdrawConsent(id);
      const text = t("stu.stopped", { who });
      setNotice({ ok: true, text });
      announce("info", text);
      refresh();
    } catch (e) { setNotice({ ok: false, text: err(e) }); }
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="type-display text-[2rem] sm:text-4xl">{t("stu.title")}</h1>
        <p className="mt-2 text-ink-soft max-w-2xl">{t("stu.intro")}</p>
      </div>
      {notice && (
        <p role="status" className={`rounded-lg px-4 py-3 text-sm flex gap-2 ${notice.ok ? "bg-ok-soft text-ok" : "bg-bad-soft text-bad"}`}>
          <VerdictIcon tone={notice.ok ? "ok" : "bad"} size={18} className="mt-0.5" /><span className="min-w-0 break-words">{notice.text}</span>
        </p>
      )}
      {!items ? <p className="text-ink-soft">{t("common.loading")}</p> : !items.length ? (
        <div className="rounded-2xl border border-dashed border-line p-8 text-ink-soft max-w-xl">{t("stu.empty")}</div>
      ) : (
        <ul className="space-y-5">
          {items.map(({ certificate: c, shares }) => (
            <li key={c.cert_code} className="rounded-2xl border border-line bg-sheet p-4 sm:p-6">
              <div className="flex flex-wrap items-start gap-x-6 gap-y-2">
                <div>
                  <p className="text-sm text-ink-soft">{c.doc_type === "memo" ? t("stu.memoSem", { n: c.semester ?? "" }) : t("stu.cert")}</p>
                  <p className="text-xl font-semibold">{c.course}</p>
                  <p className="text-ink-soft">{c.doc_type === "memo" ? t("stu.sgpa", { v: c.marks }) : c.marks} · {t("stu.issued", { date: c.issue_date })}</p>
                </div>
                <div className="sm:ml-auto sm:text-right">
                  <p className="font-mono text-[13px]">{c.cert_code}</p>
                  <span className={`inline-flex items-center gap-1.5 mt-1 rounded-full pl-1 pr-2.5 py-0.5 text-sm font-medium ${c.status === "active" ? "bg-ok-soft text-ok" : "bg-bad-soft text-bad"}`}>
                    <VerdictIcon tone={c.status === "active" ? "ok" : "bad"} size={16} label={false} />
                    {c.status === "active" ? t("stamp.valid") : t("stamp.revoked")}
                  </span>
                </div>
              </div>

              <div className="mt-5 grid grid-cols-1 gap-5 md:grid-cols-2">
                <div>
                  <h2 className="text-sm font-semibold">{t("stu.sharedWith")}</h2>
                  {shares.length ? (
                    <ul className="mt-2 space-y-2">
                      {shares.map((s) => (
                        <li key={s.id} className="flex flex-wrap items-center gap-3 rounded-lg bg-panel border border-line px-3 py-2 text-sm">
                          <span className="min-w-0">
                            <span className="font-medium">{s.organisation ?? s.employer}</span>
                            <span className="block text-ink-soft">{t("stu.since", { date: date(s.shared_at) })}</span>
                          </span>
                          <button type="button" onClick={() => stop(s.id, s.organisation ?? s.employer)}
                            className="ml-auto text-bad hover:underline py-1">{t("stu.stop")}</button>
                        </li>
                      ))}
                    </ul>
                  ) : <p className="mt-2 text-sm text-ink-soft">{t("stu.nobody")}</p>}
                </div>
                <ShareForm employers={employers.filter((e) => !shares.some((s) => s.employer === e.name))}
                  onShare={(id) => share(c.cert_code, id)} />
              </div>

              <div className="mt-4 flex gap-4 text-sm">
                <button type="button" className="text-uv hover:underline py-1"
                  onClick={() => downloadFile(certificateFileUrl(c.cert_code, "pdf"), `${c.cert_code}.pdf`)
                    .catch((e) => setNotice({ ok: false, text: err(e) }))}>{t("stu.download")}</button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function ShareForm({ employers, onShare }: { employers: Employer[]; onShare: (id: number) => void }) {
  const { t } = useI18n();
  const [choice, setChoice] = useState("");
  if (!employers.length) return <p className="text-sm text-ink-soft">{t("stu.allShared")}</p>;
  return (
    <form onSubmit={(e) => { e.preventDefault(); if (choice) { onShare(Number(choice)); setChoice(""); } }}>
      <label className="block text-sm font-semibold" htmlFor={`share-${employers[0].id}`}>{t("stu.shareWith")}</label>
      <div className="mt-2 flex flex-wrap gap-2">
        <select id={`share-${employers[0].id}`} value={choice} onChange={(e) => setChoice(e.target.value)}
          className="min-w-0 flex-1 basis-40 rounded-lg border border-line bg-panel px-3 py-2">
          <option value="">{t("stu.choose")}</option>
          {employers.map((e) => <option key={e.id} value={e.id}>{e.organisation ?? e.name}</option>)}
        </select>
        <button type="submit" disabled={!choice}
          className="rounded-lg bg-uv text-white font-semibold px-4 py-2 hover:bg-[#4a2fc4] disabled:opacity-40">{t("stu.consent")}</button>
      </div>
    </form>
  );
}
