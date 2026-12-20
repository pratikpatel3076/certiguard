"""Synthetic, reproducible training data for the certificate text classifier.

There is no public dataset of real vs. fake certificate text, so this module
generates one. Every sample records which template produced it, so the model
can be evaluated on templates it never saw during training.

Labels: 1 = original-looking, 0 = fake-looking.
"""
import random

FIRST_NAMES = [
    "Aarav", "Priya", "Rahul", "Ananya", "Vikram", "Sneha", "Arjun", "Kavya", "Rohan",
    "Meera", "Aditya", "Isha", "Karthik", "Divya", "Siddharth", "Pooja", "Nikhil",
    "Lakshmi", "Pratik", "Sai", "Emma", "Liam", "Olivia", "Noah", "Sophia", "James",
    "Fatima", "Omar", "Chen", "Yuki", "Carlos", "Maria", "David", "Sarah", "Daniel",
]
LAST_NAMES = [
    "Sharma", "Patel", "Reddy", "Iyer", "Gupta", "Nair", "Singh", "Kumar", "Rao",
    "Mehta", "Joshi", "Das", "Menon", "Verma", "Bose", "Kulkarni", "Sudheer",
    "Smith", "Johnson", "Williams", "Brown", "Garcia", "Khan", "Wang", "Tanaka",
    "Fernandes", "Silva", "Müller", "Rossi",
]
UNIVERSITIES = [
    "University of Mumbai", "Anna University", "University of Delhi",
    "Jawaharlal Nehru Technological University", "Osmania University",
    "Indian Institute of Technology Bombay", "Indian Institute of Technology Madras",
    "National Institute of Technology Warangal", "Visvesvaraya Technological University",
    "Savitribai Phule Pune University", "Amity University", "VIT University",
    "Manipal Academy of Higher Education", "Banaras Hindu University",
    "University of Hyderabad", "Massachusetts Institute of Technology",
    "Stanford University", "University of Oxford", "University of Toronto",
    "National University of Singapore", "University of Melbourne",
    "Gujarat Technological University", "Andhra University", "Jadavpur University",
]
BOARDS = [
    "Central Board of Secondary Education", "Council for the Indian School Certificate Examinations",
    "Maharashtra State Board of Secondary and Higher Secondary Education",
    "Board of Intermediate Education Andhra Pradesh", "Tamil Nadu State Board",
    "Gujarat Secondary and Higher Secondary Education Board",
]
DEGREES = [
    ("Bachelor of Technology", ["Computer Science and Engineering", "Electronics and Communication Engineering",
                                "Mechanical Engineering", "Civil Engineering", "Information Technology"]),
    ("Bachelor of Engineering", ["Electrical Engineering", "Chemical Engineering", "Computer Engineering"]),
    ("Bachelor of Science", ["Physics", "Chemistry", "Mathematics", "Computer Science", "Biotechnology"]),
    ("Master of Science", ["Data Science", "Applied Mathematics", "Microbiology"]),
    ("Master of Technology", ["Artificial Intelligence", "VLSI Design", "Structural Engineering"]),
    ("Master of Business Administration", ["Finance", "Marketing", "Human Resource Management"]),
    ("Bachelor of Commerce", ["Accounting and Finance", "Banking and Insurance"]),
    ("Bachelor of Arts", ["Economics", "English Literature", "Psychology"]),
    ("Doctor of Philosophy", ["Computer Science", "Physics", "Management Studies"]),
    ("Diploma in Engineering", ["Mechanical Engineering", "Computer Engineering"]),
]
DIVISIONS = ["First Class with Distinction", "First Class", "Second Class", "Pass Class",
             "with Honours", "Summa Cum Laude", "Magna Cum Laude", "with Distinction"]
SIGNATORIES = ["Registrar", "Controller of Examinations", "Vice-Chancellor", "Dean of Academics",
               "Principal", "Director", "Chairman", "Secretary", "Head of Department"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
CITIES = ["Mumbai", "Chennai", "New Delhi", "Hyderabad", "Bengaluru", "Pune", "Kolkata",
          "Ahmedabad", "Warangal", "Visakhapatnam", "Cambridge", "Toronto", "Singapore"]
COURSES = ["Python for Data Science", "Machine Learning", "Cloud Computing Fundamentals",
           "Full Stack Web Development", "Cyber Security Essentials", "Digital Marketing",
           "Blockchain Basics", "Project Management Professional"]


def _name(r):
    return f"{r.choice(FIRST_NAMES)} {r.choice(LAST_NAMES)}"


def _date(r):
    d, m, y = r.randint(1, 28), r.randint(1, 12), r.randint(2005, 2026)
    return r.choice([f"{d:02d}/{m:02d}/{y}", f"{d} {MONTHS[m - 1]} {y}",
                     f"{MONTHS[m - 1]} {d}, {y}", f"{y}-{m:02d}-{d:02d}"])


def _roll(r):
    y = r.randint(15, 25)
    return r.choice([
        f"{y}{r.choice(['CS', 'EC', 'ME', 'IT', 'EE'])}{r.randint(1000, 9999)}",
        f"REG/{2000 + y}/{r.randint(10000, 99999)}",
        f"{r.randint(100000000, 999999999)}",
        f"{r.choice('ABCDEFGH')}{r.randint(1000000, 9999999)}",
    ])


def _serial(r):
    return r.choice([f"No. {r.randint(100000, 999999)}", f"Sl. No: {r.randint(10000, 99999)}",
                     f"Certificate No: {r.choice('ABCDX')}{r.randint(1000000, 9999999)}",
                     f"Serial {r.randint(1000, 9999)}-{r.randint(1000, 9999)}"])


def _degree(r):
    degree, fields = r.choice(DEGREES)
    return degree, r.choice(fields)


# ---------------------------------------------------------------- genuine ----
def g_degree_formal(r):
    deg, field = _degree(r)
    return (f"{r.choice(UNIVERSITIES)}\n{_serial(r)}\nThis is to certify that {_name(r)}\n"
            f"having passed the examination held in {r.choice(MONTHS)} {r.randint(2005, 2026)}\n"
            f"has been admitted to the degree of\n{deg}\nin {field}\n{r.choice(DIVISIONS)}\n"
            f"Given under the seal of the University\n{r.choice(SIGNATORIES)}")


def g_degree_conferred(r):
    deg, field = _degree(r)
    return (f"{r.choice(UNIVERSITIES)}\nOn the recommendation of the Faculty\n"
            f"the Board of Governors has conferred upon\n{_name(r)}\nthe degree of {deg}\n"
            f"{field}\nwith all the rights and privileges thereto\n"
            f"{r.choice(CITIES)} {_date(r)}\n{r.choice(SIGNATORIES)} {r.choice(SIGNATORIES)}")


def g_provisional(r):
    deg, field = _degree(r)
    return (f"{r.choice(UNIVERSITIES)}\nPROVISIONAL CERTIFICATE\n{_serial(r)}\n"
            f"Certified that Mr./Ms. {_name(r)}\nRoll No {_roll(r)}\n"
            f"has passed the {deg} ({field}) examination\nsecuring CGPA {r.uniform(6, 9.9):.2f} out of 10\n"
            f"Date of Issue {_date(r)}\nController of Examinations")


def g_marksheet(r):
    subjects = r.sample(["Mathematics", "Physics", "Chemistry", "English", "Computer Science",
                         "Biology", "Economics", "Hindi", "Telugu", "Data Structures"], 5)
    rows = "\n".join(f"{s} {r.randint(55, 100)} 100" for s in subjects)
    return (f"{r.choice(BOARDS + UNIVERSITIES)}\nSTATEMENT OF MARKS\nName of the Candidate {_name(r)}\n"
            f"Registration Number {_roll(r)}\nSubject Marks Obtained Maximum Marks\n{rows}\n"
            f"Result PASS\nDate {_date(r)}\n{r.choice(SIGNATORIES)}")


def g_school_board(r):
    return (f"{r.choice(BOARDS)}\nSecondary School Examination Certificate\n{_serial(r)}\n"
            f"This is to certify that {_name(r)}\nRoll No {_roll(r)}\n"
            f"son/daughter of {_name(r)}\nhas passed the Secondary School Examination\n"
            f"held in {r.choice(MONTHS)} {r.randint(2005, 2026)}\nDate of Birth {_date(r)}\nSecretary")


def g_transcript(r):
    deg, field = _degree(r)
    return (f"{r.choice(UNIVERSITIES)}\nOFFICIAL TRANSCRIPT\nStudent {_name(r)} ID {_roll(r)}\n"
            f"Programme {deg} {field}\nCumulative Grade Point Average {r.uniform(6, 9.9):.2f}\n"
            f"Date of Award {_date(r)}\nThis transcript is valid only with the official seal\n"
            f"Registrar")


def g_course_completion(r):
    return (f"{r.choice(UNIVERSITIES)}\nCertificate of Completion\nThis certifies that {_name(r)}\n"
            f"has successfully completed the course\n{r.choice(COURSES)}\n"
            f"a {r.randint(4, 16)} week online programme\nCertificate ID {_roll(r)}\n"
            f"Verify at the university portal\nIssued on {_date(r)}\n{r.choice(SIGNATORIES)}")


def g_migration(r):
    return (f"{r.choice(UNIVERSITIES)}\nMIGRATION CERTIFICATE\n{_serial(r)}\n"
            f"The University has no objection to {_name(r)}\nEnrolment No {_roll(r)}\n"
            f"pursuing further studies in any other recognised University\n"
            f"{r.choice(CITIES)} {_date(r)}\nAssistant Registrar")


def g_diploma_short(r):
    """Short diploma style (common for US/international universities)."""
    deg, field = _degree(r)
    honours = r.choice(["with honors", "with highest honors", "cum laude", "with distinction", ""])
    return (f"{r.choice(UNIVERSITIES)}\n"
            f"{r.choice(['has conferred upon', 'hereby confers upon', 'awards to', ''])} {_name(r)}\n"
            f"the degree of {deg}\n{r.choice([field, ''])} {honours}\n"
            f"{r.choice(MONTHS)} {r.randint(2005, 2026)}\n{r.choice(['President', 'Chancellor', 'Dean', 'Registrar'])}")


# ------------------------------------------------------------------- fake ----
def f_template(r):
    return (f"Certificate of {r.choice(['Completion', 'Achievement', 'Graduation', 'Degree'])}\n"
            f"{r.choice(['[Your Name Here]', 'YOUR NAME', 'Recipient Name', 'Name Surname'])}\n"
            f"{r.choice(['Editable certificate template', 'Free certificate template download', 'Printable degree template'])}\n"
            f"{r.choice(['Add your text here', 'Insert logo here', 'Type the course name', 'Change the date'])}\n"
            f"{r.choice(['Download in Word PDF and PSD', 'Fully customizable layers', 'Instant download'])}")


def f_sample_watermark(r):
    deg, field = _degree(r)
    return (f"{r.choice(['SAMPLE', 'SPECIMEN', 'PREVIEW', 'NOT VALID', 'DEMO COPY'])}\n{r.choice(UNIVERSITIES)}\n"
            f"{deg} {field}\n{r.choice(['sample certificate', 'specimen copy for display only', 'watermarked preview'])}\n"
            f"{r.choice(['remove watermark after purchase', 'not an official document', 'for illustration purposes only'])}\n"
            f"{r.choice(['SAMPLE', 'SPECIMEN', 'PREVIEW'])}")


def f_diploma_mill(r):
    deg, field = _degree(r)
    return (f"{r.choice(['Global', 'International', 'Worldwide', 'American', 'Royal'])} "
            f"{r.choice(['Open', 'Online', 'Virtual', 'Distance'])} {r.choice(['University', 'Academy', 'Institute'])}\n"
            f"{deg} awarded to {_name(r)}\n"
            f"{r.choice(['based on life experience', 'no exams required', 'no classes required', 'degree in 7 days'])}\n"
            f"{r.choice(['accredited by the International Accreditation Agency', 'accredited by Worldwide Board of Education', 'fully accredited guaranteed'])}\n"
            f"{r.choice(['Buy now', 'Order today', 'Get your degree fast', '100 percent money back guarantee'])}")


def f_placeholder(r):
    return (f"{r.choice(['Lorem ipsum dolor sit amet', 'Lorem ipsum consectetur adipiscing elit'])}\n"
            f"Certificate {r.choice(['XXXX', 'No. 000000', '#####'])}\nThis is to certify that ______________\n"
            f"has completed ______________ on __/__/____\n"
            f"{r.choice(['Signature ________', 'Authorized Signatory ________', 'Seal here'])}")


def f_photoshop(r):
    return (f"{r.choice(['Fake certificate', 'Novelty diploma', 'Replica degree', 'Prop certificate'])}\n"
            f"{r.choice(['edit in photoshop', 'PSD file included', 'easy to edit in Canva', 'change name and date easily'])}\n"
            f"{r.choice(UNIVERSITIES)} style design\n"
            f"{r.choice(['for novelty use only', 'for entertainment purposes', 'not a real degree'])}\n"
            f"{r.choice(['high resolution print ready', 'customize with your details', 'realistic gold seal effect'])}")


def f_misspelled(r):
    deg = r.choice(["Bachelour of Tecnology", "Bacheler of Science", "Master of Bussiness Administraton",
                    "Bachelor of Enginering", "Docter of Philosphy"])
    uni = r.choice(["Univercity of Mumbay", "Anna Universty", "Massachusets Institude of Technology",
                    "Stanfard University", "Univesity of Delhi", "Indain Institute of Technolgy"])
    return (f"{uni}\nThis is to certfy that {_name(r)}\nhas been awared the degre of\n{deg}\n"
            f"{r.choice(['Registar', 'Vice Chancelor', 'Controler of Examinations'])}\n"
            f"{r.choice(['Date of Isue', 'Issed on'])} {_date(r)}")


def f_purchase(r):
    deg, field = _degree(r)
    return (f"{deg} {field}\n{r.choice(['purchase', 'order', 'buy'])} this certificate online\n"
            f"{r.choice(['delivered to your door in 3 days', 'verified transcript available for extra fee', 'choose any university name'])}\n"
            f"{r.choice(['contact us on WhatsApp', 'pay via PayPal or crypto', 'discount code GRAD50'])}\n"
            f"{r.choice(['any year any grade', 'backdated degrees available', 'no questions asked'])}")


def f_generic_unverifiable(r):
    return (f"{r.choice(['Certificate of Excellence', 'Award Certificate', 'Diploma'])}\n"
            f"{r.choice(['Presented to', 'Awarded to'])} {_name(r)}\n"
            f"{r.choice(['by the Online Degree Center', 'by the Quick Diploma Service', 'by DegreesForAll'])}\n"
            f"{r.choice(['no verification needed', 'cannot be verified online', 'verification not required'])}\n"
            f"{r.choice(['printable copy', 'digital copy for personal use', 'template edition'])}")


GENUINE_TEMPLATES = [g_degree_formal, g_degree_conferred, g_provisional, g_marksheet,
                     g_school_board, g_transcript, g_course_completion, g_migration,
                     g_diploma_short]
FAKE_TEMPLATES = [f_template, f_sample_watermark, f_diploma_mill, f_placeholder,
                  f_photoshop, f_misspelled, f_purchase, f_generic_unverifiable]


# ------------------------------------------------------------- OCR noise ----
_OCR_SWAPS = {"o": "0", "O": "0", "l": "1", "i": "l", "I": "l", "s": "5", "S": "5",
              "e": "c", "a": "o", "m": "rn", "B": "8", "g": "q"}


def ocr_noise(text, r, rate):
    """Imitate Tesseract mistakes: swapped look-alike characters, dropped
    characters, merged words and stray symbols."""
    out = []
    for ch in text:
        x = r.random()
        if x < rate and ch in _OCR_SWAPS:
            out.append(_OCR_SWAPS[ch])
        elif x < rate * 1.4 and ch.isalpha():
            continue                      # dropped character
        elif x < rate * 1.6 and ch == " ":
            continue                      # merged words
        else:
            out.append(ch)
        if r.random() < rate * 0.1:
            out.append(r.choice("|.,'-~_"))
    return "".join(out)


def generate_dataset(n_per_class=1000, seed=42):
    """Return a list of dicts: text, label, template (balanced classes)."""
    r = random.Random(seed)
    rows = []
    for label, templates in ((1, GENUINE_TEMPLATES), (0, FAKE_TEMPLATES)):
        for i in range(n_per_class):
            tpl = templates[i % len(templates)]
            text = tpl(r)
            if r.random() < 0.6:          # most samples get OCR noise
                text = ocr_noise(text, r, rate=r.uniform(0.01, 0.08))
            if r.random() < 0.3:          # sometimes OCR drops whole lines
                lines = text.split("\n")
                keep = [ln for ln in lines if r.random() > 0.2] or lines
                text = "\n".join(keep)
            rows.append({"text": text, "label": label, "template": tpl.__name__})
    r.shuffle(rows)
    return rows
