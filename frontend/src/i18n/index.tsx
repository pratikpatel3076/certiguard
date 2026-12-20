import { createContext, Fragment, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { en, type Dict, type Key } from "./en";
import { te } from "./te";
import { hi } from "./hi";
import { ApiError } from "../api";

export type Lang = "en" | "te" | "hi";
export type { Key };

const DICTS: Record<Lang, Dict> = { en, te, hi };
/** Each language's own name, so a reader finds theirs without knowing the current one. */
export const LANGS: { code: Lang; name: string }[] = [
  { code: "en", name: "English" },
  { code: "te", name: "తెలుగు" },
  { code: "hi", name: "हिंदी" },
];
/** BCP-47 tags for dates, numbers and the speech voice. */
export const LOCALE: Record<Lang, string> = { en: "en-IN", te: "te-IN", hi: "hi-IN" };
/** Language names as spoken in the current language, for "no Telugu voice" notes. */
const LANG_NAME: Record<Lang, Record<Lang, string>> = {
  en: { en: "English", te: "Telugu", hi: "Hindi" },
  te: { en: "ఇంగ్లీష్", te: "తెలుగు", hi: "హిందీ" },
  hi: { en: "अंग्रेज़ी", te: "तेलुगु", hi: "हिंदी" },
};

const STORE = "certiguard.lang";
type Vars = Record<string, string | number>;

function fill(s: string, vars?: Vars) {
  return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m)) : s;
}

export interface I18n {
  lang: Lang;
  locale: string;
  setLang: (l: Lang) => void;
  t: (key: Key, vars?: Vars) => string;
  /** Like t, but a placeholder can hold a link or <code>, placed where the language puts it. */
  tn: (key: Key, nodes: Record<string, ReactNode>) => ReactNode;
  date: (iso: string | Date) => string;
  langName: (l: Lang) => string;
  /** A readable message for any failed request, in the current language. */
  err: (e: unknown) => string;
}

const Ctx = createContext<I18n | null>(null);

function initial(): Lang {
  const saved = localStorage.getItem(STORE);
  if (saved === "en" || saved === "te" || saved === "hi") return saved;
  return "en";
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initial);

  useEffect(() => {
    document.documentElement.lang = LOCALE[lang];
  }, [lang]);

  const setLang = useCallback((l: Lang) => {
    localStorage.setItem(STORE, l);
    setLangState(l);
  }, []);

  const value = useMemo<I18n>(() => {
    const dict = DICTS[lang];
    const t = (key: Key, vars?: Vars) => fill(dict[key] ?? en[key], vars);
    const tn = (key: Key, nodes: Record<string, ReactNode>) => {
      const parts = (dict[key] ?? en[key]).split(/(\{\w+\})/);
      return parts.map((p, i) => {
        const m = /^\{(\w+)\}$/.exec(p);
        return <Fragment key={i}>{m && m[1] in nodes ? nodes[m[1]] : p}</Fragment>;
      });
    };
    const date = (iso: string | Date) => new Date(iso).toLocaleString(LOCALE[lang]);
    const err = (e: unknown) => {
      if (e instanceof ApiError) {
        if (e.status === 0) return t("err.offline");
        if (e.status === 429) return t("err.rate");
        if (e.status === 401) return t("err.auth");
        if (e.status === 403) return t("err.forbidden");
        if (e.status === 413) return t("err.tooBig");
        if (e.status === 415) return t("err.fileType");
        if (e.status >= 500 && e.status !== 503) return t("err.server");
        // 4xx validation messages name the exact problem; they come from the server in English.
        return e.message;
      }
      return e instanceof Error && e.message ? e.message : t("err.generic");
    };
    return { lang, locale: LOCALE[lang], setLang, t, tn, date, langName: (l) => LANG_NAME[lang][l], err };
  }, [lang, setLang]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useI18n() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useI18n outside I18nProvider");
  return c;
}
