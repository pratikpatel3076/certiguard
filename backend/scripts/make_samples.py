"""Generate the demo certificates used by the website's "Try a sample" buttons.

Run from the backend folder:  python -m scripts.make_samples
Writes PNG/PDF files into frontend/public/samples/. All names are fictional.
"""
import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app import config

OUT = config.PROJECT_DIR / "frontend" / "public" / "samples"
W, H = 1600, 1130
NAVY, GOLD, GREY = (20, 33, 61), (150, 118, 40), (90, 96, 110)


def font(name, size):
    path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name)
    return ImageFont.truetype(path, size) if os.path.exists(path) else ImageFont.load_default()


def centred(d, y, text, f, fill=NAVY):
    w = d.textlength(text, font=f)
    d.text(((W - w) / 2, y), text, font=f, fill=fill)


def frame(img, colour=NAVY):
    d = ImageDraw.Draw(img)
    d.rectangle([30, 30, W - 30, H - 30], outline=colour, width=6)
    d.rectangle([48, 48, W - 48, H - 48], outline=GOLD, width=2)
    return d


def seal(d, cx, cy, label):
    for r, wdt in ((92, 5), (78, 2)):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=GOLD, width=wdt)
    f = font("arialbd.ttf", 22)
    w = d.textlength(label, font=f)
    d.text((cx - w / 2, cy - 12), label, font=f, fill=GOLD)


def signature(d, x, y, title):
    d.line([x, y, x + 300, y], fill=GREY, width=2)
    d.text((x + 150 - d.textlength(title, font=font("arial.ttf", 26)) / 2, y + 10), title,
           font=font("arial.ttf", 26), fill=GREY)


def genuine_degree():
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = frame(img)
    centred(d, 110, "Northbridge Institute of Technology", font("timesbd.ttf", 64))
    centred(d, 195, "Certificate No. NIT-2024-081537", font("times.ttf", 30), GREY)
    centred(d, 270, "This is to certify that", font("timesi.ttf", 40))
    centred(d, 330, "Ananya Raghavan", font("timesbd.ttf", 72))
    centred(d, 430, "Roll No 20CS1187", font("times.ttf", 34), GREY)
    centred(d, 490, "having passed the examination held in May 2024", font("times.ttf", 38))
    centred(d, 545, "has been admitted to the degree of", font("times.ttf", 38))
    centred(d, 610, "Bachelor of Technology", font("timesbd.ttf", 60))
    centred(d, 690, "in Computer Science and Engineering", font("times.ttf", 42))
    centred(d, 750, "First Class with Distinction", font("timesi.ttf", 40))
    centred(d, 810, "Given under the seal of the Institute on 14 June 2024", font("times.ttf", 32), GREY)
    seal(d, W // 2, 950, "SEAL")
    signature(d, 180, 960, "Registrar")
    signature(d, W - 480, 960, "Controller of Examinations")
    return img


def genuine_marksheet():
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = frame(img)
    centred(d, 100, "Board of Secondary Education", font("arialbd.ttf", 56))
    centred(d, 180, "STATEMENT OF MARKS", font("arialbd.ttf", 40), GREY)
    f, fb = font("arial.ttf", 34), font("arialbd.ttf", 34)
    d.text((160, 270), "Name of the Candidate  Kavya Menon", font=f, fill=NAVY)
    d.text((160, 320), "Registration Number  23SE40917", font=f, fill=NAVY)
    d.text((160, 400), "Subject", font=fb, fill=NAVY)
    d.text((900, 400), "Marks Obtained   Maximum", font=fb, fill=NAVY)
    rows = [("English", 91), ("Mathematics", 97), ("Physics", 88), ("Chemistry", 85), ("Computer Science", 99)]
    for i, (s, m) in enumerate(rows):
        y = 460 + i * 58
        d.text((160, y), s, font=f, fill=NAVY)
        d.text((960, y), f"{m}", font=f, fill=NAVY)
        d.text((1230, y), "100", font=f, fill=NAVY)
    d.text((160, 800), "Result  PASS      Date of Issue  21/05/2024", font=fb, fill=NAVY)
    seal(d, W - 260, 940, "BOARD")
    signature(d, 160, 960, "Secretary")
    return img


def template_fake():
    img = Image.new("RGB", (W, H), (255, 252, 240))
    d = frame(img, GOLD)
    centred(d, 140, "Certificate of Graduation", font("timesbd.ttf", 76), GOLD)
    centred(d, 290, "[Your Name Here]", font("timesi.ttf", 70))
    centred(d, 420, "Editable certificate template", font("times.ttf", 44))
    centred(d, 490, "Add your text here  -  Insert logo here", font("times.ttf", 40), GREY)
    centred(d, 600, "Free certificate template download", font("times.ttf", 40))
    centred(d, 670, "Download in Word, PDF and PSD", font("times.ttf", 38), GREY)
    centred(d, 820, "SAMPLE", font("arialbd.ttf", 90), (200, 200, 200))
    return img


def diploma_mill():
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = frame(img)
    centred(d, 130, "Global Online University", font("timesbd.ttf", 70))
    centred(d, 260, "Master of Business Administration", font("timesbd.ttf", 56))
    centred(d, 360, "awarded to Daniel Brooks", font("times.ttf", 46))
    centred(d, 460, "based on life experience - no exams required", font("times.ttf", 40))
    centred(d, 530, "accredited by the International Accreditation Agency", font("times.ttf", 38))
    centred(d, 640, "Get your degree fast - order today", font("times.ttf", 40), GREY)
    centred(d, 710, "100 percent money back guarantee", font("times.ttf", 36), GREY)
    seal(d, W // 2, 900, "GOU")
    return img


def blank_scan():
    rnd = random.Random(3)
    img = Image.new("L", (W, H), 246)
    px = img.load()
    for _ in range(9000):
        px[rnd.randrange(W), rnd.randrange(H)] = rnd.randint(215, 240)
    return img.filter(ImageFilter.GaussianBlur(0.6)).convert("RGB")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    degree = genuine_degree()
    degree.save(OUT / "genuine-degree.png")
    degree.save(OUT / "genuine-degree.pdf", resolution=150)
    genuine_marksheet().save(OUT / "genuine-marksheet.png")
    template_fake().save(OUT / "template-fake.png")
    diploma_mill().save(OUT / "diploma-mill.png")
    blank_scan().save(OUT / "blank-scan.png")
    print("Samples written to", OUT)


if __name__ == "__main__":
    main()
