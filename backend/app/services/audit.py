"""Audit for documents without a CertiGuard ID.

Most certificates and memos people upload were never issued through
CertiGuard (a course certificate, an internship letter, a board's marks
memo), so there is no issued record to compare them with. Instead the
document is audited on its own:

  * what it says, as read: title, issuer, holder, its own IDs, dates
  * its QR code: where the issuer's verification link points, and whether that
    site is the issuer named on the document
  * red-flag wording: degree-mill sales lines, template placeholders, SAMPLE
  * dates: an issue date in the future, a period whose stated length doesn't
    match its dates, a date of birth whose figures and words disagree
  * a marks table: figures vs words vs totals (memo_selfcheck)
  * the file itself: which software made it, and whether a PDF was saved again
    long after its printed date of issue

The result is "red flags" or "no red flags", never "genuine": only the issuer
can confirm a document it issued. The server never opens the QR link (that
would let any upload make it fetch any URL); the link is shown for the person
to open, and only http(s) links are shown at all.
"""
import re
import urllib.parse
from datetime import date, datetime

from app.services import memo_selfcheck

# ---------------------------------------------------------------------------
# Small helpers

MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8,
          "sep": 9, "oct": 10, "nov": 11, "dec": 12}
_MONTH = (r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
          r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)")
_D_NUM = re.compile(r"\b(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*((?:19|20)\d{2})\b")
_D_DMY = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?" + _MONTH + r"\.?,?\s*((?:19|20)\d{2})\b", re.I)
_D_MDY = re.compile(r"\b" + _MONTH + r"\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*((?:19|20)\d{2})\b", re.I)


def _mk(y, m, d):
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


def find_dates(s):
    """Full dates in a piece of text, in reading order. Numeric dates are read
    day first (as Indian documents print them) unless that's impossible."""
    found = []
    for m in _D_NUM.finditer(s):
        a, b, y = int(m.group(1)), int(m.group(2)), m.group(3)
        d = _mk(y, b, a) if b <= 12 else _mk(y, a, b)
        if d:
            found.append((m.start(), d))
    for m in _D_DMY.finditer(s):
        d = _mk(m.group(3), MONTHS[m.group(2)[:3].lower()], m.group(1))
        if d:
            found.append((m.start(), d))
    for m in _D_MDY.finditer(s):
        d = _mk(m.group(3), MONTHS[m.group(1)[:3].lower()], m.group(2))
        if d:
            found.append((m.start(), d))
    return [d for _, d in sorted(found, key=lambda t: t[0])]


def _fmt(d):
    return f"{d.day} {d.strftime('%b %Y')}"


def _squash(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _clean_line(s):
    """Drop the stray 1-2 character fragments OCR leaves at the edges of a line."""
    def junk(t):
        return (bool(re.search(r"[^\x20-\x7e]", t))
                or (len(re.sub(r"[^A-Za-z]", "", t)) <= 2 and not re.search(r"\d{3}", t)))
    toks = s.split()
    while toks and junk(toks[0]):
        toks.pop(0)
    while toks and junk(toks[-1]):
        toks.pop()
    return " ".join(toks).strip(" |:;,.-")


def _check(key, label, state, detail):
    """state: pass | warn | fail | info"""
    return {"key": key, "label": label, "state": state, "detail": detail}


# ---------------------------------------------------------------------------
# What the document says

_TITLE_RE = re.compile(r"certificate|marks statement|memorandum of marks|grade sheet|mark ?sheet|"
                       r"transcript|diploma|provisional", re.I)
_ORG_RE = re.compile(r"universit|board|council|institut|college|school|academy|industries|limited|\bltd\b|"
                     r"\bpvt\b|private|corporation|company|foundation|society|ministry|department|"
                     r"education", re.I)
_HOLDER_AFTER = re.compile(r"(?:certif(?:y|ied)\s+that|awarded\s+to|presented\s+to|conferred\s+(?:up)?on)\s*[:,]?\s*(.*)",
                           re.I)
_HOLDER_BEFORE = re.compile(r"^\s*(?:has|having)\s+(?:successfully\s+)?(?:completed|passed|participated|"
                            r"been\s+awarded|been\s+admitted|attended|secured)", re.I)
_HONORIFIC = re.compile(r"^(?:Mr|Ms|Mrs|Miss|Dr|Shri|Smt|Sri|Kum|Master)\.?\s+", re.I)
_NAME_STOP = re.compile(r"\s*(?:,|\(|\bson\b|\bdaughter\b|\bs/o\b|\bd/o\b|\bbearing\b|\bhas\b|\bhaving\b|"
                        r"\bwho\b|\ba\s+student\b|\bstudying\b|\bpursuing\b|\bof\s+class\b).*$", re.I)

_ID_RE = re.compile(
    r"\b(?P<label>certificate|cert|credential|regn|registration|reg|roll|rol|enrol+ment|enrol+|serial|sl|"
    r"admission|hall\s*ticket|student\s*id|document)\s*\.?\s*(?:(?:no|number|num|id|code)\b\s*\.?\s*[:.,;\-]?|[:;])\s*"
    r"(?P<val>[A-Z0-9][A-Z0-9/\-]{3,}(?:\s\d{3,}\b)?)", re.I)
_ID_NAMES = {"certificate": "Certificate No.", "cert": "Certificate No.", "credential": "Credential ID",
             "regn": "Registration No.", "registration": "Registration No.", "reg": "Registration No.",
             "roll": "Roll No.", "rol": "Roll No.", "serial": "Serial No.", "sl": "Serial No.",
             "admission": "Admission No.", "student id": "Student ID", "document": "Document No."}


def _name_like(s):
    s = _HONORIFIC.sub("", s.strip())
    s = _NAME_STOP.sub("", s).strip(" .:-")
    words = s.split()
    if not 1 < len(words) <= 6 or any(re.search(r"\d", w) for w in words):
        return None
    if not all(re.fullmatch(r"[A-Za-z][A-Za-z.'\-]*", w) for w in words):
        return None
    return s


def read_facts(lines, qr_url):
    """Best-effort reading of what the document says. Returns (facts dict, ids list)."""
    facts = {}
    for ln in lines:
        c = _clean_line(ln)
        if _TITLE_RE.search(c) and not re.search(r"\d|certif(?:y|ied)\s+that", c, re.I) and 1 < len(c.split()) <= 7:
            facts["title"] = c
            break
    for ln in lines:
        m = re.match(r"^\s*for\s+(.{4,70})$", _clean_line(ln), re.I)
        if m and _ORG_RE.search(m.group(1)):
            facts["issuer"] = m.group(1).strip(" .")
            break
    if "issuer" not in facts:
        for ln in lines[:max(4, int(len(lines) * 0.4))]:
            c = _clean_line(ln)
            if _ORG_RE.search(c) and not re.search(r"certif|\d", c, re.I) and 2 <= len(c.split()) <= 8:
                facts["issuer"] = c
                break
    for i, ln in enumerate(lines):
        m = _HOLDER_AFTER.search(ln)
        if m:
            name = _name_like(_clean_line(m.group(1))) or (
                _name_like(_clean_line(lines[i + 1])) if i + 1 < len(lines) else None)
            if name:
                facts["holder"] = name
                break
        if _HOLDER_BEFORE.search(ln) and i > 0:
            name = _name_like(_clean_line(lines[i - 1]))
            if name:
                facts["holder"] = name
                if i + 1 < len(lines) and len(lines[i + 1].split()) <= 8 and re.search(r"completed\s*$|degree\s+of\s*$",
                                                                                     ln, re.I):
                    facts["course"] = _clean_line(lines[i + 1])
                break
    ids, seen = [], set()
    for ln in lines:
        for m in _ID_RE.finditer(ln):
            val = m.group("val").strip("-/")
            if " " in val and not re.search(r"[-/]\d+ \d+$", val):
                val = val.split()[0]
            val = val.replace(" ", "")
            if not re.search(r"\d", val) or val in seen:
                continue
            seen.add(val)
            label = re.sub(r"\s+", " ", m.group("label").lower())
            label = "enrolment" if label.startswith("enrol") else label
            name = _ID_NAMES.get(label, "Enrolment No." if label == "enrolment" else "ID")
            if any(i["label"] == name for i in ids):
                continue                  # the first (sharpest) read of each kind of ID wins
            ids.append({"label": name, "value": val})
    if qr_url:
        for k, vals in urllib.parse.parse_qs(urllib.parse.urlparse(qr_url).query).items():
            for v in vals:
                if re.search(r"\d", v) and v not in seen:
                    seen.add(v)
                    ids.append({"label": "ID in the QR link", "value": v})
    return facts, ids


# ---------------------------------------------------------------------------
# Checks

_MILL = ["life experience", "no exams required", "no exam required", "no exams", "without exams",
         "no attendance", "no classes required", "degree in days", "order today", "order now", "buy now",
         "money back", "money-back", "get your degree", "instant degree", "guaranteed degree"]
_TEMPLATE = ["your name here", "[your name", "name here]", "add your text", "insert logo", "insert name",
             "insert text", "lorem ipsum", "editable certificate", "certificate template",
             "free template", "template download", "sample certificate", "specimen copy"]
_SHORTENERS = {"bit.ly", "tinyurl.com", "goo.gl", "t.co", "cutt.ly", "rb.gy", "is.gd", "ow.ly", "shorturl.at",
               "tiny.cc", "rebrand.ly", "s.id", "v.gd", "buff.ly"}
_SLD = {"co", "ac", "gov", "edu", "org", "net", "nic", "res", "com", "gen", "ind"}
_EDITORS = ["photoshop", "gimp", "ilovepdf", "smallpdf", "sejda", "pdfescape", "pdffiller", "pdf candy",
            "pdfcandy", "soda pdf", "pdf-xchange editor", "pdfelement", "foxit pdf editor", "foxit phantompdf",
            "nitro pro", "paint.net", "picsart", "snapseed", "pixlr", "photopea", "docfly", "pdf24"]


_EDITOR_NAMES = {"gimp": "GIMP", "ilovepdf": "iLovePDF", "pdf24": "PDF24", "pdfescape": "PDFescape",
                 "pdffiller": "pdfFiller", "pdfelement": "PDFelement", "pdfcandy": "PDF Candy",
                 "paint.net": "Paint.NET", "pdf-xchange editor": "PDF-XChange Editor", "picsart": "PicsArt"}


def _editor_name(e):
    return _EDITOR_NAMES.get(e, e.title())


def check_wording(text):
    low = re.sub(r"\s+", " ", text.lower())
    checks = []
    mill = [p for p in _MILL if p in low]
    if mill:
        checks.append(_check("mill", "Degree-mill wording", "fail",
                             "It says " + ", ".join(f"\u201c{p}\u201d" for p in mill[:3])
                             + ": real institutions don't print sales lines on a certificate."))
    tpl = [p for p in _TEMPLATE if p in low]
    watermark = any(re.fullmatch(r"\W*(sample|specimen)\W*", ln.strip(), re.I) for ln in text.splitlines())
    if tpl or watermark:
        what = ", ".join(f"\u201c{p}\u201d" for p in tpl[:3]) + (" and a SAMPLE watermark" if watermark else "")
        checks.append(_check("template", "Template text", "fail",
                             f"It still has template text: {what.strip(', ').removeprefix('and ')}. "
                             "It's an unfilled template, not an issued certificate."))
    if not checks:
        checks.append(_check("wording", "Red-flag wording", "pass",
                             "No degree-mill sales lines, template placeholders or SAMPLE watermark."))
    blank = []
    for ln in text.splitlines():
        m = re.fullmatch(r"\W*(name|designation|signature|place|date)\s*[:;.]?(?:\s*(?:[_\-\u2014\u2013.]+|\b[a-z]\b))*\W*",
                         ln.strip(), re.I)
        if m:
            blank.append(m.group(1).title())
    if blank:
        checks.append(_check("blank", "Blank fields", "warn",
                             f"Left empty on the document: {', '.join(dict.fromkeys(blank))}. "
                             "An official certificate normally names who signed it."))
    return checks


_ISSUE_LABEL = re.compile(r"date\s*of\s*issue|issued\s*on|issue\s*date|\bdated\b|^\W*date\s*[:;.]|"
                          r"given\s+under.*\bon\b|awarded\s+on|date\s+of\s+award", re.I)


def issue_date(lines):
    for i, ln in enumerate(lines):
        if not _ISSUE_LABEL.search(ln):
            continue
        for j in (i, i - 1, i + 1):
            if 0 <= j < len(lines):
                ds = find_dates(lines[j])
                if ds:
                    return ds[-1]
    return None


_PERIOD = re.compile(r"(?:period|duration)\s+of\s+(?P<n>\d{1,3}|[a-z]+(?:[\s-][a-z]+)?)\s*"
                     r"(?P<u>days?|weeks?|months?|years?)|\bfor\s+(?P<n2>\d{1,3})\s*(?P<u2>days?|weeks?|months?)\b",
                     re.I)


def _stated_length(text):
    m = _PERIOD.search(text)
    if not m:
        return None
    n, unit = (m.group("n"), m.group("u")) if m.group("n") else (m.group("n2"), m.group("u2"))
    if n.isdigit():
        value = int(n)
    else:
        words = [w for t in re.split(r"[\s-]+", n) for w in (memo_selfcheck.split_number_words(t) or [None])]
        value = memo_selfcheck.words_value(words) if None not in words else None
    if not value:
        return None
    return value, unit.lower().rstrip("s"), m.group(0)


def _range(text):
    m = re.search(r"\bfrom\b(.{0,40}?)\b(?:to|till|until|upto|up to)\b(.{0,30})", text, re.I)
    if not m:
        return None
    a, b = find_dates(m.group(1)), find_dates(m.group(2))
    return (a[0], b[0]) if a and b else None


def check_dates(lines, today=None):
    today = today or date.today()
    text = " ".join(lines)
    checks, info = [], {}
    issued = issue_date(lines)
    if issued:
        info["issued"] = issued
        if issued > today:
            checks.append(_check("issue_date", "Date of issue", "fail",
                                 f"Dated {_fmt(issued)}, which is in the future."))
        else:
            checks.append(_check("issue_date", "Date of issue", "pass",
                                 f"{_fmt(issued)}: a real date, not in the future."))
    rng = _range(text)
    if rng:
        start, end = rng
        info["period"] = (start, end)
        if end < start:
            checks.append(_check("period", "Period", "fail",
                                 f"It ends ({_fmt(end)}) before it starts ({_fmt(start)})."))
        else:
            stated = _stated_length(text)
            days = (end - start).days
            if stated:
                n, unit, said = stated
                if unit == "day":
                    ok, actual = n in (days, days + 1), f"{days + 1} days counting both ends"
                elif unit == "week":
                    ok, actual = abs(n * 7 - (days + 1)) <= 3, f"{(days + 1) / 7:.1f} weeks"
                elif unit == "month":
                    months = (end.year - start.year) * 12 + end.month - start.month + (end.day - start.day) / 30
                    ok, actual = abs(n - months) <= 0.5, f"{months:.1f} months"
                else:
                    ok, actual = abs(n - days / 365.25) <= 0.1, f"{days / 365.25:.1f} years"
                state = "pass" if ok else "fail"
                detail = (f"\u201c{said.strip()}\u201d matches {_fmt(start)} to {_fmt(end)} ({actual})." if ok else
                          f"It says \u201c{said.strip()}\u201d, but {_fmt(start)} to {_fmt(end)} is {actual}.")
                checks.append(_check("period", "Period", state, detail))
            else:
                checks.append(_check("period", "Period", "pass", f"{_fmt(start)} to {_fmt(end)}: in order."))
            if issued and issued < end:
                checks.append(_check("issued_early", "Issued before the period ended", "warn",
                                     f"Dated {_fmt(issued)}, before the period it describes ended ({_fmt(end)})."))
    dob = _dob_check(lines)
    if dob:
        checks.append(dob)
    return checks, info


def _dob_check(lines):
    """A date of birth printed in figures and in words ("11/02/2007 ... ONE ONE
    FEBRUARY TWO ZERO ZERO SEVEN") must say the same thing."""
    for ln in lines:
        if not re.search(r"birth", ln, re.I):
            continue
        m = _D_NUM.search(ln)
        if not m:
            return None
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        rest = ln[m.end():].upper().split()
        mi = next((i for i, t in enumerate(rest) if t[:3].lower() in MONTHS and len(t) >= 3
                   and re.fullmatch(r"[A-Z]+", t)), None)
        if mi is None:
            return None

        def val(toks):
            words = [w for t in toks for w in (memo_selfcheck.split_number_words(t) or [])]
            return memo_selfcheck.words_value(words) if words else None
        wd, wy, wm = val(rest[:mi]), val(rest[mi + 1:mi + 6]), MONTHS[rest[mi][:3].lower()]
        if wd is None or wy is None:
            return None
        if (wd, wm, wy) == (d, mo, y):
            return _check("dob", "Date of birth", "pass",
                          f"{m.group(0)} matches the words ({' '.join(rest[:mi + 1])} ...).")
        return _check("dob", "Date of birth", "fail",
                      f"In figures {m.group(0)}, but the words say {wd} {rest[mi].title()} {wy}.")
    return None


def _main_label(host):
    parts = host.lower().split(".")
    if len(parts) >= 3 and parts[-2] in _SLD:
        return parts[-3]
    return parts[-2] if len(parts) >= 2 else parts[0]


def _printed_part(label, squashed):
    """The longest part of the site's name that appears on the document, if it
    covers most of the name (at least 60%, and 5 letters)."""
    need = max(5, -(-len(label) * 3 // 5))
    for n in range(len(label), need - 1, -1):
        for i in range(len(label) - n + 1):
            if label[i:i + n] in squashed:
                return label[i:i + n]
    return None


def check_qr(raw, text):
    """Returns (check, verify_url or None)."""
    if not raw:
        return _check("qr", "QR code", "info", "No readable QR code, so there's no issuer link to check."), None
    url = urllib.parse.urlparse(raw.strip())
    if url.scheme.lower() in ("http", "https") and url.hostname:
        host = url.hostname.lower().removeprefix("www.")
        label = _main_label(host)
        safe = raw.strip()
        plain = "" if url.scheme.lower() == "https" else " It isn't a secure (https) link."
        if host in _SHORTENERS:
            return _check("qr", "QR code", "warn",
                          f"The QR is a shortened link ({host}) that hides where it goes. Real issuers "
                          f"link to their own site.{plain}"), safe
        squashed = _squash(text)
        if len(label) >= 4 and _squash(label) in squashed:
            return _check("qr", "QR code", "pass" if not plain else "warn",
                          f"It links to {host}, and that name is printed on the document. Open the link "
                          f"to confirm the certificate on the issuer's own site.{plain}"), safe
        printed = _printed_part(_squash(label), squashed)
        if printed:
            # Only part of the name (a look-alike site would match too), so a note, not a pass.
            return _check("qr", "QR code", "warn" if plain else "info",
                          f"It links to {host}. Part of that name (\u201c{printed}\u201d) is printed on the "
                          f"document; make sure {host} is the issuer's own website, then open the link to "
                          f"confirm the certificate there.{plain}"), safe
        return _check("qr", "QR code", "warn",
                      f"It links to {host}, a name that isn't printed on the document. Make sure that's the "
                      f"issuer's real website before trusting what it shows.{plain}"), safe
    if url.scheme and url.scheme.lower() not in ("http", "https") and ":" in raw[:12]:
        return _check("qr", "QR code", "warn",
                      f"The QR holds a \u201c{url.scheme}:\u201d link, not a normal web address."), None
    nums = re.findall(r"\d{5,}", raw)
    printed = [n for n in nums if n in re.sub(r"\D", " ", text).split()]
    if printed:
        return _check("qr", "QR code", "pass", f"The QR data matches the printed number {printed[0]}."), None
    return _check("qr", "QR code", "info", "The QR holds data that isn't printed on the document "
                                           "(it may be encoded for the issuer's own app)."), None


def _pdf_date(s):
    m = re.match(r"D?:?(\d{4})(\d{2})(\d{2})", s or "")
    return _mk(*m.groups()) if m else None


def check_file(file_path, issued):
    """What the file itself records about how it was made."""
    path = str(file_path)
    facts = {}
    if path.lower().endswith(".pdf"):
        import pypdfium2 as pdfium
        try:
            pdf = pdfium.PdfDocument(path)
            meta = pdf.get_metadata_dict()
            pdf.close()
        except Exception:
            return _check("file", "File history", "info", "The PDF's details couldn't be read."), facts
        with open(path, "rb") as f:
            raw = f.read()
        tools = "; ".join(v for v in (meta.get("Creator"), meta.get("Producer")) if v)
        if tools:
            facts["made_with"] = tools
        created, modified = _pdf_date(meta.get("CreationDate")), _pdf_date(meta.get("ModDate"))
        editor = next((e for e in _EDITORS if e in tools.lower()), None)
        notes = []
        state = "info"
        if editor:
            state = "warn"
            notes.append(f"It was last saved with {_editor_name(editor)}, a tool used to edit PDFs.")
        saves = raw.count(b"%%EOF") - (1 if b"/Linearized" in raw[:2048] else 0)   # web-optimised PDFs have 2
        if saves > 1 and b"/Sig" not in raw:
            state = "warn"
            notes.append("It was changed and saved again after it was first made.")
        if b"/Sig" in raw:
            notes.append("It carries a digital signature: open it in a PDF reader to validate it.")
        if modified and issued:
            gap = (modified - issued).days
            if abs(gap) <= 1:
                state = "pass" if state == "info" else state
                notes.insert(0, f"The PDF was last saved on {_fmt(modified)}, its printed date of issue.")
            elif gap > 1:
                state = "warn"
                notes.insert(0, f"The PDF was saved again on {_fmt(modified)}, {gap} days after its printed "
                                f"date of issue ({_fmt(issued)}). That can be an edit.")
            else:
                notes.insert(0, f"The PDF was last saved on {_fmt(modified)}, before its printed date of issue.")
        elif modified:
            notes.insert(0, f"Created {_fmt(created) if created else 'on an unknown date'}, last saved "
                            f"{_fmt(modified)}.")
        if tools and not editor:
            notes.append(f"Made with {tools}.")
        return _check("file", "File history", state, " ".join(notes) or "No file details recorded."), facts
    # Images: the editing software, if the file records any.
    # Only the metadata is searched (EXIF Software, XMP, PNG text), never the
    # pixel data, where a short name like "gimp" could turn up by chance.
    try:
        from PIL import Image
        with Image.open(path) as im:
            software = str(im.getexif().get(0x0131, "") or "")
            meta = " ".join(str(im.info.get(k, "")) for k in ("xmp", "XML:com.adobe.xmp", "Software",
                                                               "comment", "Comment"))
    except Exception:
        return _check("file", "File history", "info", "The image's details couldn't be read."), facts
    found_in = (software + " " + meta).lower()
    editor = next((e for e in _EDITORS if e in found_in), None)
    if editor:
        return _check("file", "File history", "warn",
                      f"The image was saved with {_editor_name(editor)}, an image editor."), facts
    if software:
        return _check("file", "File history", "info", f"Saved by {software}; no editing software recorded."), facts
    return _check("file", "File history", "info",
                  "No editing software recorded in the file (phone photos and WhatsApp images carry none)."), facts


def check_marks(fields):
    changed = [f for f in fields if f["readable"] and not f["match"]]
    unread = [f for f in fields if not f["readable"]]
    n = len(fields)
    if changed:
        return _check("marks", "Marks", "fail",
                      f"{len(changed)} of {n} rows contradict themselves: "
                      + ", ".join(f["label"] for f in changed) + ". See the table below.")
    if unread or not memo_selfcheck.enough(fields):
        return _check("marks", "Marks", "warn",
                      f"{n - len(unread)} of {n} rows agree; couldn't read "
                      + (", ".join(f["label"] for f in unread) or "enough rows") + ".")
    return _check("marks", "Marks", "pass",
                  f"All {n} rows agree: marks in figures match the words and the totals add up.")


def ai_hint(text):
    try:
        from app.services.fraud_model import predict_certificate
        _, p = predict_certificate(text)
    except Exception:
        return None
    if p >= 0.5:
        return _check("ai", "Text style (AI hint)", "info",
                      f"The wording looks {round(p * 100)}% like a real certificate. A hint only: it never "
                      f"decides the result.")
    return _check("ai", "Text style (AI hint)", "warn" if p < 0.2 else "info",
                  f"The wording looks {round((1 - p) * 100)}% like a fake or template. A hint only: it never "
                  f"decides the result.")


# ---------------------------------------------------------------------------

def pdf_text(file_path):
    """The text layer of a born-digital PDF (exact, unlike OCR), or ''."""
    if not str(file_path).lower().endswith(".pdf"):
        return ""
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(str(file_path))
        try:
            return pdf[0].get_textpage().get_text_range()
        finally:
            pdf.close()
    except Exception:
        return ""


def run(file_path, texts, raw_qr, memo_fields=None, today=None):
    """Audit a document. `texts` are its OCR reads, best first (the sharper
    high-resolution scan, then the plain pass). Returns a dict: checks, facts,
    verify_url, red_flags, unread_marks (a marks table couldn't be fully read)."""
    layer = pdf_text(file_path)
    ocr_text = "\n".join(t for t in texts if t)
    lines = [ln for ln in ocr_text.splitlines() if ln.strip()]
    all_text = ocr_text + "\n" + layer
    qr_url = raw_qr.strip() if raw_qr and re.match(r"https?://", raw_qr.strip(), re.I) else None

    facts, ids = read_facts(lines, qr_url)
    checks = []
    qr_check, verify_url = check_qr(raw_qr, all_text)
    checks.append(qr_check)
    checks += check_wording(all_text)
    date_checks, dinfo = check_dates(lines, today)
    checks += date_checks
    if memo_fields:
        checks.append(check_marks(memo_fields))
    file_check, ffacts = check_file(file_path, dinfo.get("issued"))
    checks.append(file_check)
    if not memo_fields:
        hint = ai_hint(all_text)
        if hint:
            checks.append(hint)

    shown = []
    for key, label in (("title", "Document"), ("issuer", "Issued by"), ("holder", "Issued to"),
                       ("course", "For")):
        if facts.get(key):
            shown.append({"label": label, "value": facts[key], "link": None})
    if dinfo.get("issued"):
        shown.append({"label": "Date of issue", "value": _fmt(dinfo["issued"]), "link": None})
    if dinfo.get("period"):
        a, b = dinfo["period"]
        shown.append({"label": "Period", "value": f"{_fmt(a)} to {_fmt(b)}", "link": None})
    for i in ids[:5]:
        shown.append({"label": i["label"], "value": i["value"], "link": None})
    if verify_url:
        host = urllib.parse.urlparse(verify_url).hostname or verify_url
        shown.append({"label": "Issuer's verification link", "value": host.removeprefix("www."),
                      "link": verify_url})
    if ffacts.get("made_with"):
        shown.append({"label": "File made with", "value": ffacts["made_with"], "link": None})

    order = {"fail": 0, "warn": 1, "pass": 2, "info": 3}
    checks.sort(key=lambda c: order[c["state"]])
    return {"checks": checks, "facts": shown, "verify_url": verify_url,
            "red_flags": [c for c in checks if c["state"] == "fail"],
            "unread_marks": bool(memo_fields) and any(not f["readable"] for f in memo_fields)}
