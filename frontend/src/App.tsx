import { NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useEffect, useState, type ReactNode } from "react";
import SystemStatus from "./components/SystemStatus";
import VerifyPage from "./pages/VerifyPage";
import HistoryPage from "./pages/HistoryPage";
import AboutPage from "./pages/AboutPage";
import IssuePage from "./pages/IssuePage";
import CertificateCheckPage from "./pages/CertificateCheckPage";
import LoginPage from "./pages/LoginPage";
import EmployerPage from "./pages/EmployerPage";
import StudentPage from "./pages/StudentPage";
import AuditLogPage from "./pages/AuditLogPage";
import { useAuth } from "./auth";
import Onboarding, { tourSeen } from "./components/Onboarding";
import { LANGS, useI18n, type Key, type Lang } from "./i18n";
import { useAlerts } from "./alerts";
import type { Role } from "./api";

type NavItem = { to: string; label: Key; roles: Role[] | "all" };
const nav: NavItem[] = [
  { to: "/", label: "nav.verify", roles: "all" },
  { to: "/issue", label: "nav.issue", roles: ["institution"] },
  { to: "/employer", label: "nav.employer", roles: ["employer"] },
  { to: "/my-certificates", label: "nav.student", roles: ["student"] },
  { to: "/history", label: "nav.history", roles: ["institution", "employer", "admin"] },
  { to: "/audit", label: "nav.audit", roles: ["admin"] },
  { to: "/how-it-works", label: "nav.about", roles: "all" },
];

export default function App() {
  const { user, logout } = useAuth();
  const { t } = useI18n();
  const navigate = useNavigate();
  const location = useLocation();
  const [menu, setMenu] = useState(false);
  // First visit opens the tour, except from a scanned QR link: show that result first.
  const [tour, setTour] = useState(() => !tourSeen() && !location.pathname.startsWith("/verify/"));
  const items = nav.filter((n) => n.roles === "all" || (user && n.roles.includes(user.role)));

  useEffect(() => { setMenu(false); }, [location.pathname]);

  const links = (stacked: boolean) => items.map((n) => (
    <NavLink
      key={n.to}
      to={n.to}
      end
      className={({ isActive }) =>
        `${stacked ? "block px-3 py-2.5" : "px-3 py-1.5 whitespace-nowrap"} rounded-md transition-colors ${
          isActive ? "bg-ink text-white" : "text-ink-soft hover:text-ink hover:bg-bench"
        }`
      }
    >
      {t(n.label)}
    </NavLink>
  ));

  const account = user ? (
    <div className="flex items-center gap-3 text-sm">
      <span className="leading-tight min-w-0">
        <span className="block font-medium break-all">{user.name}</span>
        <span className="block text-ink-soft">{t(`role.${user.role}`)}</span>
      </span>
      <button type="button" onClick={() => { logout(); navigate("/"); }}
        className="shrink-0 rounded-md border border-line px-3 py-1.5 text-ink-soft hover:text-ink hover:bg-bench">
        {t("app.logout")}
      </button>
    </div>
  ) : (
    <NavLink to="/login" className="inline-block rounded-md bg-ink text-white px-3.5 py-1.5 text-sm font-medium hover:bg-ink/90">
      {t("app.login")}
    </NavLink>
  );

  return (
    <div className="min-h-screen flex flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-sheet focus:px-3 focus:py-2">
        {t("app.skip")}
      </a>
      <header className="border-b border-line bg-panel/90 backdrop-blur sticky top-0 z-20">
        <div className="mx-auto max-w-6xl px-3 sm:px-5 min-h-14 py-2 flex items-center gap-x-3 sm:gap-x-5">
          <NavLink to="/" className="flex items-center gap-2.5 shrink-0" aria-label={t("app.home")}>
            <Seal />
            <span className="text-lg font-bold hidden sm:inline" style={{ fontStretch: "118%" }}>CertiGuard</span>
          </NavLink>
          <nav className="hidden lg:flex flex-wrap gap-1 text-[15px]" aria-label={t("app.mainNav")}>{links(false)}</nav>
          <div className="ml-auto flex items-center gap-1.5 sm:gap-3">
            <SystemStatus />
            <LanguageSelect />
            <SoundToggle />
            <button type="button" onClick={() => setTour(true)} aria-label={t("app.tourLabel")} title={t("app.tourLabel")}
              className="hidden lg:inline-flex rounded-md border border-line px-3 py-1.5 text-sm text-ink-soft hover:text-ink hover:bg-bench">
              {t("app.tour")}
            </button>
            <div className="hidden lg:block">{account}</div>
            <button type="button" className="lg:hidden rounded-md border border-line p-2 text-ink-soft hover:text-ink"
              aria-expanded={menu} aria-controls="mobile-menu" aria-label={t("app.menu")} onClick={() => setMenu(!menu)}>
              <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
                {menu ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
              </svg>
            </button>
          </div>
        </div>
        {menu && (
          <div id="mobile-menu" className="lg:hidden border-t border-line bg-panel px-3 sm:px-5 py-3 space-y-3">
            <nav className="grid gap-1 text-[15px]" aria-label={t("app.mainNav")}>{links(true)}</nav>
            <div className="flex flex-wrap items-center gap-3 border-t border-line pt-3">
              {account}
              <button type="button" onClick={() => { setMenu(false); setTour(true); }}
                className="ml-auto rounded-md border border-line px-3 py-1.5 text-sm text-ink-soft hover:text-ink hover:bg-bench">
                {t("app.tour")}
              </button>
            </div>
          </div>
        )}
      </header>

      <main id="main" className="flex-1 mx-auto w-full max-w-6xl px-4 sm:px-5 py-6 sm:py-10">
        <Routes>
          <Route path="/" element={<VerifyPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/issue" element={<RequireRole roles={["institution"]}><IssuePage /></RequireRole>} />
          <Route path="/employer" element={<RequireRole roles={["employer"]}><EmployerPage /></RequireRole>} />
          <Route path="/my-certificates" element={<RequireRole roles={["student"]}><StudentPage /></RequireRole>} />
          <Route path="/history" element={<RequireRole roles={["institution", "employer", "admin"]}><HistoryPage /></RequireRole>} />
          <Route path="/audit" element={<RequireRole roles={["admin"]}><AuditLogPage /></RequireRole>} />
          <Route path="/verify/:code" element={<CertificateCheckPage />} />
          <Route path="/how-it-works" element={<AboutPage />} />
        </Routes>
      </main>

      <footer className="border-t border-line text-sm text-ink-soft">
        <div className="mx-auto max-w-6xl px-4 sm:px-5 py-5">{t("app.footer")}</div>
      </footer>

      {tour && <Onboarding onClose={() => setTour(false)} />}
    </div>
  );
}

function LanguageSelect() {
  const { lang, setLang, t } = useI18n();
  return (
    <label className="relative flex items-center">
      <span className="sr-only">{t("app.language")}</span>
      <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" className="pointer-events-none absolute left-2 text-ink-soft"
        fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" /></svg>
      <select value={lang} onChange={(e) => setLang(e.target.value as Lang)}
        className="appearance-none rounded-md border border-line bg-sheet pl-7 pr-2 py-1.5 text-sm font-medium hover:border-uv">
        {LANGS.map((l) => <option key={l.code} value={l.code} lang={l.code}>{l.name}</option>)}
      </select>
    </label>
  );
}

function SoundToggle() {
  const { t } = useI18n();
  const { sound, setSound } = useAlerts();
  return (
    <button type="button" onClick={() => setSound(!sound)} aria-pressed={sound} aria-label={t("app.sound")}
      title={sound ? t("app.soundOn") : t("app.soundOff")}
      className={`rounded-md border p-1.5 ${sound ? "border-uv text-uv bg-uv-soft" : "border-line text-ink-soft"} hover:border-uv`}>
      <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M4 9v6h4l5 4V5L8 9H4z" />
        {sound ? <path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12" /> : <path d="M17 9l5 6M22 9l-5 6" />}
      </svg>
    </button>
  );
}

/** Shows the page only to the right roles; anyone else is told which account it needs. */
function RequireRole({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user, checking } = useAuth();
  const { t } = useI18n();
  if (checking) return <p className="text-ink-soft">{t("guard.checking")}</p>;
  if (user && roles.includes(user.role)) return <>{children}</>;
  const needs = roles.map((r) => t(`role.${r}`)).join(", ");
  return (
    <div className="max-w-lg rounded-2xl border border-line bg-sheet p-6 sm:p-8">
      <h1 className="text-2xl font-bold" style={{ fontStretch: "112%" }}>
        {user ? t("guard.wrongRole") : t("guard.loginFirst")}
      </h1>
      <p className="mt-2 text-ink-soft">
        {t("guard.needs", { roles: needs })}
        {user && ` ${t("guard.youAre", { role: t(`role.${user.role}`) })}`}
      </p>
      {!user && (
        <NavLink to="/login" className="inline-block mt-5 rounded-lg bg-uv text-white font-semibold px-5 py-2.5 hover:bg-[#4a2fc4]">
          {t("app.login")}
        </NavLink>
      )}
    </div>
  );
}

function Seal() {
  return (
    <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="7" fill="#14213D" />
      <circle cx="16" cy="16" r="9" fill="none" stroke="#8B74FF" strokeWidth="2" />
      <path d="M11.5 16.5l3 3 6-7" fill="none" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
