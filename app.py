import json
import os
import random
import secrets
import time

from flask import Flask, abort, flash, g, redirect, render_template, request, send_file, session, url_for
from jinja2 import DictLoader
from werkzeug.security import check_password_hash, generate_password_hash

import db
from core import (CLASSES, PARTY_PERCENT, WARNING_REASONS, WARNINGS_PER_MARK, add_warning, answers_of, find, grade, grade_of, login_required, percent_of,
                  questions_of)
from pages import PAGES
from staff import staff

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(MAX_CONTENT_LENGTH=1024 * 1024, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=bool(os.environ.get("VERCEL")))
app.jinja_loader = DictLoader(PAGES)
app.teardown_appcontext(db.close)
app.register_blueprint(staff)


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


app.jinja_env.globals.update(csrf_token=csrf_token, CLASSES=CLASSES, grade_of=grade_of,
                             percent_of=percent_of)
app.jinja_env.filters["clock"] = lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"

PUBLIC_FILES = ("health", "style", "favicon", "fireworks")


@app.before_request
def check_request():
    if request.method == "POST":
        sent = request.form.get("csrf", "")
        if not sent or not secrets.compare_digest(sent, session.get("csrf", "")):
            abort(400, "The form expired. Go back, refresh the page and try again.")
    g.user = None
    if request.endpoint in PUBLIC_FILES or "user_id" not in session:
        return None
    user = db.one("SELECT * FROM users WHERE id = ?", (session["user_id"],))
    # A password reset signs the account out everywhere.
    if not user or session.get("v") != user["password_hash"][-16:]:
        session.clear()
        return None
    g.user = user
    if user["must_change"] and request.endpoint not in ("new_password", "logout"):
        return redirect(url_for("new_password"))
    return None


def sign_in(user_id):
    user = find("users", user_id)
    session.clear()
    session["user_id"] = user_id
    session["v"] = user["password_hash"][-16:]


def has_admin():
    return bool(db.one("SELECT id FROM users WHERE role = 'admin'"))


# ---------- accounts ----------

@app.route("/")
def home():
    if g.user:
        return redirect({"admin": "/admin", "teacher": "/teacher"}.get(g.user["role"], "/courses"))
    return render_template("home.html", first_run=not has_admin())


@app.route("/setup", methods=["GET", "POST"])
def setup():
    """Create the one admin account. Closed as soon as an admin exists."""
    if has_admin():
        abort(404)
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()[:30]
        password = request.form.get("password", "")
        given = request.form.get("code", "").strip().encode()
        codes = [os.environ.get(name, "") for name in ("ADMIN_CODE", "TEACHER_CODE")]
        if not any(code and secrets.compare_digest(given, code.encode()) for code in codes):
            flash("That setup code is not correct.")
        elif not username or len(password) < 8 or password != request.form.get("confirm"):
            flash("Enter a username, and the same password twice (8 characters or more).")
        else:
            row = db.one("INSERT INTO users (username, name, password_hash, role) VALUES (?,?,?,'admin') "
                         "ON CONFLICT (username) DO NOTHING RETURNING id",
                         (username, "Admin", generate_password_hash(password)))
            db.commit()
            if row:
                sign_in(row["id"])
                return redirect("/admin")
            flash("That username is taken. Choose another one.")
    return render_template("setup.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = db.one("SELECT * FROM users WHERE username = ?",
                      (request.form.get("username", "").strip().lower(),))
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            sign_in(user["id"])
            return redirect(url_for("home"))
        flash("Wrong registration number, username or password.")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/new-password", methods=["GET", "POST"])
@login_required()
def new_password():
    if not g.user["must_change"]:
        return redirect(url_for("home"))
    if request.method == "POST":
        password = request.form.get("password", "")
        if len(password) < 8 or password != request.form.get("confirm"):
            flash("Enter the same password twice, 8 characters or more.")
        elif check_password_hash(g.user["password_hash"], password):
            flash("Choose a password different from the one the admin gave you.")
        else:
            db.run("UPDATE users SET password_hash = ?, must_change = 0, reset_done = 0 WHERE id = ?",
                   (generate_password_hash(password), g.user["id"]))
            db.commit()
            sign_in(g.user["id"])
            return redirect(url_for("home"))
    return render_template("new_password.html")


@app.route("/forgot", methods=["GET", "POST"])
def forgot():
    """Send a reset request to the admin, or check what happened to it."""
    status = None
    if request.method == "POST":
        user = db.one("SELECT * FROM users WHERE username = ? AND role != 'admin'",
                      (request.form.get("username", "").strip().lower(),))
        if request.form.get("action") == "check":
            if user and user["reset_done"]:
                status = ("Your password has been reset. Get the temporary password from your admin, "
                          "then log in.")
            elif user and user["reset_at"]:
                status = "Your request is waiting for the admin."
            else:
                status = "There is no reset request for this account."
        else:
            if user:
                db.run("UPDATE users SET reset_at = ?, reset_done = 0 WHERE id = ?",
                       (time.time(), user["id"]))
                db.commit()
            status = "If this account exists, your request has reached the admin."
    return render_template("forgot.html", status=status)


# ---------- student ----------

def course_for_student(course_id):
    course = find("courses", course_id)
    if course["class_code"] != g.user["class_code"]:
        abort(404)
    return course


@app.route("/courses")
@login_required("student")
def courses():
    rows = db.run("SELECT c.id, c.code, c.name, t.name AS teacher, "
                  "(SELECT COUNT(*) FROM quizzes z WHERE z.course_id = c.id AND z.is_open = 1 "
                  " AND NOT EXISTS (SELECT 1 FROM attempts a WHERE a.quiz_id = z.id AND a.user_id = ? "
                  " AND a.finished IS NOT NULL)) AS waiting, "
                  "(SELECT COUNT(*) FROM attempts a JOIN quizzes z ON z.id = a.quiz_id WHERE z.course_id = c.id "
                  " AND a.user_id = ? AND a.finished IS NOT NULL AND a.pending = 0 AND a.seen = 0) AS fresh "
                  "FROM courses c LEFT JOIN users t ON t.id = c.teacher_id "
                  "WHERE c.class_code = ? ORDER BY c.code", (g.user["id"], g.user["id"], g.user["class_code"]))
    return render_template("courses.html", courses=rows)


@app.route("/course/<int:course_id>")
@login_required("student")
def course(course_id):
    row = course_for_student(course_id)
    teacher = db.one("SELECT name FROM users WHERE id = ?", (row["teacher_id"],))
    mine = {a["quiz_id"]: a for a in db.run(
        "SELECT a.* FROM attempts a JOIN quizzes z ON z.id = a.quiz_id "
        "WHERE a.user_id = ? AND z.course_id = ?", (g.user["id"], course_id))}
    quizzes = db.run("SELECT z.*, (SELECT COUNT(*) FROM questions q WHERE q.quiz_id = z.id) AS total "
                     "FROM quizzes z WHERE z.course_id = ? ORDER BY z.id", (course_id,))
    waiting, done = [], []
    for quiz in quizzes:
        attempt_row = mine.get(quiz["id"])
        if attempt_row and attempt_row["finished"] is not None:
            done.append((quiz, attempt_row))
        elif attempt_row or (quiz["is_open"] and quiz["total"]):
            waiting.append(quiz)
    # A new result is counted only after the student has opened it.
    score, total = (sum(a[key] for _, a in done if a["seen"] and not a["pending"]) for key in ("score", "total"))
    return render_template("course.html", teacher=teacher, course=row, waiting=waiting, done=done,
                           score=score, total=total)


@app.route("/quiz/<int:quiz_id>/start", methods=["POST"])
@login_required("student")
def start(quiz_id):
    quiz = find("quizzes", quiz_id)
    course_for_student(quiz["course_id"])
    old = db.one("SELECT * FROM attempts WHERE user_id = ? AND quiz_id = ?", (g.user["id"], quiz_id))
    if old:  # one attempt only; an unfinished one is continued
        return redirect(url_for("attempt", attempt_id=old["id"]))
    if not quiz["is_open"] or not questions_of(quiz_id):
        abort(404)
    row = db.one("INSERT INTO attempts (user_id, quiz_id, started) VALUES (?,?,?) RETURNING id",
                 (g.user["id"], quiz_id, time.time()))
    db.commit()
    return redirect(url_for("attempt", attempt_id=row["id"]))


@app.route("/attempt/<int:attempt_id>", methods=["GET", "POST"])
@login_required("student")
def attempt(attempt_id):
    row = db.one("SELECT * FROM attempts WHERE id = ? AND user_id = ?", (attempt_id, g.user["id"]))
    if not row:
        abort(404)
    if row["finished"] is not None:
        return redirect(url_for("result", attempt_id=attempt_id))
    if request.method == "POST":
        grade(row, request.form)
        return redirect(url_for("result", attempt_id=attempt_id))
    quiz = find("quizzes", row["quiz_id"])
    if row["opened"]:  # coming back to the page counts as leaving the quiz
        add_warning(row, "reopened")
    else:
        db.run("UPDATE attempts SET opened = 1 WHERE id = ?", (attempt_id,))
        db.commit()
    # The server keeps the clock, so refreshing the page does not add time.
    left = max(0, int(quiz["minutes"] * 60 - (time.time() - row["started"])))
    return render_template("quiz.html", quiz=quiz, questions=shuffled(quiz["id"], attempt_id), left=left,
                           attempt_id=attempt_id, warnings=row["warnings"] or 0)


def shuffled(quiz_id, attempt_id):
    """Each attempt gets its own order of MCQs and options; written questions stay at the end.

    Option values keep their original numbers, so marking does not depend on the order.
    """
    mix = random.Random(f"quiz-{quiz_id}-attempt-{attempt_id}")
    questions = questions_of(quiz_id)
    mcqs = [q for q in questions if q["kind"] != "short"]
    mix.shuffle(mcqs)
    for item in mcqs:
        item["choices"] = list(enumerate(item["options"]))
        mix.shuffle(item["choices"])
    return mcqs + [q for q in questions if q["kind"] == "short"]


@app.route("/attempt/<int:attempt_id>/warning", methods=["POST"])
@login_required("student")
def warning(attempt_id):
    row = db.one("SELECT * FROM attempts WHERE id = ? AND user_id = ? AND finished IS NULL",
                 (attempt_id, g.user["id"]))
    reason = request.form.get("reason")
    if not row or reason not in ("hidden", "blur"):
        abort(404)
    count = add_warning(row, reason)
    return {"warnings": count, "cut": count // WARNINGS_PER_MARK}


def cheer(percent):
    """A badge and a line that matches the student's marks."""
    bands = (
        (100, "Perfect score", "Flawless! Every answer is correct. You set the bar today."),
        (90, "Outstanding", "Superb work! You are right at the top. Keep this level."),
        (80, "Star performer", "Brilliant! You really know this topic. Keep shining."),
        (70, "Very good", "So close to the top. Fix one or two weak points and 80% is yours."),
        (60, "Good effort", "Nice work. Revise the questions you missed and you will climb fast."),
        (50, "On your way", "You are on the right track. A little daily revision will lift your marks."),
        (30, "Keep going", "You already know some of this. Revise, ask your teacher, and aim higher."),
        (0, "Fresh start", "Marks do not define you. Talk to your teacher and start revising today."),
    )
    return next((badge, line) for least, badge, line in bands if percent >= least)


@app.route("/result/<int:attempt_id>")
@login_required()
def result(attempt_id):
    row = db.one("SELECT a.*, u.name, z.title, z.is_open, z.course_id, c.teacher_id "
                 "FROM attempts a JOIN users u ON u.id = a.user_id "
                 "JOIN quizzes z ON z.id = a.quiz_id JOIN courses c ON c.id = z.course_id "
                 "WHERE a.id = ?", (attempt_id,))
    if not row or row["finished"] is None:
        abort(404)
    mine = row["user_id"] == g.user["id"]
    teaches = g.user["role"] == "teacher" and row["teacher_id"] == g.user["id"]
    if not mine and not teaches:
        abort(404)
    data = json.loads(row["review"])
    percent = percent_of(row["score"], row["total"])
    badge, message = cheer(percent)
    first = mine and not row["pending"] and not row["seen"]
    if first:
        db.run("UPDATE attempts SET seen = 1 WHERE id = ?", (attempt_id,))
        db.commit()
    return render_template(
        "result.html", a=row, late=data["late"],
        warning_log=[(seconds, WARNING_REASONS.get(why, why))
                     for seconds, why in json.loads(row["warning_log"] or "[]")], percent=percent, mine=mine, badge=badge,
        message=message, first=first, party=mine and percent >= PARTY_PERCENT and not row["pending"],
        took=row["finished"] - row["started"], grade=grade_of(row["score"], row["total"]),
        # Students see the answers only after the teacher closes the quiz.
        review=answers_of(row) if teaches or not row["is_open"] else None, teaches=teaches,
        back=f"/teacher/quiz/{row['quiz_id']}/results" if teaches
        else f"/course/{row['course_id']}")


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
