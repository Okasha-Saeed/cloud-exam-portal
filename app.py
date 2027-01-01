import os
import secrets
import time

from flask import Flask, redirect, render_template, request, send_file, session, url_for
from jinja2 import DictLoader

from pages import PAGES
from questions import QUESTIONS

EXAM_SECONDS = 5 * 60
GRACE_SECONDS = 15  # allows for a slow network when the timer submits the form
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.jinja_loader = DictLoader(PAGES)


@app.route("/")
def home():
    return render_template("home.html", total=len(QUESTIONS), minutes=EXAM_SECONDS // 60)


@app.route("/start", methods=["POST"])
def start():
    name = request.form.get("name", "").strip()[:60]
    if not name:
        return redirect(url_for("home"))
    session["name"] = name
    session["started"] = time.time()
    return redirect(url_for("exam"))


@app.route("/exam")
def exam():
    if "started" not in session:
        return redirect(url_for("home"))
    # The server keeps the clock, so refreshing the page does not add time.
    left = max(0, int(EXAM_SECONDS - (time.time() - session["started"])))
    return render_template("exam.html", questions=QUESTIONS, left=left, name=session["name"])


@app.route("/submit", methods=["POST"])
def submit():
    started = session.pop("started", None)
    if started is None:
        return redirect(url_for("home"))
    late = time.time() - started > EXAM_SECONDS + GRACE_SECONDS

    review = []
    for number, item in enumerate(QUESTIONS):
        value = request.form.get(f"q{number}", "")
        chosen = int(value) if value in ("0", "1", "2", "3") and not late else None
        review.append({**item, "chosen": chosen, "correct": chosen == item["answer"]})

    score = sum(row["correct"] for row in review)
    return render_template("result.html", review=review, score=score, total=len(QUESTIONS),
                           percent=round(score * 100 / len(QUESTIONS)), late=late,
                           name=session.get("name", "Student"))


@app.route("/style.css")
def style():
    return send_file(os.path.join(BASE_DIR, "style.css"))


@app.route("/favicon.svg")
@app.route("/favicon.ico")
def favicon():
    return send_file(os.path.join(BASE_DIR, "favicon.svg"), mimetype="image/svg+xml")


@app.route("/health")
def health():
    return "OK"


if __name__ == "__main__":
    app.run(debug=True)
