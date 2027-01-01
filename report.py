"""PDF result sheet for one quiz."""
from datetime import datetime, timedelta, timezone

from fpdf import FPDF

from core import CLASSES, PASS_PERCENT, grade_of, percent_of

PROGRAMS = {"DS": "Data Science", "AI": "Artificial Intelligence"}


def clean(text):
    # The built-in PDF fonts only cover Latin characters.
    return str(text).encode("latin-1", "replace").decode("latin-1")


def result_sheet(course, quiz, teacher, rows):
    """rows: name, username, score, total (score is None when not attempted)."""
    program, part = course["class_code"].split("-")
    term = f"Section {part}" if program == "AI" else CLASSES[course["class_code"]].split(", ")[1]
    pdf = FPDF()
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 9, "Department of AI and DS", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "Quiz Result Sheet", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    today = datetime.now(timezone(timedelta(hours=5))).strftime("%d %B %Y")
    for label, value in (("Program", PROGRAMS[program]), ("Semester / Section", term),
                         ("Subject", course["name"]), ("Course code", course["code"]),
                         ("Teacher", teacher), ("Quiz", quiz["title"]), ("Date", today)):
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(40, 6, label + ":")
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, clean(value), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "", 10)
    with pdf.table(col_widths=(10, 60, 45, 25, 20), text_align=("C", "L", "L", "C", "C")) as table:
        table.row(("#", "Name", "Registration no.", "Marks", "Grade"))
        for number, row in enumerate(rows, 1):
            done = row["score"] is not None
            table.row((str(number), clean(row["name"]), clean(row["username"].upper()),
                       f"{row['score']}/{row['total']}" if done else "Absent",
                       grade_of(row["score"], row["total"]) if done else "-"))
    marked = [r for r in rows if r["score"] is not None]
    passed = sum(percent_of(r["score"], r["total"]) >= PASS_PERCENT for r in marked)
    pdf.ln(4)
    pdf.multi_cell(0, 5, f"Students: {len(rows)}   Attempted: {len(marked)}   Passed: {passed}   "
                         f"Failed: {len(marked) - passed}\nGrades: A 80-100%, B 60-79%, C 40-59%, "
                         "D 30-39%, F below 30% (fail, repeat)")
    pdf.ln(14)
    pdf.cell(0, 6, "Teacher signature: ______________________")
    return bytes(pdf.output())
