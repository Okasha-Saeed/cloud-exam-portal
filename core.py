"""Helpers shared by the student, teacher and admin pages."""
import json
import time
from functools import wraps

from flask import abort, g, redirect, url_for

import db

CLASSES = {"DS-1": "DS, 1st semester", "DS-3": "DS, 3rd semester", "DS-5": "DS, 5th semester",
           "DS-7": "DS, 7th semester", "AI-A": "AI, section A", "AI-B": "AI, section B"}
GRACE_SECONDS = 15  # allows for a slow network when the timer submits the form
PASS_PERCENT = 30
PARTY_PERCENT = 80  # marks from here up get fireworks


def percent_of(score, total):
    return round(score * 100 / total) if total else 0


def grade_of(score, total):
    """A: 80-100, B: 60-79, C: 40-59, D: 30-39, F: below 30 (fail, repeat)."""
    marks = score * 100 / total if total else 0
    return next((letter for least, letter in ((80, "A"), (60, "B"), (40, "C"), (PASS_PERCENT, "D"))
                 if marks >= least), "F")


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


def find(table, row_id):
    row = db.one(f"SELECT * FROM {table} WHERE id = ?", (row_id,))
    if not row:
        abort(404)
    return row


def questions_of(quiz_id):
    rows = db.run("SELECT * FROM questions WHERE quiz_id = ? ORDER BY id", (quiz_id,))
    for row in rows:
        row["options"] = [row["a"], row["b"], row["c"], row["d"]]
    return rows


def grade(attempt_row, form):
    quiz = find("quizzes", attempt_row["quiz_id"])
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


def finalize_expired(quiz):
    """Mark attempts whose time ran out without being submitted."""
    cutoff = time.time() - quiz["minutes"] * 60 - GRACE_SECONDS
    for row in db.run("SELECT * FROM attempts WHERE quiz_id = ? AND finished IS NULL AND started < ?",
                      (quiz["id"], cutoff)):
        grade(row, {})
