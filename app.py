import csv
import io
import json
import os
import secrets
import time
from functools import wraps

from flask import (Flask, Response, abort, flash, g, redirect, render_template, request,
                   send_file, session, url_for)
from jinja2 import DictLoader
from werkzeug.security import check_password_hash, generate_password_hash

import db
from pages import PAGES

GRACE_SECONDS = 15  # allows for a slow network when the timer submits the form
PARTY_PERCENT = 80  # marks from here up get fireworks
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


app.jinja_env.globals["csrf_token"] = csrf_token
app.jinja_env.filters["clock"] = lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"


@app.before_request
def check_request():
    if request.method == "POST":
        sent = request.form.get("csrf", "")
        if not secrets.compare_digest(sent, session.get("csrf", "")) or not sent:
            abort(400, "The form expired. Go back, refresh the page and try again.")
    g.user = None
    if request.endpoint not in ("health", "style", "favicon", "fireworks") and "user_id" in session:
        g.user = db.one("SELECT id, username, name, role FROM users WHERE id = ?",
                        (session["user_id"],))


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
        name = request.form.get("name", "").strip()[:60]
        username = request.form.get("username", "").strip().lower()[:30]
        password = request.form.get("password", "")
        code = request.form.get("code", "").strip()
        teacher_code = os.environ.get("TEACHER_CODE", "")
        if not name or not username or len(password) < 8:
            flash("Fill in every field. The password needs at least 8 characters.")
        elif code and not (teacher_code and secrets.compare_digest(code.encode(), teacher_code.encode())):
            flash("That teacher code is not correct. Students should leave it empty.")
        else:
            row = db.one("INSERT INTO users (username, name, password_hash, role) VALUES (?,?,?,?) "
                         "ON CONFLICT (username) DO NOTHING RETURNING id",
                         (username, name, generate_password_hash(password),
                          "teacher" if code else "student"))
            db.commit()
            if row:
                sign_in(row["id"])
                return redirect(url_for("home"))
            flash("That username is taken. Choose another one.")
    return render_template("register.html")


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
@login_required()
def quizzes():
    available = db.run("SELECT z.id, z.title, z.minutes, COUNT(q.id) AS total FROM quizzes z "
                       "JOIN questions q ON q.quiz_id = z.id "
                       "GROUP BY z.id, z.title, z.minutes ORDER BY z.id")
    history = db.run("SELECT a.id, a.score, a.total, z.title FROM attempts a "
                     "JOIN quizzes z ON z.id = a.quiz_id "
                     "WHERE a.user_id = ? AND a.finished IS NOT NULL ORDER BY a.id DESC",
                     (g.user["id"],))
    return render_template("quizzes.html", quizzes=available, history=history)


@app.route("/quiz/<int:quiz_id>/start", methods=["POST"])
@login_required()
def start(quiz_id):
    quiz = quiz_or_404(quiz_id)
    if not questions_of(quiz_id):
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
    """A badge and an encouraging line for the student's marks."""
    if percent >= 100:
        return "Perfect score", "Full marks! Your hard work shows. Keep aiming this high."
    if percent >= PARTY_PERCENT:
        return "Star performer", "Brilliant work! You really know this topic. Keep it up."
    if percent >= 50:
        return "Well done", f"You passed. A little more revision and you can cross {PARTY_PERCENT}%."
    return "Keep going", "Every attempt teaches you something. Read the review below and try again. You can do it."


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
    row = db.one("SELECT a.*, u.name, z.title FROM attempts a JOIN users u ON u.id = a.user_id "
                 "JOIN quizzes z ON z.id = a.quiz_id WHERE a.id = ?", (attempt_id,))
    if not row or row["finished"] is None:
        abort(404)
    if g.user["role"] != "teacher" and row["user_id"] != g.user["id"]:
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
        if title:
            row = db.one("INSERT INTO quizzes (title, minutes) VALUES (?,?) "
                         "ON CONFLICT (title) DO NOTHING RETURNING id",
                         (title, clean_minutes(request.form.get("minutes", ""))))
            db.commit()
            if row:
                return redirect(url_for("edit_quiz", quiz_id=row["id"]))
            flash("A quiz with that title already exists.")
    rows = db.run("SELECT z.id, z.title, z.minutes, "
                  "(SELECT COUNT(*) FROM questions q WHERE q.quiz_id = z.id) AS total, "
                  "(SELECT COUNT(*) FROM attempts a WHERE a.quiz_id = z.id AND a.finished IS NOT NULL) AS taken "
                  "FROM quizzes z ORDER BY z.id DESC")
    return render_template("teacher.html", quizzes=rows)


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
    quiz = quiz_or_404(quiz_id)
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
        elif action == "time":
            db.run("UPDATE quizzes SET minutes = ? WHERE id = ?",
                   (clean_minutes(request.form.get("minutes", "")), quiz_id))
            flash("Time limit saved.")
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
    quiz = quiz_or_404(quiz_id)
    rows = db.run("SELECT a.*, u.name, u.username FROM attempts a JOIN users u ON u.id = a.user_id "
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
