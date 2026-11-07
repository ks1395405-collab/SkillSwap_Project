"""Per-request SQLite connection + small query helpers."""
import sqlite3

from flask import current_app, g


def get_db():
    """One SQLite connection per request, stored on Flask's `g` object."""
    if "db" not in g:
        conn = sqlite3.connect(
            current_app.config["DB_PATH"],
            timeout=15,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 8000")
        g.db = conn
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# --- tiny helpers used across blueprints --------------------------------

def scalar(sql, args=(), default=0):
    row = get_db().execute(sql, args).fetchone()
    if row is None:
        return default
    value = row[0]
    return default if value is None else value


def one(sql, args=()):
    return get_db().execute(sql, args).fetchone()


def all_rows(sql, args=()):
    return get_db().execute(sql, args).fetchall()


def execute(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur
