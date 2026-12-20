import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { LOCALE, useI18n, type Lang } from "./i18n";

/* Alerts that work without reading: a sound cue (always available, made with
   Web Audio so nothing has to be installed) plus a spoken sentence in the
   chosen language when the device has a voice for it. */

export type Tone = "ok" | "bad" | "warn" | "info";

const STORE = "certiguard.sound";
let ctx: AudioContext | null = null;

/** Browsers only allow sound after a user gesture, so the context is opened on the first one. */
function audio() {
  if (!ctx) {
    const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AC) return null;
    ctx = new AC();
  }
  if (ctx.state === "suspended") void ctx.resume();
  return ctx;
}
if (typeof window !== "undefined") {
  const unlock = () => { audio(); };
  window.addEventListener("pointerdown", unlock, { capture: true });
  window.addEventListener("keydown", unlock, { capture: true });
}

function note(ac: AudioContext, freq: number, start: number, dur: number, type: OscillatorType, peak: number) {
  const osc = ac.createOscillator();
  const gain = ac.createGain();
  osc.type = type;
  osc.frequency.value = freq;
  gain.gain.setValueAtTime(0.0001, start);
  gain.gain.exponentialRampToValueAtTime(peak, start + 0.02);
  gain.gain.exponentialRampToValueAtTime(0.0001, start + dur);
  osc.connect(gain).connect(ac.destination);
  osc.start(start);
  osc.stop(start + dur + 0.02);
}

/** A rising chime for good news, a low double buzz for a problem, a single mid tone for "look again". */
export function playCue(tone: Tone) {
  const ac = audio();
  if (!ac) return;
  const t = ac.currentTime + 0.01;
  if (tone === "ok") {
    note(ac, 660, t, 0.18, "sine", 0.25);
    note(ac, 990, t + 0.14, 0.3, "sine", 0.25);
  } else if (tone === "bad") {
    note(ac, 170, t, 0.22, "square", 0.12);
    note(ac, 170, t + 0.3, 0.32, "square", 0.12);
  } else {
    note(ac, 440, t, 0.3, "triangle", 0.22);
  }
}

function voiceFor(lang: Lang): SpeechSynthesisVoice | null {
  if (!("speechSynthesis" in window)) return null;
  const want = LOCALE[lang].toLowerCase();
  const prefix = want.slice(0, 2);
  const voices = window.speechSynthesis.getVoices();
  return voices.find((v) => v.lang.toLowerCase().replace("_", "-") === want)
    ?? voices.find((v) => v.lang.toLowerCase().startsWith(prefix))
    ?? null;
}

interface AlertState {
  sound: boolean;
  setSound: (on: boolean) => void;
  /** Whether this device can speak the current language. */
  canSpeak: boolean;
  /** Plays the cue for the tone, then speaks the text (if sound is on). */
  announce: (tone: Tone, text: string) => void;
  speak: (text: string) => void;
}

const Ctx = createContext<AlertState | null>(null);

export function AlertProvider({ children }: { children: ReactNode }) {
  const { lang } = useI18n();
  const [sound, setSoundState] = useState(() => localStorage.getItem(STORE) !== "off");
  const [voicesReady, setVoicesReady] = useState(0);

  useEffect(() => {
    if (!("speechSynthesis" in window)) return;
    const bump = () => setVoicesReady((n) => n + 1);
    window.speechSynthesis.addEventListener("voiceschanged", bump);
    bump();
    return () => window.speechSynthesis.removeEventListener("voiceschanged", bump);
  }, []);

  const setSound = useCallback((on: boolean) => {
    localStorage.setItem(STORE, on ? "on" : "off");
    setSoundState(on);
    if (!on && "speechSynthesis" in window) window.speechSynthesis.cancel();
  }, []);

  // voicesReady re-runs this once the browser has loaded its voice list.
  const canSpeak = useMemo(() => !!voiceFor(lang), [lang, voicesReady]);

  const speak = useCallback((text: string) => {
    if (!("speechSynthesis" in window)) return;
    const voice = voiceFor(lang);
    if (!voice) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.voice = voice;
    u.lang = voice.lang;
    u.rate = 0.95;
    window.speechSynthesis.speak(u);
  }, [lang]);

  const announce = useCallback((tone: Tone, text: string) => {
    if (!sound) return;
    playCue(tone);
    // Let the cue finish before the voice starts.
    window.setTimeout(() => speak(text), tone === "bad" ? 750 : 550);
  }, [sound, speak]);

  return <Ctx.Provider value={{ sound, setSound, canSpeak, announce, speak }}>{children}</Ctx.Provider>;
}

export function useAlerts() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAlerts outside AlertProvider");
  return c;
}
