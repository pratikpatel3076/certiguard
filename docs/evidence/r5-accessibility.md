# R5 — languages, alerts and accessibility: evidence

Checked 20 Dec 2026 against the dev build (`npm run dev`), demo data seeded.

## Languages
- English, Telugu and Hindi dictionaries: `frontend/src/i18n/en.ts`, `te.ts`, `hi.ts` (same keys; `te`/`hi` are typed `Record<Key,string>`, so a missing string fails `npm run typecheck` — confirmed by deleting `tour.skip` from `te.ts`).
- Scanned in **Telugu and Hindi** at 360 px: Verify (and with a "marks changed" result), Login, certificate check by ID, Employer (bulk 50), History, Issue, Audit log, My certificates, How it works, the onboarding dialog, and the phone menu. Only English left on screen is data: names, institutions, course titles, file names, and product names (CertiGuard, Tesseract, QR).
- Untranslated-string check: the only keys identical to English in `te.ts`/`hi.ts` are acronyms (OCR, SGPA, PDF). Keys built at run time (audit actions, audit checks, fields, verdicts, roles, tour and how-it-works steps) were checked against `en.ts`: none missing.
- `<html lang>` follows the switch (`en-IN`, `te-IN`, `hi-IN`) so screen readers pick the right voice.

## Alerts
- Icon + colour + sound for every verdict; speech in the chosen language when the speaker toggle is on.
- Speech path: with a Telugu voice present, a Telugu "memo marks changed" result is spoken as a `te-IN` utterance with Telugu text (checked by capturing `speechSynthesis.speak`).
- This laptop's Windows voices are English only, so Telugu/Hindi speech needs the browser's own voices; Edge has online te-IN and hi-IN voices. Without one the app shows a note and still plays the cue. Before the demo, run in Edge DevTools: `speechSynthesis.getVoices().filter(v=>/te|hi/.test(v.lang)).map(v=>v.name)`.

## 360 px phone width
- `document.documentElement.scrollWidth` = 360 on every page listed above, in both Telugu and Hindi, logged in with the matching role (22 page/language runs).

## Lighthouse (accessibility, mobile, 360×780)
| Page | Score |
|---|---|
| `/` Verify (with onboarding open) | 100 |
| `/how-it-works` | 100 |
| `/login` | 100 |
| `/verify/CG-MNJ4KN` | 100 |

Reports: `docs/evidence/lighthouse/*.report.html`. The home report flagged one zero-weight item (the drop zone's spoken label didn't match its visible text); the extra label has since been removed.

## axe-core 4 (WCAG 2.1 A + AA), 360 px
Logged-in pages can't be reached by Lighthouse (the login token lives in the tab), so all pages were also run through axe-core in the browser with each role's session: Verify, Login, How it works, certificate check, Employer, History, Issue, Audit log, My certificates, onboarding open, phone menu open — in Telugu and in Hindi. **0 violations on all 22 runs.**

## Onboarding
- 5 steps, shown on first visit, replayable from **Tour**; focus stays in the dialog, Esc closes, language can be chosen on step 1. It doesn't open by itself on a scanned QR link (`/verify/...`), so the result shows first.
