"""Admin and teacher pages."""
import csv
import io
import json
import re
import secrets

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request
from werkzeug.security import generate_password_hash

import db
from core import (CLASSES, apply_penalty, answers_of, finalize_expired, find, login_required, percent_of, questions_of, totals)
from questions import QUESTIONS
from roster import read_roster
from report import course_file, result_sheet, solved_quiz

staff = Blueprint("staff", __name__)
USERNAME = re.compile(r"[a-z0-9_/.-]{3,30}")


def field(name, limit=80):
    return request.form.get(name, "").strip()[:limit]


def teachers():
    return db.run("SELECT * FROM users WHERE role = 'teacher' ORDER BY name")


def teacher_id_from_form():
    chosen = request.form.get("teacher_id", type=int)
    return chosen if chosen in [t["id"] for t in teachers()] else None


def set_password(user, password):
    """Admin reset. Students must then choose their own password; teachers keep this one."""
    if len(password) < 8:
        flash("The password needs at least 8 characters.")
        return
    db.run("UPDATE users SET password_hash = ?, must_change = ?, reset_done = 1, reset_at = NULL "
           "WHERE id = ?", (generate_password_hash(password), int(user["role"] == "student"), user["id"]))
    db.commit()
    flash(f"Password reset for {user['name']}. Give them the new password yourself.")


# ---------- admin ----------

@staff.route("/admin")
@login_required("admin")
def admin():
    asks = db.run("SELECT * FROM users WHERE reset_at IS NOT NULL ORDER BY reset_at")
    students = {r["class_code"]: r["n"] for r in db.run(
        "SELECT class_code, COUNT(*) AS n FROM users WHERE role = 'student' GROUP BY class_code")}
    subjects = {r["class_code"]: r["n"] for r in db.run(
        "SELECT class_code, COUNT(*) AS n FROM courses GROUP BY class_code")}
    return render_template("admin.html", asks=asks, students=students, subjects=subjects,
                           teacher_count=len(teachers()))


@staff.route("/admin/reset/<int:user_id>", methods=["POST"])
@login_required("admin")
def reset(user_id):
    user = find("users", user_id)
    if user["role"] == "admin":
        abort(404)
    set_password(user, request.form.get("password", ""))
    back = request.form.get("back", "")
    return redirect(back if re.fullmatch(r"/admin(/teachers|/class/[A-Z]{2}-[0-9A-Z])?", back) else "/admin")


@staff.route("/admin/teachers", methods=["GET", "POST"])
@login_required("admin")
def admin_teachers():
    if request.method == "POST":
        if request.form.get("action") == "delete":
            who = find("users", request.form.get("id", type=int))
            if who["role"] == "teacher":
                db.run("UPDATE courses SET teacher_id = NULL WHERE teacher_id = ?", (who["id"],))
                db.run("DELETE FROM users WHERE id = ?", (who["id"],))
                flash("Teacher removed. Their courses have no teacher now.")
        else:
            name, username, password = field("name", 60), field("username", 30).lower(), field("password", 100)
            if not name or not USERNAME.fullmatch(username) or 0 < len(password) < 8:
                flash("Enter a name and a username (3 to 30 letters or digits). A password needs 8 or more.")
            else:
                # Without a password nobody can log in until the admin sets one with Reset password.
                row = db.one("INSERT INTO users (username, name, password_hash, role) "
                             "VALUES (?,?,?,'teacher') ON CONFLICT (username) DO NOTHING RETURNING id",
                             (username, name, generate_password_hash(password or secrets.token_urlsafe(32))))
                note = ("Tell them the username and password." if password
                        else "Set a password with Reset password before they log in.")
                flash(f"Teacher {name} added. {note}" if row else "That username is already used.")
        db.commit()
        return redirect("/admin/teachers")
    rows = teachers()
    for row in rows:
        row["courses"] = db.run("SELECT * FROM courses WHERE teacher_id = ? ORDER BY class_code", (row["id"],))
    return render_template("admin_teachers.html", teachers=rows)


@staff.route("/admin/class/<code>", methods=["GET", "POST"])
@login_required("admin")
def admin_class(code):
    if code not in CLASSES:
        abort(404)
    if request.method == "POST":
        action = request.form.get("action")
        if action == "course":
            number, name = field("code", 20).upper(), field("name")
            if number and name:
                row = db.one("INSERT INTO courses (class_code, code, name, teacher_id) VALUES (?,?,?,?) "
                             "ON CONFLICT (class_code, code) DO NOTHING RETURNING id",
                             (code, number, name, teacher_id_from_form()))
                flash("Course added." if row else "This class already has that course code.")
        elif action == "assign":
            db.run("UPDATE courses SET teacher_id = ? WHERE id = ? AND class_code = ?",
                   (teacher_id_from_form(), request.form.get("id", type=int), code))
            flash("Teacher saved.")
        elif action == "delete_course":
            row = find("courses", request.form.get("id", type=int))
            if row["class_code"] == code:
                db.run("DELETE FROM quizzes WHERE course_id = ?", (row["id"],))
                db.run("DELETE FROM courses WHERE id = ?", (row["id"],))
                flash("Course and its quizzes deleted.")
        elif action == "students":
            add_students(code)
        elif action == "remove":
            who = find("users", request.form.get("id", type=int))
            if who["role"] == "student" and who["class_code"] == code:
                db.run("DELETE FROM attempts WHERE user_id = ?", (who["id"],))
                db.run("DELETE FROM users WHERE id = ?", (who["id"],))
                flash("Student removed.")
        db.commit()
        return redirect(f"/admin/class/{code}")
    courses = db.run("SELECT * FROM courses WHERE class_code = ? ORDER BY code", (code,))
    students = db.run("SELECT * FROM users WHERE role = 'student' AND class_code = ? ORDER BY username", (code,))
    return render_template("admin_class.html", code=code, courses=courses, students=students,
                           teachers=teachers())


def add_students(code):
    """Add students to a class from an uploaded file and/or typed lines (name, registration number)."""
    password = request.form.get("password", "")
    if len(password) < 8:
        flash("The temporary password needs at least 8 characters.")
        return
    pairs, skipped = [], []
    upload = request.files.get("roster")
    if upload and upload.filename:
        pairs, error = read_roster(upload)
        if error:
            flash(error)
            return
    for line in request.form.get("list", "").splitlines():
        if line.strip():
            name, _, number = line.replace("\t", ",").rpartition(",")
            if name.strip() and USERNAME.fullmatch(number.strip().lower()):
                pairs.append((name.strip(), number.strip().lower()))
            else:
                skipped.append(line.strip()[:40])
    if not pairs and not skipped:
        flash("Choose a file or type at least one student.")
        return
    if len(pairs) > 200:
        flash("Add at most 200 students at a time.")
        return
    added = 0
    for name, number in pairs:
        if db.one("SELECT id FROM users WHERE username = ?", (number,)):
            skipped.append(number.upper() + " (already added)")
            continue
        row = db.one("INSERT INTO users (username, name, password_hash, role, class_code, must_change) "
                     "VALUES (?,?,?,'student',?,1) ON CONFLICT (username) DO NOTHING RETURNING id",
                     (number, name[:60], generate_password_hash(password), code))
        added += bool(row)
    more = f" and {len(skipped) - 5} more" if len(skipped) > 5 else ""
    flash(f"{added} students added." + (" Skipped: " + "; ".join(skipped[:5]) + more if skipped else ""))


# ---------- teacher ----------

def own_course(course_id):
    course = find("courses", course_id)
    if course["teacher_id"] != g.user["id"]:
        abort(404)
    return course


def own_quiz(quiz_id):
    quiz = find("quizzes", quiz_id)
    return quiz, own_course(quiz["course_id"])


def class_marks(quiz, course):
    """Every student of the class, with marks if they took this quiz."""
    finalize_expired(quiz)
    return db.run("SELECT u.name, u.username, a.id AS attempt_id, a.score, a.total, a.pending, a.started, a.warnings, a.penalty, "
                  "a.finished, a.review FROM users u LEFT JOIN attempts a ON a.user_id = u.id "
                  "AND a.quiz_id = ? AND a.finished IS NOT NULL "
                  "WHERE u.role = 'student' AND u.class_code = ? ORDER BY u.username",
                  (quiz["id"], course["class_code"]))


def clean_minutes(value):
    return min(180, max(1, int(value))) if value.isdigit() else 5


@staff.route("/teacher")
@login_required("teacher")
def teacher():
    rows = db.run("SELECT c.*, "
                  "(SELECT COUNT(*) FROM users u WHERE u.role = 'student' AND u.class_code = c.class_code) AS students, "
                  "(SELECT COUNT(*) FROM quizzes z WHERE z.course_id = c.id) AS quizzes "
                  "FROM courses c WHERE c.teacher_id = ? ORDER BY c.class_code, c.code", (g.user["id"],))
    return render_template("teacher.html", courses=rows)


@staff.route("/teacher/course/<int:course_id>", methods=["GET", "POST"])
@login_required("teacher")
def teacher_course(course_id):
    course = own_course(course_id)
    if request.method == "POST":
        title = field("title")
        if title:
            row = db.one("INSERT INTO quizzes (title, minutes, course_id, teacher_id, class_code) "
                         "VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING RETURNING id",
                         (title, clean_minutes(field("minutes")), course_id, g.user["id"],
                          course["class_code"]))
            db.commit()
            if row:
                return redirect(f"/teacher/quiz/{row['id']}")
            flash("A quiz with that title already exists.")
        return redirect(f"/teacher/course/{course_id}")
    quizzes = db.run("SELECT z.*, (SELECT COUNT(*) FROM questions q WHERE q.quiz_id = z.id) AS total "
                     "FROM quizzes z WHERE z.course_id = ? ORDER BY z.id", (course_id,))
    students = db.run("SELECT id, name, username FROM users WHERE role = 'student' AND class_code = ? "
                      "ORDER BY username", (course["class_code"],))
    for quiz in quizzes:
        finalize_expired(quiz)
    marks = {(a["user_id"], a["quiz_id"]): a for a in db.run(
        "SELECT a.* FROM attempts a JOIN quizzes z ON z.id = a.quiz_id "
        "WHERE z.course_id = ? AND a.finished IS NOT NULL", (course_id,))}
    return render_template("teacher_course.html", course=course, quizzes=quizzes, students=students,
                           marks=marks)


def clean_marks(value, default):
    return min(20, max(1, int(value))) if value.isdigit() else default


def read_csv(upload):
    """Return (questions, error). Columns: question, A, B, C, D, correct letter, marks.

    For a short question write SHORT as the correct letter; column A may hold a model answer.
    """
    try:
        text = upload.read().decode("utf-8-sig")
        rows = [[cell.strip() for cell in row] for row in csv.reader(io.StringIO(text)) if any(row)]
    except (UnicodeDecodeError, csv.Error):
        return [], "The file could not be read. Save it as CSV UTF-8."
    if rows and rows[0][0].lower() == "question":
        rows = rows[1:]
    if not rows or len(rows) > 200:
        return [], "The file needs between 1 and 200 questions."
    found = []
    for number, row in enumerate(rows, 1):
        row = (row + [""] * 7)[:7]
        answer = row[5].upper()
        if answer == "SHORT" and row[0]:
            found.append({"text": row[0], "options": ["", "", "", ""], "answer": 0, "kind": "short",
                          "marks": clean_marks(row[6], 2), "model": row[1]})
        elif answer in ("A", "B", "C", "D") and all(row[:5]):
            found.append({"text": row[0], "options": row[1:5], "answer": "ABCD".index(answer),
                          "marks": clean_marks(row[6], 1)})
        else:
            return [], (f"Question {number} is not complete. It needs a question and then either four "
                        "options with A, B, C or D, or the word SHORT.")
    return found, None


@staff.route("/teacher/quiz/<int:quiz_id>", methods=["GET", "POST"])
@login_required("teacher")
def edit_quiz(quiz_id):
    quiz, course = own_quiz(quiz_id)
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            text = field("text", 500)
            options = [field(f"o{i}", 200) for i in range(4)]
            answer = request.form.get("answer", "")
            if text and all(options) and answer in ("0", "1", "2", "3"):
                db.add_question(quiz_id, text, options, int(answer))
                flash("Question added.")
            else:
                flash("Fill in the question, all four options and the correct answer.")
        elif action == "short":
            text = field("text", 500)
            if text:
                db.add_question(quiz_id, text, ["", "", "", ""], 0, "short",
                                clean_marks(field("marks"), 2), field("model", 1000))
                flash("Short question added.")
            else:
                flash("Write the question first.")
        elif action == "upload" and "file" in request.files:
            found, error = read_csv(request.files["file"])
            for item in found:
                db.add_question(quiz_id, **item)
            flash(error or f"{len(found)} questions uploaded.")
        elif action == "time":
            db.run("UPDATE quizzes SET minutes = ? WHERE id = ?", (clean_minutes(field("minutes")), quiz_id))
            flash("Time limit saved.")
        elif action == "open":
            if quiz["is_open"] or questions_of(quiz_id):
                db.run("UPDATE quizzes SET is_open = ? WHERE id = ?", (int(not quiz["is_open"]), quiz_id))
                flash("Quiz closed." if quiz["is_open"] else "Quiz is now open for students.")
            else:
                flash("Add questions before opening the quiz.")
        elif action == "sample" and not questions_of(quiz_id):
            for item in QUESTIONS:
                db.add_question(quiz_id, item["q"], item["options"], item["answer"])
            flash(f"{len(QUESTIONS)} sample questions added.")
        elif action == "remove":
            db.run("DELETE FROM questions WHERE id = ? AND quiz_id = ?",
                   (request.form.get("question", type=int), quiz_id))
        elif action == "delete_quiz":
            db.run("DELETE FROM quizzes WHERE id = ?", (quiz_id,))
            db.commit()
            return redirect(f"/teacher/course/{course['id']}")
        db.commit()
        return redirect(f"/teacher/quiz/{quiz_id}")
    return render_template("edit.html", quiz=quiz, course=course, questions=questions_of(quiz_id))


@staff.route("/teacher/quiz/<int:quiz_id>/question/<int:question_id>", methods=["GET", "POST"])
@login_required("teacher")
def edit_question(quiz_id, question_id):
    quiz, course = own_quiz(quiz_id)
    item = next((q for q in questions_of(quiz_id) if q["id"] == question_id), None)
    if not item:
        abort(404)
    if quiz["is_open"]:
        flash("Close the quiz before editing its questions.")
        return redirect(f"/teacher/quiz/{quiz_id}")
    if request.method == "POST":
        text, marks = field("text", 500), clean_marks(field("marks"), item["marks"])
        if item["kind"] == "short":
            options, answer, model = item["options"], item["answer"], field("model", 1000)
        else:
            options = [field(f"o{i}", 300) for i in range(4)]
            answer, model = request.form.get("answer", type=int), item["model"]
        if not text or (item["kind"] != "short" and (not all(options) or answer not in (0, 1, 2, 3))):
            flash("Fill in the question, all four options and the correct answer.")
            return redirect(f"/teacher/quiz/{quiz_id}/question/{question_id}")
        db.run("UPDATE questions SET text = ?, a = ?, b = ?, c = ?, d = ?, answer = ?, marks = ?, model = ? "
               "WHERE id = ? AND quiz_id = ?", (text, *options, answer, marks, model, question_id, quiz_id))
        db.commit()
        flash("Question saved.")
        return redirect(f"/teacher/quiz/{quiz_id}")
    return render_template("qedit.html", quiz=quiz, item=item)


@staff.route("/teacher/quiz/<int:quiz_id>/results", methods=["GET", "POST"])
@login_required("teacher")
def results(quiz_id):
    quiz, course = own_quiz(quiz_id)
    if request.method == "POST":  # allow one student to take the quiz again
        db.run("DELETE FROM attempts WHERE id = ? AND quiz_id = ?",
               (request.form.get("attempt", type=int), quiz_id))
        db.commit()
        flash("That student can take the quiz again.")
        return redirect(f"/teacher/quiz/{quiz_id}/results")
    rows = class_marks(quiz, course)
    done = [r for r in rows if r["attempt_id"]]
    checked = [r for r in done if not r["pending"]]
    bands = [["F (below 30%)", 0], ["D (30-39%)", 0], ["C (40-59%)", 0], ["B (60-79%)", 0], ["A (80-100%)", 0]]
    per_question = {}
    for row in done:
        row["percent"] = percent_of(row["score"], row["total"])
        row["took"] = row["finished"] - row["started"]
        answers = answers_of(row)
        row["written"] = any(item["kind"] == "short" for item in answers)
        for item in answers:
            if item["awarded"] is not None:
                stats = per_question.setdefault(item["q"], [0, 0])
                stats[0] += item["awarded"]
                stats[1] += item["marks"]
    for row in checked:
        marks = row["score"] * 100 / row["total"] if row["total"] else 0
        bands[sum(marks >= least for least in (30, 40, 60, 80))][1] += 1
    hardest = sorted(((q, percent_of(right, seen)) for q, (right, seen) in per_question.items()),
                     key=lambda pair: pair[1])
    count = len(done)
    return render_template(
        "results.html", quiz=quiz, course=course, rows=rows, done=done, bands=bands, hardest=hardest,
        count=count, most=max([n for _, n in bands] + [1]),
        average=round(sum(r["percent"] for r in checked) / len(checked)) if checked else 0,
        waiting=count - len(checked),
        average_time=sum(r["took"] for r in done) / count if count else 0)


def own_attempt(attempt_id):
    row = find("attempts", attempt_id)
    if row["finished"] is None:
        abort(404)
    quiz, course = own_quiz(row["quiz_id"])
    return row, quiz, course, find("users", row["user_id"])


@staff.route("/teacher/attempt/<int:attempt_id>/mark", methods=["GET", "POST"])
@login_required("teacher")
def mark(attempt_id):
    row, quiz, course, student = own_attempt(attempt_id)
    answers = answers_of(row)
    if request.method == "POST":
        for number, item in enumerate(answers):
            value = request.form.get(f"m{number}", "")
            if item["kind"] == "short" and value.isdigit():
                item["awarded"] = min(item["marks"], int(value))
        score, total, pending = totals(answers)
        score, penalty = apply_penalty(score, row["warnings"])
        data = json.loads(row["review"])
        data["rows"] = answers
        changed = (score, pending) != (row["score"], row["pending"])
        db.run("UPDATE attempts SET score = ?, total = ?, pending = ?, penalty = ?, review = ?, seen = ? "
               "WHERE id = ?", (score, total, pending, penalty, json.dumps(data),
                                0 if changed else row["seen"], attempt_id))
        db.commit()
        flash(f"Marks saved for {student['name']}.")
        return redirect(f"/teacher/quiz/{quiz['id']}/results")
    return render_template("mark.html", quiz=quiz, student=student, answers=answers)


def download(data, name):
    name = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-") or "quiz"
    return Response(data, mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename={name}.pdf"})


@staff.route("/teacher/attempt/<int:attempt_id>/pdf")
@login_required("teacher")
def attempt_pdf(attempt_id):
    row, quiz, course, student = own_attempt(attempt_id)
    one = {**row, "name": student["name"], "username": student["username"]}
    return download(solved_quiz(course, quiz, g.user["name"], one),
                    f"{course['code']}-{quiz['title']}-{student['username']}")


@staff.route("/teacher/quiz/<int:quiz_id>/course-file")
@login_required("teacher")
def course_file_pdf(quiz_id):
    quiz, course = own_quiz(quiz_id)
    rows = class_marks(quiz, course)
    return download(course_file(course, quiz, g.user["name"], questions_of(quiz_id), rows),
                    f"{course['code']}-{quiz['title']}-course-file")


@staff.route("/teacher/quiz/<int:quiz_id>/pdf")
@login_required("teacher")
def pdf(quiz_id):
    quiz, course = own_quiz(quiz_id)
    data = result_sheet(course, quiz, g.user["name"], class_marks(quiz, course))
    name = re.sub(r"[^A-Za-z0-9]+", "-", f"{course['code']}-{quiz['title']}").strip("-") or "result"
    return Response(data, mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename={name}.pdf"})


@staff.route("/sample.csv")
def sample():
    text = ("question,A,B,C,D,correct\n"
            "What does SaaS stand for?,Software as a Service,Storage as a Service,"
            "Server as a Service,Security as a Service,A\n"
            "Which command uploads commits?,git add,git push,git pull,git log,B\n"
            "Define cloud computing.,Computing services delivered over the internet on demand,,,,SHORT,3\n")
    return Response(text, mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=sample-quiz.csv"})
