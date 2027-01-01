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
WARNINGS_PER_MARK = 2
WARNING_REASONS = {"hidden": "Left the quiz screen (tab switch, call or minimised)",
                   "blur": "Opened or clicked another window or app",
                   "reopened": "Quiz page was reloaded or opened again"}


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


def add_warning(attempt_row, reason):
    """Record that the student left the quiz. Events a few seconds apart count once."""
    now = time.time()
    if now - (attempt_row["last_warning"] or 0) < 3:
        return attempt_row["warnings"] or 0
    log = json.loads(attempt_row["warning_log"] or "[]")
    log.append([int(now - attempt_row["started"]), reason])
    count = (attempt_row["warnings"] or 0) + 1
    db.run("UPDATE attempts SET warnings = ?, warning_log = ?, last_warning = ? "
           "WHERE id = ? AND finished IS NULL", (count, json.dumps(log[-50:]), now, attempt_row["id"]))
    db.commit()
    attempt_row.update(warnings=count, warning_log=json.dumps(log[-50:]), last_warning=now)
    return count


def apply_penalty(score, warnings):
    """Return (marks after the cut, marks cut): one mark for every two warnings."""
    cut = min(score, (warnings or 0) // WARNINGS_PER_MARK)
    return score - cut, cut


def grade(attempt_row, form):
    quiz = find("quizzes", attempt_row["quiz_id"])
    now = time.time()
    limit = quiz["minutes"] * 60
    late = now - attempt_row["started"] > limit + GRACE_SECONDS
    rows = []
    for item in questions_of(quiz["id"]):
        value = "" if late else form.get(f"q{item['id']}", "").strip()
        if item["kind"] == "short":
            # The teacher marks written answers; an empty one is simply zero.
            rows.append({"kind": "short", "q": item["text"], "model": item["model"],
                         "text": value[:1000], "marks": item["marks"],
                         "awarded": None if value else 0, "correct": False})
        else:
            chosen = int(value) if value in ("0", "1", "2", "3") else None
            right = chosen == item["answer"]
            rows.append({"kind": "mcq", "q": item["text"], "options": item["options"],
                         "answer": item["answer"], "chosen": chosen, "correct": right,
                         "marks": item["marks"], "awarded": item["marks"] if right else 0})
    score, total, pending = totals(rows)
    score, penalty = apply_penalty(score, attempt_row["warnings"])
    db.run("UPDATE attempts SET finished = ?, score = ?, total = ?, pending = ?, penalty = ?, review = ? "
           "WHERE id = ? AND finished IS NULL",
           (min(now, attempt_row["started"] + limit), score, total, pending, penalty,
            json.dumps({"late": late, "rows": rows}), attempt_row["id"]))
    db.commit()


def totals(rows):
    """Marks obtained, marks possible and written answers still to be checked."""
    return (sum(r["awarded"] or 0 for r in rows), sum(r["marks"] for r in rows),
            sum(r["awarded"] is None for r in rows))


def answers_of(attempt_row):
    """The saved answers, filling in fields that older attempts do not have."""
    rows = json.loads(attempt_row["review"])["rows"]
    for row in rows:
        row.setdefault("kind", "mcq")
        row.setdefault("marks", 1)
        row.setdefault("awarded", 1 if row.get("correct") else 0)
    return rows


def finalize_expired(quiz):
    """Mark attempts whose time ran out without being submitted."""
    cutoff = time.time() - quiz["minutes"] * 60 - GRACE_SECONDS
    for row in db.run("SELECT * FROM attempts WHERE quiz_id = ? AND finished IS NULL AND started < ?",
                      (quiz["id"], cutoff)):
        grade(row, {})
