"""Small database layer: PostgreSQL in the cloud, SQLite on your own computer."""
import os
import sqlite3

from flask import g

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


def add_question(quiz_id, text, options, answer, kind="mcq", marks=1, model=""):
    run("INSERT INTO questions (quiz_id, text, a, b, c, d, answer, kind, marks, model) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)", (quiz_id, text, *options, answer, kind, marks, model))


def add_column(table, column, kind):
    """Upgrade a database made by an older version without losing its data."""
    if URL:
        run(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {kind}")
    elif column not in [row["name"] for row in run(f"PRAGMA table_info({table})")]:
        run(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")


def setup():
    key = "SERIAL PRIMARY KEY" if URL else "INTEGER PRIMARY KEY AUTOINCREMENT"
    for table in (
        f"""courses (id {key}, class_code TEXT NOT NULL, code TEXT NOT NULL, name TEXT NOT NULL,
            teacher_id INTEGER, UNIQUE (class_code, code))""",
        f"""users (id {key}, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
            password_hash TEXT NOT NULL, role TEXT NOT NULL)""",
        f"""quizzes (id {key}, title TEXT NOT NULL, minutes INTEGER NOT NULL)""",
        f"""questions (id {key}, quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
            text TEXT NOT NULL, a TEXT NOT NULL, b TEXT NOT NULL, c TEXT NOT NULL, d TEXT NOT NULL,
            answer INTEGER NOT NULL)""",
        f"""attempts (id {key}, user_id INTEGER NOT NULL REFERENCES users(id),
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
            started DOUBLE PRECISION NOT NULL, finished DOUBLE PRECISION,
            score INTEGER, total INTEGER, review TEXT)""",
    ):
        run("CREATE TABLE IF NOT EXISTS " + table)
    add_column("users", "class_code", "TEXT")
    add_column("users", "subject", "TEXT")
    add_column("quizzes", "teacher_id", "INTEGER")
    add_column("quizzes", "class_code", "TEXT")
    add_column("quizzes", "course_id", "INTEGER")
    add_column("quizzes", "is_open", "INTEGER DEFAULT 0")
    add_column("users", "must_change", "INTEGER DEFAULT 0")
    add_column("users", "reset_at", "DOUBLE PRECISION")
    add_column("users", "reset_done", "INTEGER DEFAULT 0")
    add_column("questions", "kind", "TEXT DEFAULT 'mcq'")
    add_column("questions", "marks", "INTEGER DEFAULT 1")
    add_column("questions", "model", "TEXT DEFAULT ''")
    add_column("attempts", "pending", "INTEGER DEFAULT 0")
    add_column("attempts", "warnings", "INTEGER DEFAULT 0")  # times the student left the quiz
    add_column("attempts", "penalty", "INTEGER DEFAULT 0")  # marks already taken off the score
    add_column("attempts", "warning_log", "TEXT DEFAULT ''")
    add_column("attempts", "last_warning", "DOUBLE PRECISION")
    add_column("attempts", "opened", "INTEGER DEFAULT 0")
    add_column("attempts", "seen", "INTEGER DEFAULT 0")  # the student has opened the final result
    if URL:  # two teachers may use the same quiz title
        run("ALTER TABLE quizzes DROP CONSTRAINT IF EXISTS quizzes_title_key")
    commit()
