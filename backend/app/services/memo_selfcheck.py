"""Consistency check for marks memos that weren't issued through CertiGuard.

A board's marks statement (CBSE, a state SSC board...) has no CertiGuard ID,
so there is no issued record to compare it with and nothing can prove it is
real. What can be checked is whether the memo contradicts itself, which is
what a careless edit leaves behind:

  * each subject's marks in figures against the same marks in words
    ("071" / "SEVENTY ONE", "94" / "NINE FOUR")
  * theory + practical = total, when the memo prints both parts
  * the grand total against the sum of the subjects, and against its words

A value is only called a contradiction after its cell has been cropped and
read again on its own: a misread digit looks exactly like an edit, and a
misread must never be reported as one. Anything that can't be read cleanly
is reported as "couldn't check", never as a contradiction.

A memo that passes is "consistent", not "genuine": a fully retyped forgery
whose numbers agree will pass.
"""
import re
from concurrent.futures import ThreadPoolExecutor

MEMO_WIDTH = 2000          # these photos read best at about this width
MIN_ROWS = 2               # fewer checkable rows than this: not enough to say anything
SUBJECT_MAX = 100          # marks per subject on the boards this targets

UNITS = {"ZERO": 0, "ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5, "SIX": 6,
         "SEVEN": 7, "EIGHT": 8, "NINE": 9, "TEN": 10, "ELEVEN": 11, "TWELVE": 12,
         "THIRTEEN": 13, "FOURTEEN": 14, "FIFTEEN": 15, "SIXTEEN": 16, "SEVENTEEN": 17,
         "EIGHTEEN": 18, "NINETEEN": 19}
TENS = {"TWENTY": 20, "THIRTY": 30, "FORTY": 40, "FIFTY": 50, "SIXTY": 60, "SEVENTY": 70,
        "EIGHTY": 80, "NINETY": 90}
SCALES = {"HUNDRED": 100, "THOUSAND": 1000}
VOCAB = {**UNITS, **TENS, **SCALES}
_BY_LENGTH = sorted(VOCAB, key=len, reverse=True)

# Lines with number words that aren't marks (date of birth, roll number in words).
_SKIP_LINE = re.compile(r"BIRTH|D\.?O\.?B|JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|"
                        r"SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER|ROLL", re.I)
_MEMO_HINT = re.compile(r"MARKS|SUBJECT|TOTAL", re.I)
_FAST = "-c tessedit_do_invert=0"   # skip Tesseract's inverted-text retry: slow on noisy photos
_PUNCT = "|()[]{}.,:;!'\"=-_~`«»“”‘’"


def split_number_words(token):
    """'SIXSEVEN' -> ['SIX', 'SEVEN']; None if the token isn't made of number words."""
    s = re.sub(r"[^A-Z]", "", token.upper())
    if not s:
        return None
    best = {0: []}
    for i in range(len(s)):
        if i not in best:
            continue
        for w in _BY_LENGTH:
            if s.startswith(w, i) and i + len(w) not in best:
                best[i + len(w)] = best[i] + [w]
    return best.get(len(s))


def words_value(words):
    """['SEVENTY', 'ONE'] -> 71; ['NINE', 'FOUR'] -> 94 (digit by digit, as some
    boards print it); ['FOUR', 'SIX', 'FOUR'] -> 464. None if it doesn't parse."""
    if not words:
        return None
    if len(words) > 1 and all(w in UNITS and UNITS[w] < 10 for w in words):
        return int("".join(str(UNITS[w]) for w in words))
    total, cur, last = 0, 0, None
    for w in words:
        if w in UNITS:
            if last in UNITS:            # "ONE TWO" isn't a cardinal number
                return None
            cur += UNITS[w]
        elif w in TENS:
            if last in UNITS or last in TENS:
                return None
            cur += TENS[w]
        elif w == "HUNDRED":
            cur = max(cur, 1) * 100
        else:                            # THOUSAND
            total, cur = total + max(cur, 1) * 1000, 0
        last = w
    return total + cur


def _strip(tok):
    return tok.strip(_PUNCT + " ")


def _is_label_word(tok):
    t = re.sub(r"[^A-Za-z]", "", tok)
    return len(t) >= 4 and split_number_words(t) is None


class Cell:
    """One figure on the memo: its value, whether it was read cleanly, and its box."""

    def __init__(self, text, box):
        self.text, self.box = text, box
        self.value = int(text) if re.fullmatch(r"\d{1,4}", text) else None
        self.clean = self.value is not None

    def show(self):
        return self.text if self.clean else "?"


class Row:
    def __init__(self, label, cells, words, words_text):
        self.label, self.cells, self.words, self.words_text = label, cells, words, words_text
        self.is_grand = "TOTAL" in label.upper().replace(" ", "") and "GRAND" in label.upper()

    @property
    def total(self):
        return self.cells[-1] if self.cells else None


def _lines(data):
    lines, order = {}, []
    for i, word in enumerate(data["text"]):
        if not word.strip():
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        if key not in lines:
            lines[key] = []
            order.append(key)
        box = (data["left"][i], data["top"][i], data["width"][i], data["height"][i])
        lines[key].append((word, box))
    return [lines[k] for k in order]


def _parse_line(tokens):
    """A marks row: label words, then figures, then the same marks in words
    (anything after the words, like a grade, is ignored)."""
    text = " ".join(t for t, _ in tokens)
    if _SKIP_LINE.search(text):
        return None
    # The last run of number words in the line.
    run_end = run_start = None
    for i in range(len(tokens) - 1, -1, -1):
        is_num = len(_strip(tokens[i][0])) >= 3 and split_number_words(_strip(tokens[i][0])) is not None
        if is_num and run_end is None:
            run_end = run_start = i
        elif is_num and run_start == i + 1:
            run_start = i
        elif run_end is not None:
            break
    if run_end is None:
        return None
    words = [w for t, _ in tokens[run_start:run_end + 1] for w in split_number_words(_strip(t))]
    words_text = " ".join(words)
    before = tokens[:run_start]
    label_end = max((i for i, (t, _) in enumerate(before) if _is_label_word(t)), default=None)
    if label_end is None:
        return None
    label = " ".join(_strip(t) for t, _ in before[:label_end + 1] if _is_label_word(t))
    cells = []
    for t, box in before[label_end + 1:]:
        s = _strip(t)
        if s and len(s) <= 4:
            cells.append(Cell(s, box))
    if not cells or len(cells) > 3:
        return None
    return Row(label, cells, words, words_text)


def looks_like_memo(text):
    return len(_MEMO_HINT.findall(text)) >= 2


def scan(image):
    """Prepare and OCR a memo photo. Returns (text, rows, ctx) where ctx holds
    what the cell re-reads need."""
    import cv2
    import pytesseract
    from PIL import Image as PILImage
    from app.services.ocr import OCRError, binarize, deskew

    h, w = image.shape[:2]
    f = MEMO_WIDTH / w
    if abs(f - 1) > 0.02:
        image = cv2.resize(image, None, fx=f, fy=f,
                           interpolation=cv2.INTER_CUBIC if f > 1 else cv2.INTER_AREA)
    prepared = deskew(image)
    thresh = binarize(prepared)
    try:
        data = pytesseract.image_to_data(PILImage.fromarray(thresh), config=f"--psm 6 {_FAST}",
                                         output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractNotFoundError as e:
        raise OCRError("Tesseract OCR is not installed or not found.") from e
    lines = _lines(data)
    text = "\n".join(" ".join(t for t, _ in line) for line in lines)
    rows = [r for r in (_parse_line(line) for line in lines) if r is not None]
    return text, rows, (prepared, thresh)


def _read_cell(ctx, box):
    """Read one figure on its own, two ways (the page's threshold, and a fresh
    threshold of just that cell). Returns both reads."""
    import cv2
    import pytesseract
    from PIL import Image as PILImage

    prepared, thresh = ctx
    x, y, w, h = box
    pad = max(4, h // 3)
    y0, y1, x0, x1 = max(y - pad, 0), y + h + pad, max(x - pad, 0), x + w + pad
    gray = cv2.cvtColor(prepared[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    if gray.size == 0:
        return None
    _, own = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    def read(img):
        big = cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        big = cv2.copyMakeBorder(big, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
        return pytesseract.image_to_string(
            PILImage.fromarray(big), config=f"--psm 7 {_FAST} -c tessedit_char_whitelist=0123456789").strip()

    with ThreadPoolExecutor(max_workers=2) as pool:
        reads = list(pool.map(read, (thresh[y0:y1, x0:x1], own)))
    return [r for r in reads if re.fullmatch(r"\d{1,4}", r)]


def _problems(row, limit):
    """Contradictions among the clean values of a row (empty list = consistent)."""
    out = []
    t = row.total
    wv = words_value(row.words)
    if t.clean and wv is not None and t.value != wv:
        out.append(f"{t.text} in figures but {row.words_text} ({wv}) in words")
    if len(row.cells) == 3 and all(c.clean for c in row.cells):
        a, b = row.cells[0].value, row.cells[1].value
        if a + b != t.value:
            out.append(f"{row.cells[0].text} + {row.cells[1].text} = {a + b}, but the total is {t.text}")
    if t.clean and limit and t.value > limit:
        out.append(f"{t.text} is more than the maximum of {limit}")
    return out


def _complete(row):
    return all(c.clean for c in row.cells) and words_value(row.words) is not None


def _settle(row, ctx, limit):
    """Re-read the row's figures on their own whenever the block read is
    unclean or contradicts itself; keep a figure only when two of its three reads agree.
    First only the unclear cells; if the row then contradicts itself, every
    cell gets a second look before anything is called a contradiction."""
    if limit:                            # a part or total above the maximum is a misread
        for c in row.cells:
            if c.clean and c.value > limit:
                c.clean = False
    seen = set()
    for _ in range(2):
        if _complete(row) and not _problems(row, limit):
            return
        disputed = bool(_problems(row, limit))
        todo = [i for i, c in enumerate(row.cells) if not ((c.clean and not disputed) or i in seen)]
        seen.update(todo)
        with ThreadPoolExecutor(max_workers=len(todo) or 1) as pool:
            reads = dict(zip(todo, pool.map(lambda i: _read_cell(ctx, row.cells[i].box), todo)))
        for i in todo:
            c = row.cells[i]
            # Two of three reads (the block read and the two re-reads) must agree.
            votes = reads[i] + ([c.text] if c.clean else [])
            val = next((v for v in votes if votes.count(v) >= 2), None)
            if val is not None and not (limit and int(val) > limit):
                c.text, c.value, c.clean = val, int(val), True
            else:
                c.clean = False          # not confirmed: couldn't check

def _field(key, label, read, state, note=None):
    return {"key": key, "label": label, "read": read, "match": state == "match",
            "readable": state is not None, "note": note}


def _row_read(row):
    nums = " + ".join(c.show() for c in row.cells[:-1])
    total = row.total.show()
    return f"{nums} = {total}, {row.words_text}" if nums else f"{total}, {row.words_text}"


def check(rows, ctx):
    """Field checks (same shape as the issued-memo checks) for every marks row."""
    subjects = [r for r in rows if not r.is_grand]
    grand = next((r for r in rows if r.is_grand), None)
    # Rows are independent and each cell read is a separate Tesseract process,
    # so the re-reads run side by side.
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda r: _settle(r, ctx, None if r.is_grand else SUBJECT_MAX), rows))
    fields = []
    for r in subjects:
        probs = _problems(r, SUBJECT_MAX)
        if probs:
            state, note = "mismatch", "; ".join(probs)
        elif _complete(r):
            state, note = "match", None
        else:                            # a row is only checked when every figure in it was read
            state, note = None, "Couldn't read the figures clearly"
        fields.append(_field(f"row:{r.label}", r.label.title(), _row_read(r), state, note))

    if grand is not None:
        probs = _problems(grand, None)
        totals = [r.total for r in subjects]
        if grand.total.clean and totals and all(t.clean for t in totals):
            s = sum(t.value for t in totals)
            if s != grand.total.value:
                probs.append(f"the subjects add up to {s}, not {grand.total.text}")
        if probs:
            state, note = "mismatch", "; ".join(probs)
        elif _complete(grand) and totals and all(t.clean for t in totals):
            state, note = "match", None
        else:
            state, note = None, "Couldn't read the grand total clearly"
        fields.append(_field("grand_total", "Grand total", _row_read(grand), state, note))
    return fields


def enough(fields):
    """Can a verdict be given at all? Needs a few rows that were actually checked."""
    return sum(1 for f in fields if f["readable"]) >= MIN_ROWS
