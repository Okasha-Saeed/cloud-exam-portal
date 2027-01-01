"""PDF result sheet for one quiz."""
from datetime import datetime, timedelta, timezone
from itertools import zip_longest

from fpdf import FPDF
from fpdf.fonts import FontFace

from core import CLASSES, answers_of, grade_of, percent_of

PROGRAMS = {"DS": "Data Science", "AI": "Artificial Intelligence"}
INK = (11, 31, 77)
HEADER = (191, 219, 254)  # light blue
BARS = (("A", "A (80-100%)", (22, 163, 74)), ("B", "B (60-79%)", (37, 99, 235)),
        ("C", "C (40-59%)", (234, 179, 8)), ("D", "D (30-39%)", (249, 115, 22)),
        ("F", "F (fail)", (220, 38, 38)))


def clean(text):
    # The built-in PDF fonts only cover Latin characters.
    return str(text).encode("latin-1", "replace").decode("latin-1")


def banner(pdf, subtitle):
    """New page with the department header."""
    pdf.add_page()
    pdf.set_fill_color(*HEADER)
    pdf.rect(10, 8, 190, 24, style="F")
    pdf.set_text_color(*INK)
    pdf.set_y(11)
    pdf.set_font("Helvetica", "B", 17)
    pdf.cell(0, 10, "Department of AI and DS", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, subtitle, align="C")
    pdf.set_y(37)


def details(pdf, left, right):
    """Two columns of labelled values."""
    y = pdf.get_y()
    for one, two in zip_longest(left, right, fillvalue=("", "")):
        bottom = y
        for x, label_width, (label, value) in ((10, 36, one), (112, 30, two)):
            pdf.set_xy(x, y)
            pdf.set_font("Helvetica", "B", 10)
            pdf.cell(label_width, 6, label + ":" if label else "")
            pdf.set_font("Helvetica", "", 10)
            pdf.multi_cell(98 - label_width if x == 10 else 88 - label_width, 6, clean(value))
            bottom = max(bottom, pdf.get_y())
        y = bottom
    pdf.set_xy(10, y + 4)


def course_details(course):
    program, part = course["class_code"].split("-")
    term = f"Section {part}" if program == "AI" else CLASSES[course["class_code"]].split(", ")[1]
    return (("Program", PROGRAMS[program]), ("Semester / Section", term),
            ("Subject", course["name"]), ("Course code", course["code"]))


def today():
    return datetime.now(timezone(timedelta(hours=5))).strftime("%d %B %Y")


def new_pdf():
    pdf = FPDF()
    pdf.set_auto_page_break(True, margin=15)
    return pdf


def line(pdf, text, style="", size=10, indent=0, height=5.5):
    pdf.set_font("Helvetica", style, size)
    pdf.set_x(10 + indent)
    pdf.multi_cell(190 - indent, height, clean(text), new_x="LMARGIN", new_y="NEXT")


def draw_result_sheet(pdf, course, quiz, teacher, rows):
    """rows: name, username, score, total, pending (score is None when not attempted)."""
    marked = [r for r in rows if r["score"] is not None]
    grades = [grade_of(r["score"], r["total"]) for r in marked if not r.get("pending")]
    absent = len(rows) - len(marked)
    banner(pdf, "Quiz Result Sheet")
    total = max((r["total"] or 0 for r in marked), default=0)
    details(pdf, course_details(course), (("Teacher", teacher), ("Quiz", quiz["title"]),
                                          ("Total marks", total or "-"),
                                          ("Date", today()), ("Total students", len(rows))))
    pdf.set_font("Helvetica", "", 10)
    pdf.set_fill_color(255, 255, 255)
    with pdf.table(col_widths=(10, 60, 45, 25, 20), text_align=("C", "L", "L", "C", "C"),
                   headings_style=FontFace(emphasis="BOLD", color=INK, fill_color=HEADER)) as table:
        table.row(("#", "Name", "Registration no.", "Marks", "Grade"))
        for number, row in enumerate(rows, 1):
            if row["score"] is None:
                marks, grade = "Absent", "-"
            elif row.get("pending"):
                marks, grade = "Not checked", "-"
            else:
                marks, grade = str(row["score"]), grade_of(row["score"], row["total"])
            table.row((str(number), clean(row["name"]), clean(row["username"].upper()), marks, grade))
    failed = grades.count("F")

    draw_grade_chart(pdf, grades, absent)

    # Coloured summary boxes
    y = pdf.get_y() + 5
    boxes = (("Attempted", len(marked), (219, 234, 254)), ("Absent", absent, (226, 232, 240)),
             ("Passed", len(grades) - failed, (220, 252, 231)), ("Failed", failed, (254, 226, 226)))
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
    pdf.set_xy(10, y + 16)
    draw_signatures(pdf)


def draw_grade_chart(pdf, grades, absent):
    """Bar chart: grades along the x axis, number of students up the y axis."""
    if pdf.will_page_break(95):
        pdf.add_page()
    pdf.ln(6)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "Grades graph", new_x="LMARGIN", new_y="NEXT")
    bars = [(letter, grades.count(letter), colour) for letter, _, colour in BARS]
    bars.append(("Absent", absent, (148, 163, 184)))
    most = max([count for _, count, _ in bars] + [1])
    step = max(1, -(-most // 5))  # at most five gridlines, whole students only
    ceiling = step * -(-most // step)
    left, right, top, height = 28, 198, pdf.get_y() + 6, 55
    bottom = top + height
    pdf.set_font("Helvetica", "", 9)
    pdf.set_draw_color(203, 213, 225)
    for value in range(0, ceiling + 1, step):
        y = bottom - height * value / ceiling
        pdf.line(left, y, right, y)
        pdf.set_xy(left - 11, y - 2.5)
        pdf.cell(9, 5, str(value), align="R")
    slot = (right - left) / len(bars)
    for number, (label, count, colour) in enumerate(bars):
        x = left + number * slot
        tall = height * count / ceiling
        if count:
            pdf.set_fill_color(*colour)
            pdf.rect(x + slot * 0.2, bottom - tall, slot * 0.6, tall, style="F")
        pdf.set_xy(x, bottom - tall - 5)
        pdf.cell(slot, 5, str(count), align="C")
        pdf.set_xy(x, bottom + 1)
        pdf.cell(slot, 5, label, align="C")
    pdf.set_draw_color(*INK)
    pdf.line(left, top, left, bottom)
    pdf.line(left, bottom, right, bottom)
    pdf.set_draw_color(0)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_xy(left, bottom + 7)
    pdf.cell(right - left, 5, "Grades", align="C")
    middle = top + height / 2
    with pdf.rotation(90, 14, middle):
        # text() takes a point, so a rotated title can start left of the page edge safely
        pdf.text(14 - pdf.get_string_width("Number of students") / 2, middle, "Number of students")
    pdf.set_xy(10, bottom + 17)


def draw_signatures(pdf):
    """Three signature lines side by side, kept together on one page."""
    if pdf.will_page_break(32):
        pdf.add_page()
    y = pdf.get_y() + 20
    pdf.set_draw_color(*INK)
    pdf.set_font("Helvetica", "B", 10)
    names = (("Teacher",), ("Coordinator",), ("Chairperson", "Dept of AI and DS"))
    for number, lines in enumerate(names):
        x = 10 + number * 66
        pdf.line(x, y, x + 58, y)
        for row, text in enumerate(lines):
            pdf.set_xy(x, y + 1 + row * 5)
            pdf.cell(58, 5, text, align="C")
    pdf.set_draw_color(0)
    pdf.set_xy(10, y + 12)


def result_sheet(course, quiz, teacher, rows):
    pdf = new_pdf()
    draw_result_sheet(pdf, course, quiz, teacher, rows)
    return bytes(pdf.output())


def draw_solved_quiz(pdf, course, quiz, teacher, row):
    """One student's answers with the marks for each question."""
    answers = answers_of(row)
    waiting = bool(row.get("pending"))
    banner(pdf, "Solved Quiz")
    marks = "Not checked yet" if waiting else f"{row['score']}/{row['total']} ({percent_of(row['score'], row['total'])}%)"
    details(pdf, course_details(course) + (("Teacher", teacher),),
            (("Student", row["name"]), ("Registration no.", row["username"].upper()), ("Quiz", quiz["title"]),
             ("Marks", marks), ("Grade", "-" if waiting else grade_of(row["score"], row["total"]))))
    for number, item in enumerate(answers, 1):
        if pdf.will_page_break(30):
            pdf.add_page()
        got = "__" if item["awarded"] is None else item["awarded"]
        # When the total was reduced, show only each question's maximum so the sheet stays consistent.
        shown = item["marks"] if row.get("penalty") else f"{got}/{item['marks']}"
        line(pdf, f"Q{number}. {item['q']}  [{shown}]", "B")
        if item["kind"] == "short":
            line(pdf, "Answer: " + (item["text"] or "not answered"), indent=6)
        else:
            for index, option in enumerate(item["options"]):
                notes = [word for word, yes in (("student's answer", index == item["chosen"]),
                                                ("correct", index == item["answer"])) if yes]
                line(pdf, f"{'ABCD'[index]}) {option}" + (f"   ({', '.join(notes)})" if notes else ""),
                     "B" if notes else "", indent=6)
            if item["chosen"] is None:
                line(pdf, "Not answered", "I", indent=6)
        pdf.ln(2)
    if pdf.will_page_break(20):
        pdf.add_page()
    pdf.ln(8)
    line(pdf, "Teacher signature: ______________________")


def solved_quiz(course, quiz, teacher, row):
    pdf = new_pdf()
    draw_solved_quiz(pdf, course, quiz, teacher, row)
    return bytes(pdf.output())


def course_file(course, quiz, teacher, questions, rows):
    """Everything about one quiz: question paper, result sheet and all solved quizzes."""
    pdf = new_pdf()
    marked = [r for r in rows if r["score"] is not None]
    banner(pdf, "Course File: Question Paper")
    details(pdf, course_details(course),
            (("Teacher", teacher), ("Quiz", quiz["title"]), ("Time allowed", f"{quiz['minutes']} minutes"),
             ("Total marks", sum(q["marks"] for q in questions))))
    line(pdf, f"Students in class: {len(rows)}. Attempted: {len(marked)}. Absent: {len(rows) - len(marked)}. "
              f"Printed on {today()}.")
    line(pdf, "Contents: question paper with answer key, result sheet, then each student's solved quiz.")
    pdf.ln(3)
    for number, item in enumerate(questions, 1):
        if pdf.will_page_break(30):
            pdf.add_page()
        line(pdf, f"Q{number}. {item['text']}  [{item['marks']}]", "B")
        if item["kind"] == "short":
            line(pdf, "Model answer: " + (item["model"] or "-"), "I", indent=6)
        else:
            for index, option in enumerate(item["options"]):
                right = index == item["answer"]
                line(pdf, f"{'ABCD'[index]}) {option}" + ("   (correct)" if right else ""),
                     "B" if right else "", indent=6)
        pdf.ln(2)
    draw_result_sheet(pdf, course, quiz, teacher, rows)
    for row in marked:
        draw_solved_quiz(pdf, course, quiz, teacher, row)
    return bytes(pdf.output())
