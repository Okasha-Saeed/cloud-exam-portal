"""Small database layer: PostgreSQL in the cloud, SQLite on your own computer."""
import os
import sqlite3

from flask import g

from questions import QUESTIONS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
URL = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
_ready = False


def connect():
    if URL:
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(URL, row_factory=dict_row, prepare_threshold=None)
    # Vercel only lets an app write to /tmp, and that copy is not permanent.
    folder = "/tmp" if os.environ.get("VERCEL") else BASE_DIR
    conn = sqlite3.connect(os.environ.get("SQLITE_PATH") or os.path.join(folder, "exam.db"))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def conn():
    global _ready
    if "db" not in g:
        g.db = connect()
        if not _ready:
            setup()
            _ready = True
    return g.db


def run(sql, params=()):
    """Run one statement and return any rows as dictionaries."""
    connection = conn()
    cursor = connection.cursor()
    cursor.execute(sql.replace("?", "%s") if URL else sql, params)
    return [dict(row) for row in cursor.fetchall()] if cursor.description else []


def one(sql, params=()):
    rows = run(sql, params)
    return rows[0] if rows else None


def commit():
    conn().commit()


def close(error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def add_question(quiz_id, text, options, answer):
    run("INSERT INTO questions (quiz_id, text, a, b, c, d, answer) VALUES (?,?,?,?,?,?,?)",
        (quiz_id, text, *options, answer))


def setup():
    key = "SERIAL PRIMARY KEY" if URL else "INTEGER PRIMARY KEY AUTOINCREMENT"
    for table in (
        f"""users (id {key}, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
            password_hash TEXT NOT NULL, role TEXT NOT NULL)""",
        f"""quizzes (id {key}, title TEXT UNIQUE NOT NULL, minutes INTEGER NOT NULL)""",
        f"""questions (id {key}, quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
            text TEXT NOT NULL, a TEXT NOT NULL, b TEXT NOT NULL, c TEXT NOT NULL, d TEXT NOT NULL,
            answer INTEGER NOT NULL)""",
        f"""attempts (id {key}, user_id INTEGER NOT NULL REFERENCES users(id),
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
            started DOUBLE PRECISION NOT NULL, finished DOUBLE PRECISION,
            score INTEGER, total INTEGER, review TEXT)""",
    ):
        run("CREATE TABLE IF NOT EXISTS " + table)
    # First start: add one ready-made quiz so the site is not empty.
    if not one("SELECT id FROM quizzes LIMIT 1"):
        row = one("INSERT INTO quizzes (title, minutes) VALUES (?, ?) "
                  "ON CONFLICT (title) DO NOTHING RETURNING id", ("Cloud Computing Basics", 5))
        if row:
            for item in QUESTIONS:
                add_question(row["id"], item["q"], item["options"], item["answer"])
    commit()
