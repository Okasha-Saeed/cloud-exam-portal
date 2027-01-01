"""PDF result sheet for one quiz."""
from datetime import datetime, timedelta, timezone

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
    details(pdf, course_details(course), (("Teacher", teacher), ("Quiz", quiz["title"]),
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
                marks, grade = f"{row['score']}/{row['total']}", grade_of(row["score"], row["total"])
            table.row((str(number), clean(row["name"]), clean(row["username"].upper()), marks, grade))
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
    pdf.set_xy(10, y + 20)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, "Grades: A 80-100%, B 60-79%, C 40-59%, D 30-39%, F below 30% (fail, repeat)",
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(12)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, "Teacher signature: ______________________")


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
