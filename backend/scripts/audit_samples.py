"""Fictional certificates with no CertiGuard ID, for the audit demo and its
measurement: an internship certificate (a common document that is never
issued through CertiGuard) and careless edits of it.

The company, people and places are made up.
"""
import random
from datetime import date, timedelta

from PIL import Image, ImageDraw, ImageFont

W, H = 1600, 1130
NAVY, GOLD, INK, GREY = (22, 37, 74), (166, 128, 44), (30, 32, 40), (95, 98, 110)
COMPANIES = ["NORTHWIND POLYMERS PVT. LTD.", "BLUEHARBOR SOFTWARE PVT. LTD.", "KESTREL ENGINEERING LIMITED",
             "SUNRISE AGRO INDUSTRIES", "MERIDIAN ANALYTICS PVT. LTD."]
CITIES = ["Pune", "Hyderabad", "Visakhapatnam", "Chennai", "Bengaluru"]
STUDENTS = [("Ms.", "Kavya Reddy", "her"), ("Mr.", "Arjun Menon", "his"), ("Ms.", "Divya Naidu", "her"),
            ("Mr.", "Rohan Iyer", "his"), ("Ms.", "Sneha Rao", "her"), ("Mr.", "Varun Patnaik", "his")]
DEPTS = ["Finance", "Human Resource", "Software Development", "Quality Control", "Marketing"]
COURSES = ["Bachelor of Commerce (B.Com)", "Bachelor of Business Administration (BBA)",
           "B.Tech Computer Science", "B.Sc Chemistry"]
SIGNERS = [("R. Mehta", "HR Manager"), ("S. Kulkarni", "Head of Operations"), ("A. Varghese", "Director")]


def _font(name, size):
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default()


def _d(d):
    return f"{d.day} {d.strftime('%B %Y')}"


def make(rng):
    start = date(2026, rng.randint(1, 6), rng.randint(1, 28))
    days = rng.choice([30, 45, 60])
    end = start + timedelta(days=days - 1)               # counted inclusively, as certificates do
    title, name, pron = rng.choice(STUDENTS)
    signer = rng.choice(SIGNERS)
    return {"company": rng.choice(COMPANIES), "city": rng.choice(CITIES), "title": title, "name": name,
            "pron": pron, "dept": rng.choice(DEPTS), "course": rng.choice(COURSES), "start": start, "end": end,
            "days": days, "issued": end + timedelta(days=rng.randint(0, 3)), "signer": signer}


def render(data, stated_days=None, issued=None):
    """stated_days / issued override what's printed (the careless edits)."""
    img = Image.new("RGB", (W, H), (252, 251, 246))
    d = ImageDraw.Draw(img)
    d.rectangle([24, 24, W - 24, H - 24], outline=NAVY, width=14)
    d.rectangle([50, 50, W - 50, H - 50], outline=GOLD, width=3)
    d.text((W // 2, 140), data["company"], font=_font("arialbd.ttf", 50), fill=NAVY, anchor="mm")
    d.text((W // 2, 195), f"{data['city']}, India", font=_font("arial.ttf", 28), fill=GREY, anchor="mm")
    d.line([160, 240, W - 160, 240], fill=NAVY, width=2)
    d.text((W // 2, 310), "INTERNSHIP CERTIFICATE", font=_font("timesbd.ttf", 64), fill=NAVY, anchor="mm")
    body = _font("arial.ttf", 30)
    days = stated_days or data["days"]
    para = [
        f"This is to certify that {data['title']} {data['name']}, a student pursuing {data['course']},",
        f"has successfully completed {data['pron']} internship at {data['company'].title()}, {data['city']},",
        f"in the {data['dept']} Department, for a period of {days} days,",
        f"from {_d(data['start'])} to {_d(data['end'])}.",
        "",
        f"During the internship {data['pron']} conduct was found to be satisfactory, and we wish",
        f"{'her' if data['pron'] == 'her' else 'him'} every success in the future.",
    ]
    y = 410
    for line in para:
        d.text((W // 2, y), line, font=body, fill=INK, anchor="mm")
        y += 50
    lab = _font("arial.ttf", 28)
    d.text((140, 880), f"Date : {_d(issued or data['issued'])}", font=lab, fill=INK)
    d.text((140, 930), f"Place : {data['city']}", font=lab, fill=INK)
    d.text((1460, 820), f"For {data['company']}", font=_font("arialbd.ttf", 26), fill=NAVY, anchor="rs")
    d.line([1060, 900, 1460, 900], fill=GREY, width=2)
    d.text((1060, 915), f"Name : {data['signer'][0]}", font=lab, fill=INK)
    d.text((1060, 960), f"Designation : {data['signer'][1]}", font=lab, fill=INK)
    return img


def wrong_days(data, rng):
    """A different length than the dates say (a careless edit of the duration)."""
    return rng.choice([n for n in (15, 30, 45, 60, 90, 120) if abs(n - data["days"]) >= 15])


def future_issue(data):
    return data["issued"].replace(year=data["issued"].year + 1)
