import csv
import io
import json
import os
import re
import secrets
import time
from functools import wraps

from flask import (Flask, Response, abort, flash, g, redirect, render_template, request,
                   send_file, session, url_for)
from jinja2 import DictLoader
from werkzeug.security import check_password_hash, generate_password_hash

import db
from pages import PAGES
from questions import QUESTIONS

GRACE_SECONDS = 15  # allows for a slow network when the timer submits the form
PARTY_PERCENT = 80  # marks from here up get fireworks
CLASSES = {"DS-1": "DS, 1st semester", "DS-3": "DS, 3rd semester", "DS-5": "DS, 5th semester",
           "DS-7": "DS, 7th semester", "AI-A": "AI, section A", "AI-B": "AI, section B"}
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(MAX_CONTENT_LENGTH=200 * 1024, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=bool(os.environ.get("VERCEL")))
app.jinja_loader = DictLoader(PAGES)
app.teardown_appcontext(db.close)


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


app.jinja_env.globals.update(csrf_token=csrf_token, CLASSES=CLASSES)
app.jinja_env.filters["clock"] = lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"


@app.before_request
def check_request():
    if request.method == "POST":
        sent = request.form.get("csrf", "")
        if not secrets.compare_digest(sent, session.get("csrf", "")) or not sent:
            abort(400, "The form expired. Go back, refresh the page and try again.")
    g.user = None
    if request.endpoint not in ("health", "style", "favicon", "fireworks") and "user_id" in session:
        g.user = db.one("SELECT id, username, name, role, class_code, subject FROM users WHERE id = ?",
                        (session["user_id"],))
    # Accounts made before classes and subjects existed fill them in once.
    if g.user and request.endpoint not in ("profile", "logout", "fireworks"):
        if not g.user["class_code" if g.user["role"] == "student" else "subject"]:
            return redirect(url_for("profile"))


def login_required(role=None):
    def wrap(view):
        @wraps(view)
        def inner(*args, **kwargs):
            if not g.user:
                return redirect(url_for("login"))
            if role and g.user["role"] != role:
                abort(403)
            return view(*args, **kwargs)
        return inner
    return wrap


def quiz_or_404(quiz_id):
    quiz = db.one("SELECT * FROM quizzes WHERE id = ?", (quiz_id,))
    if not quiz:
        abort(404)
    return quiz


def own_quiz(quiz_id):
    """A teacher may only open their own quizzes."""
    quiz = quiz_or_404(quiz_id)
    if quiz["teacher_id"] != g.user["id"]:
        abort(404)
    return quiz


def questions_of(quiz_id):
    rows = db.run("SELECT * FROM questions WHERE quiz_id = ? ORDER BY id", (quiz_id,))
    for row in rows:
        row["options"] = [row["a"], row["b"], row["c"], row["d"]]
    return rows


# ---------- accounts ----------

@app.route("/")
def home():
    if g.user:
        return redirect(url_for("teacher" if g.user["role"] == "teacher" else "quizzes"))
    return render_template("home.html")


def sign_in(user_id):
    session.clear()
    session["user_id"] = user_id


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        form = request.form
        role = "teacher" if form.get("role") == "teacher" else "student"
        name = form.get("name", "").strip()[:60]
        username = form.get("username" if role == "teacher" else "regno", "").strip().lower()
        password = form.get("password", "")
        subject = form.get("subject", "").strip()[:60] if role == "teacher" else None
        program = form.get("program", "")
        class_code = form.get("class_ds" if program == "DS" else "class_ai", "") if role == "student" else None
        error = None
        if not name or not re.fullmatch(r"[a-z0-9_/.-]{3,30}", username):
            error = "Enter your name and a number or username of 3 to 30 letters, digits or - _ / ."
        elif len(password) < 8:
            error = "The password needs at least 8 characters."
        elif role == "student" and (class_code not in CLASSES or not class_code.startswith(program + "-")):
            error = "Choose your program and your semester or section."
        elif role == "teacher" and not subject:
            error = "Enter the subject you teach."
        elif role == "teacher":
            wanted = os.environ.get("TEACHER_CODE", "")
            given = form.get("code", "").strip()
            if not (wanted and secrets.compare_digest(given.encode(), wanted.encode())):
                error = "That teacher code is not correct."
        if error:
            flash(error)
        else:
            row = db.one("INSERT INTO users (username, name, password_hash, role, class_code, subject) "
                         "VALUES (?,?,?,?,?,?) ON CONFLICT (username) DO NOTHING RETURNING id",
                         (username, name, generate_password_hash(password), role, class_code, subject))
            db.commit()
            if row:
                sign_in(row["id"])
                return redirect(url_for("home"))
            flash("That registration number or username already has an account.")
    return render_template("register.html")


@app.route("/profile", methods=["GET", "POST"])
@login_required()
def profile():
    if request.method == "POST":
        if g.user["role"] == "student" and request.form.get("class_code") in CLASSES:
            db.run("UPDATE users SET class_code = ? WHERE id = ?",
                   (request.form["class_code"], g.user["id"]))
        elif g.user["role"] == "teacher" and request.form.get("subject", "").strip():
            db.run("UPDATE users SET subject = ? WHERE id = ?",
                   (request.form["subject"].strip()[:60], g.user["id"]))
            # Quizzes made before teachers had their own dashboards.
            db.run("UPDATE quizzes SET teacher_id = ? WHERE teacher_id IS NULL", (g.user["id"],))
        db.commit()
        return redirect(url_for("home"))
    return render_template("profile.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = db.one("SELECT * FROM users WHERE username = ?",
                      (request.form.get("username", "").strip().lower(),))
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            sign_in(user["id"])
            return redirect(url_for("home"))
        flash("Wrong username or password.")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("home"))


# ---------- student ----------

@app.route("/quizzes")
@login_required("student")
def quizzes():
    available = db.run("SELECT z.id, z.title, z.minutes, t.name AS teacher, t.subject, "
                       "COUNT(q.id) AS total FROM quizzes z JOIN users t ON t.id = z.teacher_id "
                       "JOIN questions q ON q.quiz_id = z.id WHERE z.class_code = ? "
                       "GROUP BY z.id, z.title, z.minutes, t.name, t.subject "
                       "ORDER BY t.subject, z.id", (g.user["class_code"],))
    history = db.run("SELECT a.id, a.score, a.total, z.title, t.subject FROM attempts a "
                     "JOIN quizzes z ON z.id = a.quiz_id LEFT JOIN users t ON t.id = z.teacher_id "
                     "WHERE a.user_id = ? AND a.finished IS NOT NULL ORDER BY a.id DESC",
                     (g.user["id"],))
    return render_template("quizzes.html", quizzes=available, history=history)


@app.route("/quiz/<int:quiz_id>/start", methods=["POST"])
@login_required("student")
def start(quiz_id):
    quiz = quiz_or_404(quiz_id)
    if quiz["class_code"] != g.user["class_code"] or not questions_of(quiz_id):
        abort(404)
    open_one = db.one("SELECT * FROM attempts WHERE user_id = ? AND quiz_id = ? AND finished IS NULL",
                      (g.user["id"], quiz_id))
    if open_one and time.time() - open_one["started"] <= quiz["minutes"] * 60:
        return redirect(url_for("attempt", attempt_id=open_one["id"]))
    if open_one:
        grade(open_one, {})  # time ran out earlier
    row = db.one("INSERT INTO attempts (user_id, quiz_id, started) VALUES (?,?,?) RETURNING id",
                 (g.user["id"], quiz_id, time.time()))
    db.commit()
    return redirect(url_for("attempt", attempt_id=row["id"]))


def cheer(percent):
    """A badge and a line that matches the student's marks."""
    bands = (
        (100, "Perfect score", "Flawless! Every answer is correct. You set the bar today."),
        (90, "Outstanding", "Superb work! You are right at the top. Keep this level."),
        (80, "Star performer", "Brilliant! You really know this topic. Keep shining."),
        (70, "Very good", "So close to the top. Fix one or two weak points and 80% is yours."),
        (60, "Good effort", "Nice work. Revise the questions you missed and you will climb fast."),
        (50, "You passed", "You are on the right track. A little daily revision will lift your marks."),
        (30, "Keep going", "You already know some of this. Read the review, then try again. You can pass."),
        (0, "Fresh start", "Marks do not define you. Every attempt teaches something. Start with the review below."),
    )
    return next((badge, line) for least, badge, line in bands if percent >= least)


def grade(attempt_row, form):
    quiz = quiz_or_404(attempt_row["quiz_id"])
    now = time.time()
    limit = quiz["minutes"] * 60
    late = now - attempt_row["started"] > limit + GRACE_SECONDS
    rows = []
    for item in questions_of(quiz["id"]):
        value = form.get(f"q{item['id']}", "")
        chosen = int(value) if value in ("0", "1", "2", "3") and not late else None
        rows.append({"q": item["text"], "options": item["options"], "answer": item["answer"],
                     "chosen": chosen, "correct": chosen == item["answer"]})
    score = sum(row["correct"] for row in rows)
    db.run("UPDATE attempts SET finished = ?, score = ?, total = ?, review = ? "
           "WHERE id = ? AND finished IS NULL",
           (min(now, attempt_row["started"] + limit), score, len(rows),
            json.dumps({"late": late, "rows": rows}), attempt_row["id"]))
    db.commit()


@app.route("/attempt/<int:attempt_id>", methods=["GET", "POST"])
@login_required()
def attempt(attempt_id):
    row = db.one("SELECT * FROM attempts WHERE id = ? AND user_id = ?", (attempt_id, g.user["id"]))
    if not row:
        abort(404)
    if row["finished"] is not None:
        return redirect(url_for("result", attempt_id=attempt_id))
    if request.method == "POST":
        grade(row, request.form)
        return redirect(url_for("result", attempt_id=attempt_id))
    quiz = quiz_or_404(row["quiz_id"])
    # The server keeps the clock, so refreshing the page does not add time.
    left = max(0, int(quiz["minutes"] * 60 - (time.time() - row["started"])))
    return render_template("exam.html", quiz=quiz, questions=questions_of(quiz["id"]), left=left)


@app.route("/result/<int:attempt_id>")
@login_required()
def result(attempt_id):
    row = db.one("SELECT a.*, u.name, z.title, z.teacher_id FROM attempts a JOIN users u ON u.id = a.user_id "
                 "JOIN quizzes z ON z.id = a.quiz_id WHERE a.id = ?", (attempt_id,))
    if not row or row["finished"] is None:
        abort(404)
    if row["teacher_id" if g.user["role"] == "teacher" else "user_id"] != g.user["id"]:
        abort(404)
    data = json.loads(row["review"])
    percent = round(row["score"] * 100 / row["total"]) if row["total"] else 0
    mine = row["user_id"] == g.user["id"]
    badge, message = cheer(percent)
    return render_template("result.html", a=row, review=data["rows"], late=data["late"],
                           percent=percent, took=row["finished"] - row["started"], mine=mine,
                           badge=badge, message=message, party=mine and percent >= PARTY_PERCENT)


# ---------- teacher ----------

def clean_minutes(value):
    return min(180, max(1, int(value))) if value.isdigit() else 5


@app.route("/teacher", methods=["GET", "POST"])
@login_required("teacher")
def teacher():
    if request.method == "POST":
        title = request.form.get("title", "").strip()[:80]
        class_code = request.form.get("class_code", "")
        if title and class_code in CLASSES:
            row = db.one("INSERT INTO quizzes (title, minutes, teacher_id, class_code) VALUES (?,?,?,?) "
                         "ON CONFLICT DO NOTHING RETURNING id", (title, clean_minutes(request.form.get("minutes", "")),
                                          g.user["id"], class_code))
            db.commit()
            if row:
                return redirect(url_for("edit_quiz", quiz_id=row["id"]))
            flash("A quiz with that title already exists.")
        else:
            flash("Enter a title and choose a class.")
    rows = db.run("SELECT z.id, z.title, z.minutes, z.class_code, "
                  "(SELECT COUNT(*) FROM questions q WHERE q.quiz_id = z.id) AS total, "
                  "(SELECT COUNT(*) FROM attempts a WHERE a.quiz_id = z.id AND a.finished IS NOT NULL) AS taken "
                  "FROM quizzes z WHERE z.teacher_id = ? ORDER BY z.id DESC", (g.user["id"],))
    students = {r["class_code"]: r["n"] for r in db.run(
        "SELECT class_code, COUNT(*) AS n FROM users WHERE role = 'student' GROUP BY class_code")}
    picked = request.args.get("class") if request.args.get("class") in CLASSES else None
    cards = [{"code": code, "label": label, "students": students.get(code, 0),
              "quizzes": sum(r["class_code"] == code for r in rows),
              "taken": sum(r["taken"] for r in rows if r["class_code"] == code)}
             for code, label in CLASSES.items()]
    shown = [r for r in rows if not picked or r["class_code"] == picked]
    return render_template("teacher.html", quizzes=shown, cards=cards, picked=picked)


def read_csv(upload):
    """Return (questions, error). Columns: question, A, B, C, D, correct letter."""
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
        row = row[:6]
        if len(row) < 6 or not all(row) or row[5].upper() not in ("A", "B", "C", "D"):
            return [], f"Question {number} is not complete. It needs a question, four options and A, B, C or D."
        found.append((row[0], row[1:5], "ABCD".index(row[5].upper())))
    return found, None


@app.route("/teacher/quiz/<int:quiz_id>", methods=["GET", "POST"])
@login_required("teacher")
def edit_quiz(quiz_id):
    quiz = own_quiz(quiz_id)
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            text = request.form.get("text", "").strip()
            options = [request.form.get(f"o{i}", "").strip() for i in range(4)]
            answer = request.form.get("answer", "")
            if text and all(options) and answer in ("0", "1", "2", "3"):
                db.add_question(quiz_id, text, options, int(answer))
                flash("Question added.")
            else:
                flash("Fill in the question, all four options and the correct answer.")
        elif action == "upload" and "file" in request.files:
            found, error = read_csv(request.files["file"])
            for item in found:
                db.add_question(quiz_id, *item)
            flash(error or f"{len(found)} questions uploaded.")
        elif action == "time" and request.form.get("class_code") in CLASSES:
            db.run("UPDATE quizzes SET minutes = ?, class_code = ? WHERE id = ?",
                   (clean_minutes(request.form.get("minutes", "")), request.form["class_code"], quiz_id))
            flash("Quiz settings saved.")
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
            return redirect(url_for("teacher"))
        db.commit()
        return redirect(url_for("edit_quiz", quiz_id=quiz_id))
    return render_template("edit.html", quiz=quiz, questions=questions_of(quiz_id))


@app.route("/teacher/quiz/<int:quiz_id>/results")
@login_required("teacher")
def results(quiz_id):
    quiz = own_quiz(quiz_id)
    rows = db.run("SELECT a.*, u.name, u.username, u.class_code FROM attempts a JOIN users u ON u.id = a.user_id "
                  "WHERE a.quiz_id = ? AND a.finished IS NOT NULL ORDER BY a.id DESC", (quiz_id,))
    bands = [["0-24%", 0], ["25-49%", 0], ["50-74%", 0], ["75-100%", 0]]
    per_question = {}
    for row in rows:
        row["percent"] = round(row["score"] * 100 / row["total"]) if row["total"] else 0
        row["took"] = row["finished"] - row["started"]
        bands[min(3, row["percent"] // 25)][1] += 1
        for item in json.loads(row["review"])["rows"]:
            stats = per_question.setdefault(item["q"], [0, 0])
            stats[0] += item["correct"]
            stats[1] += 1
    hardest = sorted(((q, round(right * 100 / seen)) for q, (right, seen) in per_question.items()),
                     key=lambda pair: pair[1])
    count = len(rows)
    return render_template(
        "results.html", quiz=quiz, rows=rows, bands=bands, hardest=hardest, count=count,
        most=max([n for _, n in bands] + [1]),
        average=round(sum(r["percent"] for r in rows) / count) if count else 0,
        average_time=sum(r["took"] for r in rows) / count if count else 0)


@app.route("/sample.csv")
def sample():
    text = ("question,A,B,C,D,correct\n"
            "What does SaaS stand for?,Software as a Service,Storage as a Service,"
            "Server as a Service,Security as a Service,A\n"
            "Which command uploads commits?,git add,git push,git pull,git log,B\n")
    return Response(text, mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=sample-quiz.csv"})


# ---------- files and health ----------

@app.route("/style.css")
def style():
    return send_file(os.path.join(BASE_DIR, "style.css"))


@app.route("/fireworks.js")
def fireworks():
    return send_file(os.path.join(BASE_DIR, "fireworks.js"), mimetype="text/javascript")


@app.route("/favicon.svg")
@app.route("/favicon.ico")
def favicon():
    return send_file(os.path.join(BASE_DIR, "favicon.svg"), mimetype="image/svg+xml")


@app.route("/health")
def health():
    return "OK"


if __name__ == "__main__":
    app.run(debug=True)
