"""PDF result sheet for one quiz."""
from datetime import datetime, timedelta, timezone

from fpdf import FPDF
from fpdf.fonts import FontFace

from core import CLASSES, grade_of

PROGRAMS = {"DS": "Data Science", "AI": "Artificial Intelligence"}
INK = (11, 31, 77)
HEADER = (191, 219, 254)  # light blue
BARS = (("A", "A (80-100%)", (22, 163, 74)), ("B", "B (60-79%)", (37, 99, 235)),
        ("C", "C (40-59%)", (234, 179, 8)), ("D", "D (30-39%)", (249, 115, 22)),
        ("F", "F (fail)", (220, 38, 38)))


def clean(text):
    # The built-in PDF fonts only cover Latin characters.
    return str(text).encode("latin-1", "replace").decode("latin-1")


def result_sheet(course, quiz, teacher, rows):
    """rows: name, username, score, total (score is None when not attempted)."""
    program, part = course["class_code"].split("-")
    term = f"Section {part}" if program == "AI" else CLASSES[course["class_code"]].split(", ")[1]
    marked = [r for r in rows if r["score"] is not None]
    grades = [grade_of(r["score"], r["total"]) for r in marked]
    absent = len(rows) - len(marked)
    today = datetime.now(timezone(timedelta(hours=5))).strftime("%d %B %Y")
    pdf = FPDF()
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()

    # Light blue header band
    pdf.set_fill_color(*HEADER)
    pdf.rect(10, 8, 190, 24, style="F")
    pdf.set_text_color(*INK)
    pdf.set_y(11)
    pdf.set_font("Helvetica", "B", 17)
    pdf.cell(0, 10, "Department of AI and DS", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "Quiz Result Sheet", align="C")

    # Details in two columns
    left = (("Program", PROGRAMS[program]), ("Semester / Section", term),
            ("Subject", course["name"]), ("Course code", course["code"]))
    right = (("Teacher", teacher), ("Quiz", quiz["title"]), ("Date", today),
             ("Total students", len(rows)))
    y = 37
    for one, two in zip(left, right):
        bottom = y
        for x, label_width, (label, value) in ((10, 36, one), (112, 30, two)):
            pdf.set_xy(x, y)
            pdf.set_font("Helvetica", "B", 10)
            pdf.cell(label_width, 6, label + ":")
            pdf.set_font("Helvetica", "", 10)
            pdf.multi_cell(98 - label_width if x == 10 else 88 - label_width, 6, clean(value))
            bottom = max(bottom, pdf.get_y())
        y = bottom
    pdf.set_xy(10, y + 4)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_fill_color(255, 255, 255)
    with pdf.table(col_widths=(10, 60, 45, 25, 20), text_align=("C", "L", "L", "C", "C"),
                   headings_style=FontFace(emphasis="BOLD", color=INK, fill_color=HEADER)) as table:
        table.row(("#", "Name", "Registration no.", "Marks", "Grade"))
        for number, row in enumerate(rows, 1):
            done = row["score"] is not None
            table.row((str(number), clean(row["name"]), clean(row["username"].upper()),
                       f"{row['score']}/{row['total']}" if done else "Absent",
                       grade_of(row["score"], row["total"]) if done else "-"))
    failed = grades.count("F")

    # Graph: one coloured bar per grade, plus the absent students
    if pdf.will_page_break(105):
        pdf.add_page()
    pdf.ln(6)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "Grades graph", new_x="LMARGIN", new_y="NEXT")
    bars = [(label, grades.count(letter), colour) for letter, label, colour in BARS]
    bars.append(("Absent", absent, (148, 163, 184)))
    most = max([count for _, count, _ in bars] + [1])
    pdf.set_font("Helvetica", "", 10)
    for label, count, colour in bars:
        y = pdf.get_y() + 1
        pdf.set_xy(10, y)
        pdf.cell(38, 6, label)
        pdf.set_fill_color(241, 245, 249)
        pdf.rect(48, y, 135, 6, style="F")
        if count:
            pdf.set_fill_color(*colour)
            pdf.rect(48, y, 135 * count / most, 6, style="F")
        pdf.set_xy(186, y)
        pdf.cell(14, 6, str(count), align="R", new_x="LMARGIN", new_y="NEXT")

    # Coloured summary boxes
    y = pdf.get_y() + 5
    boxes = (("Attempted", len(marked), (219, 234, 254)), ("Absent", absent, (226, 232, 240)),
             ("Passed", len(marked) - failed, (220, 252, 231)), ("Failed", failed, (254, 226, 226)))
    for number, (label, count, colour) in enumerate(boxes):
        x = 10 + number * 48.5
        pdf.set_fill_color(*colour)
        pdf.rect(x, y, 44.5, 16, style="F")
        pdf.set_xy(x, y + 2)
        pdf.set_font("Helvetica", "B", 14)
        pdf.cell(44.5, 7, str(count), align="C")
        pdf.set_xy(x, y + 9)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(44.5, 5, label, align="C")
    pdf.set_xy(10, y + 20)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, "Grades: A 80-100%, B 60-79%, C 40-59%, D 30-39%, F below 30% (fail, repeat)",
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(12)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, "Teacher signature: ______________________")
    return bytes(pdf.output())
