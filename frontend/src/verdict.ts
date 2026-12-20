import type { AuditCheck, FieldCheck, Step, Verdict, VerifyResponse } from "./api";
import type { I18n, Key } from "./i18n";
import type { Tone } from "./alerts";

/* Turns a verification result into words in the chosen language. The server
   sends codes (verdict, step key, field key) next to its English sentences;
   everything here is built from the codes, so no server English reaches the
   main screens. Free text a code can't describe falls back to the server's. */

type T = I18n["t"];

export function toneOf(v: Verdict): Tone {
  if (v === "genuine" || v === "consistent") return "ok";
  if (v === "unreadable" || v === "error") return "warn";
  return "bad";
}

const docWord = (r: Pick<VerifyResponse, "doc_type">, t: T) => t(r.doc_type === "memo" ? "doc.memo" : "doc.certificate");

/** Server English label -> field key, for step details that list labels. */
const LABEL_KEY: Record<string, string> = {
  name: "student_name", "register no": "reg_no", course: "course", marks: "marks", "date of issue": "issue_date",
  semester: "semester", sgpa: "sgpa", "grand total": "grand_total", credits: "credits", grade: "grade",
};

export function fieldName(key: string, fallback: string, t: T) {
  if (key.startsWith("subject:") || key.startsWith("row:")) return fallback;   // a subject's own name is data
  const k = `field.${key}` as Key;
  return k in FIELD_KEYS ? t(k) : fallback;
}
const FIELD_KEYS: Record<string, true> = Object.fromEntries(
  ["student_name", "reg_no", "course", "marks", "issue_date", "semester", "sgpa", "grand_total", "credits", "grade"]
    .map((k) => [`field.${k}`, true]),
);

function labelList(s: string, t: T) {
  return s.split(", ").map((l) => {
    const key = LABEL_KEY[l.trim().toLowerCase()];
    return key ? t(`field.${key}` as Key) : l;
  }).join(", ");
}

export function auditLabel(c: AuditCheck, t: T) {
  const k = `ac.${c.key}` as Key;
  const known = ["mill", "template", "wording", "blank", "issue_date", "period", "issued_early", "dob", "qr", "file", "marks"];
  return known.includes(c.key) ? t(k) : c.label;
}

export function headline(r: VerifyResponse, t: T): { title: string; body: string } {
  const doc = docWord(r, t);
  const changed = (r.fields ?? []).filter((f) => f.readable && !f.match).map((f) => fieldName(f.key, f.label, t));
  const flags = (r.audit?.checks ?? []).filter((c) => c.state === "fail").map((c) => auditLabel(c, t));
  switch (r.verdict) {
    case "genuine":
      return r.method === "link"
        ? { title: t("head.valid", { doc }), body: t("body.valid") }
        : { title: t("head.genuine", { doc }), body: t("body.genuine") };
    case "tampered":
      return { title: t("head.tampered", { doc }), body: t("body.tampered", { doc, fields: changed.join(", ") || "—" }) };
    case "revoked":
      return { title: t("head.revoked", { doc }), body: t("body.revoked", { doc }) };
    case "not_found":
      return { title: t("head.notFound"), body: t("body.notFound") };
    case "consistent":
      return { title: t(r.doc_type === "memo" ? "head.consistentMemo" : "head.consistent"), body: t("body.consistent") };
    case "inconsistent":
      return { title: t("head.inconsistent"), body: t("body.inconsistent", { flags: (flags.length ? flags : changed).join(", ") || "—" }) };
    case "unreadable":
      return r.fields ? { title: t("head.rescan"), body: t("body.rescan") } : { title: t("head.nothing"), body: t("body.nothing") };
    default:
      return { title: t("head.error"), body: t("body.error") };
  }
}

export function stampText(r: VerifyResponse, t: T) {
  switch (r.verdict) {
    case "genuine": return t(r.method === "link" ? "stamp.valid" : "stamp.genuine");
    case "tampered": return t("stamp.tampered");
    case "revoked": return t("stamp.revoked");
    case "not_found": return t("stamp.unknown");
    case "consistent": return t(r.doc_type === "memo" ? "stamp.consistent" : "stamp.noFlags");
    case "inconsistent": return t("stamp.flags");
    case "unreadable": return t(r.fields ? "stamp.rescan" : "stamp.unreadable");
    default: return t("stamp.error");
  }
}

export function stepLabel(s: Step, audited: boolean, t: T) {
  const keys = ["ocr", "id", "record", "chain", "fields"];
  if (!keys.includes(s.key)) return s.label;
  if (audited && s.key !== "ocr") return t(`step.audit.${s.key}` as Key);
  return t(`step.${s.key}` as Key);
}

const DETAIL: [RegExp, (m: RegExpExecArray, t: T) => string][] = [
  [/^(\d+) words read$/, (m, t) => t("sd.words", { n: m[1] })],
  [/^No readable text$/, (_, t) => t("sd.noText")],
  [/^QR code: (\S+)$/, (m, t) => t("sd.qr", { code: m[1] })],
  [/^Printed text: (\S+)$/, (m, t) => t("sd.printed", { code: m[1] })],
  [/^No QR code and no readable text$/, (_, t) => t("sd.noId")],
  [/^CertiGuard never issued (\S+)$/, (m, t) => t("sd.neverIssued", { code: m[1] })],
  [/^Issued by (.+) on (\d{1,2} \w{3} \d{4})$/, (m, t) => t("sd.issuedBy", { who: m[1], date: m[2] })],
  [/^The stored record no longer matches its hash$/, (_, t) => t("sd.recordChanged")],
  [/^This certificate's hash isn't on the current chain$/, (_, t) => t("sd.notOnChain")],
  [/^Revoked by the institution on (.+)$/, (m, t) => t("sd.revokedOn", { date: m[1] })],
  [/^Revoked by the institution$/, (_, t) => t("sd.revoked")],
  [/^Anchored in block (\d+)$/, (m, t) => t("sd.anchored", { n: m[1] })],
  [/^All (\d+) fields match the issued record$/, (m, t) => t("sd.allMatch", { n: m[1] })],
  [/^(\d+) of (\d+) don't match: (.+)$/, (m, t) => t("sd.someDiffer", { n: m[1], total: m[2], labels: labelList(m[3], t) })],
  [/^(\d+) of (\d+) match; couldn't read: (.+)$/, (m, t) => t("sd.someUnread", { n: m[1], total: m[2], labels: labelList(m[3], t) })],
  [/^Not needed for a QR link$/, (_, t) => t("sd.qrNotNeeded")],
  [/^That isn't a valid CertiGuard ID$/, (_, t) => t("sd.invalidId")],
  [/^QR link: (\S+)$/, (m, t) => t("sd.qrLink", { code: m[1] })],
  [/^Upload the (certificate|marks memo) to compare its printed details$/,
    (m, t) => t("sd.uploadToCompare", { doc: t(m[1] === "marks memo" ? "doc.memo" : "doc.certificate") })],
];

export function stepDetail(detail: string, t: T) {
  for (const [re, fn] of DETAIL) {
    const m = re.exec(detail);
    if (m) return fn(m, t);
  }
  return detail;
}

const PART: Record<string, string> = { Credits: "credits", Marks: "marks", Grade: "grade" };
const parts = (s: string, t: T) =>
  s.split(" and ").map((p) => (PART[p] ? t(`field.${PART[p]}` as Key) : p)).join(t("ft.and"));

export function noteText(f: FieldCheck, t: T) {
  const n = f.note;
  if (!n) return f.readable ? t("ft.differs") : t("ft.unread");
  let m = /^(.+) doesn't match$/.exec(n);
  if (m) return t("ft.partsDiffer", { parts: parts(m[1], t) });
  m = /^(.+) couldn't be read$/.exec(n);
  if (m && m[1] !== "Row") return t("ft.partsUnread", { parts: parts(m[1], t) });
  if (n === "Row couldn't be read") return t("ft.rowUnread");
  return n;
}

/** Memo rows are read back as "Credits 4 · Marks 78 · Grade A (8 GP)"; the words are translated, the values kept. */
export function readText(read: string, t: T) {
  return read.replace(/\b(Credits|Marks|Grade)\b/g, (w) => t(`field.${PART[w]}` as Key));
}
