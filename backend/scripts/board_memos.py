"""Fictional board-style marks memos (no CertiGuard ID) for the demo samples
and the accuracy measurement of the consistency check.

Two layouts, the two common ones on Indian school-board memos:
  "parts":  theory + practical = total, total also in words ("SEVENTY ONE")
  "digits": marks in figures and in words digit by digit ("NINE FOUR"),
            plus a grand total
The board, school and student names are made up.
"""
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

BOARD = "BOARD OF SCHOOL EXAMINATIONS (DEMO)"
W, H = 1600, 2100
INK, RED, GREY = (25, 30, 45), (160, 40, 40), (110, 110, 120)

PARTS_SUBJECTS = [("301", "ENGLISH CORE"), ("041", "MATHEMATICS"), ("042", "PHYSICS"),
                  ("043", "CHEMISTRY"), ("083", "COMPUTER SCIENCE")]
DIGIT_SUBJECTS = ["FIRST LANGUAGE TELUGU", "SECOND LANGUAGE HINDI", "THIRD LANGUAGE ENGLISH",
                  "MATHEMATICS", "GENERAL SCIENCE", "SOCIAL STUDIES"]
NAMES = ["KAVYA REDDY", "ARJUN MENON", "DIVYA NAIDU", "ROHAN IYER", "SNEHA RAO", "VARUN PATNAIK",
         "MEERA CHOWDARY", "NIKHIL SHARMA", "POOJA VARMA", "HARSHA KUMAR"]

_ONES = ["ZERO", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE", "TEN",
         "ELEVEN", "TWELVE", "THIRTEEN", "FOURTEEN", "FIFTEEN", "SIXTEEN", "SEVENTEEN", "EIGHTEEN",
         "NINETEEN"]
_TENS = ["", "", "TWENTY", "THIRTY", "FORTY", "FIFTY", "SIXTY", "SEVENTY", "EIGHTY", "NINETY"]


def cardinal(n):
    if n == 100:
        return "ONE HUNDRED"
    if n < 20:
        return _ONES[n]
    t, u = divmod(n, 10)
    return _TENS[t] + ("" if u == 0 else " " + _ONES[u])


def digit_words(n):
    return " ".join(_ONES[int(d)] for d in str(n))


def _font(name, size):
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default()


def make(rng, style):
    """A memo's data: name, roll number and one row per subject."""
    data = {"style": style, "name": rng.choice(NAMES), "roll": str(rng.randint(10_000_000, 99_999_999))}
    if style == "parts":
        rows = []
        for code, subj in PARTS_SUBJECTS:
            prac = rng.choice([20, 25, 28, 30])
            theory = rng.randint(18, 70)
            rows.append({"code": code, "subject": subj, "theory": theory, "prac": prac,
                         "total": theory + prac, "grade": rng.choice(["A1", "A2", "B1", "B2", "C1", "C2"])})
    else:
        rows = [{"subject": s, "total": rng.randint(45, 99)} for s in DIGIT_SUBJECTS]
        data["grand"] = sum(r["total"] for r in rows)
    data["rows"] = rows
    return data


def render(data, edit=None):
    """Draw the memo. `edit` = (row index or "grand", column, new figure):
    the figure is changed and nothing else, the way a careless edit is."""
    img = Image.new("RGB", (W, H), (246, 248, 240))
    d = ImageDraw.Draw(img)
    big, mid, txt = _font("timesbd.ttf", 54), _font("timesbd.ttf", 40), _font("arialbd.ttf", 30)
    lab = _font("times.ttf", 32)
    d.rectangle([30, 30, W - 30, H - 30], outline=RED, width=6)
    d.text((W // 2, 130), BOARD, font=big, fill=RED, anchor="mm")
    d.text((W // 2, 210), "MARKS STATEMENT (FICTIONAL DEMO)", font=mid, fill=RED, anchor="mm")
    d.text((110, 330), "This is to certify that", font=lab, fill=GREY)
    d.text((520, 330), data["name"], font=txt, fill=INK)
    d.text((110, 400), "Roll No.", font=lab, fill=GREY)
    d.text((520, 400), data["roll"], font=txt, fill=INK)
    d.text((110, 470), "has secured the following marks :", font=lab, fill=GREY)

    def fig(i, col, value, width):
        if edit and edit[0] == i and edit[1] == col:
            value = edit[2]
        return str(value).zfill(width) if width else str(value)

    top = 560
    if data["style"] == "parts":
        cols = [("SUB. CODE", 110), ("SUBJECT", 260), ("THEORY", 720), ("PR./IA", 870), ("TOTAL", 1010),
                ("TOTAL (IN WORDS)", 1150), ("GRADE", 1440)]
        for t, x in cols:
            d.text((x, top), t, font=_font("timesbd.ttf", 28), fill=RED)
        d.line([80, top + 50, W - 80, top + 50], fill=RED, width=3)
        y = top + 90
        for i, r in enumerate(data["rows"]):
            d.text((120, y), r["code"], font=txt, fill=INK)
            d.text((260, y), r["subject"], font=txt, fill=INK)
            d.text((730, y), fig(i, "theory", r["theory"], 3), font=txt, fill=INK)
            d.text((880, y), fig(i, "prac", r["prac"], 3), font=txt, fill=INK)
            d.text((1015, y), fig(i, "total", r["total"], 3), font=txt, fill=INK)
            d.text((1150, y), cardinal(r["total"]), font=txt, fill=INK)
            d.text((1450, y), r["grade"], font=txt, fill=INK)
            y += 80
        d.text((900, y + 60), "Result", font=lab, fill=GREY)
        d.text((1030, y + 60), "PASS", font=txt, fill=INK)
    else:
        cols = [("SUBJECTS", 110), ("MARKS (IN FIGURES)", 780), ("MARKS (IN WORDS)", 1130)]
        for t, x in cols:
            d.text((x, top), t, font=_font("timesbd.ttf", 28), fill=RED)
        d.line([80, top + 50, W - 80, top + 50], fill=RED, width=3)
        y = top + 100
        for i, r in enumerate(data["rows"]):
            d.text((110, y), r["subject"], font=txt, fill=INK)
            d.text((850, y), fig(i, "total", r["total"], 0), font=txt, fill=INK)
            d.text((1130, y), digit_words(r["total"]), font=txt, fill=INK)
            y += 90
        d.line([80, y - 20, W - 80, y - 20], fill=RED, width=3)
        d.text((110, y + 10), "GRAND TOTAL :", font=txt, fill=INK)
        d.text((840, y + 10), fig("grand", "total", data["grand"], 0), font=txt, fill=INK)
        d.text((1130, y + 10), digit_words(data["grand"]), font=txt, fill=INK)
    d.text((W - 120, H - 140), "Controller of Examinations", font=lab, fill=GREY, anchor="rs")
    return img


def photo_like(img, rng):
    """What a phone photo of the memo looks like: slight tilt, blur, JPEG."""
    import io
    img = img.rotate(rng.uniform(-1.5, 1.5), resample=Image.BICUBIC, expand=True, fillcolor=(230, 230, 225))
    img = img.resize((1054, int(img.height * 1054 / img.width)), Image.LANCZOS)
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 0.7)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=rng.randint(70, 85))
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def edits_for(data, rng):
    """The careless edits measured: a figure changed but nothing else."""
    if data["style"] == "parts":
        i = rng.randrange(len(data["rows"]))
        r = data["rows"][i]
        if rng.random() < 0.5:
            new = r["total"] + rng.choice([10, 20, 30])
            return (i, "total", new if new <= 99 else r["total"] - 20), "total changed, words left"
        return (i, "theory", min(r["theory"] + rng.choice([10, 20]), 79)), "theory changed, total left"
    if rng.random() < 0.5:
        i = rng.randrange(len(data["rows"]))
        r = data["rows"][i]
        new = r["total"] + 10 if r["total"] < 90 else r["total"] - 10
        return (i, "total", new), "subject changed, words left"
    return ("grand", "total", data["grand"] + rng.choice([10, 30, 50])), "grand total bumped"
