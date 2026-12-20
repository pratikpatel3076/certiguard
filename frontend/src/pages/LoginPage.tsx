import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError } from "../api";
import { HOME, useAuth } from "../auth";
import { useI18n } from "../i18n";

/* Fictional demo accounts (created by seed_demo); the password is in .env. */
const DEMO = [
  { email: "institution@certiguard.demo", role: "institution" },
  { email: "student@certiguard.demo", role: "student" },
  { email: "employer@certiguard.demo", role: "employer" },
  { email: "admin@certiguard.demo", role: "admin" },
] as const;

export default function LoginPage() {
  const { login } = useAuth();
  const { t, tn, err } = useI18n();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ text: string; limited: boolean } | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const u = await login(email, password);
      navigate(HOME[u.role]);
    } catch (e) {
      const status = e instanceof ApiError ? e.status : 0;
      const text = status === 429 ? t("login.tooMany") : status === 401 ? t("login.wrong") : err(e);
      setError({ text, limited: status === 429 });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,26rem)_1fr] items-start">
      <form onSubmit={submit} className="rounded-2xl border border-line bg-sheet p-5 sm:p-7 space-y-5" noValidate>
        <div>
          <h1 className="text-3xl font-bold" style={{ fontStretch: "118%" }}>{t("login.title")}</h1>
          <p className="mt-1 text-ink-soft">{t("login.sub")}</p>
        </div>
        <label className="block">
          <span className="text-sm font-medium">{t("login.email")}</span>
          <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-panel px-3 py-2.5 focus:outline-none focus:ring-2 focus:ring-uv" />
        </label>
        <label className="block">
          <span className="text-sm font-medium">{t("login.password")}</span>
          <input type="password" autoComplete="current-password" required value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-panel px-3 py-2.5 focus:outline-none focus:ring-2 focus:ring-uv" />
        </label>
        {error && (
          <p role="alert" className={`rounded-lg px-3 py-2 text-sm ${error.limited ? "bg-warn-soft text-warn" : "bg-bad-soft text-bad"}`}>
            {error.text}
          </p>
        )}
        <button type="submit" disabled={busy || !email || !password}
          className="w-full rounded-lg bg-uv text-white font-semibold px-6 py-3 hover:bg-[#4a2fc4] disabled:opacity-40">
          {busy ? t("login.busy") : t("login.title")}
        </button>
      </form>

      <section aria-labelledby="demo-title">
        <h2 id="demo-title" className="text-lg font-semibold">{t("login.demo")}</h2>
        <p className="text-ink-soft text-sm mt-1">{tn("login.demoSub", { env: <code className="font-mono">.env</code> })}</p>
        <ul className="mt-4 grid gap-3 sm:grid-cols-2">
          {DEMO.map((d) => (
            <li key={d.email}>
              <button type="button" onClick={() => setEmail(d.email)}
                className={`w-full text-left rounded-xl border p-4 transition-colors hover:border-uv ${email === d.email ? "border-uv bg-uv-soft" : "border-line bg-sheet"}`}>
                <span className="block font-semibold">{t(`role.${d.role}`)}</span>
                <span className="block font-mono text-[13px] text-ink-soft break-all">{d.email}</span>
                <span className="block text-sm text-ink-soft mt-1">{t(`login.does.${d.role}`)}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
