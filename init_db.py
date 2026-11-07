"""SQLite schema, idempotent migrations, demo seed and admin account creation.

  python init_db.py                 # create/upgrade tables + seed demo content
  python init_db.py --no-seed       # create/upgrade tables only (keeps your data)
  python init_db.py --email me@x.io --password '...'   # create/update an admin

The Flask app calls ensure_schema() on every start, so an existing database is
upgraded in place (new columns are added with ALTER TABLE, never dropped).
"""
import argparse
import getpass
import os
import random
import sqlite3
import sys

from werkzeug.security import generate_password_hash

from config import Config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  bio TEXT DEFAULT '',
  city TEXT DEFAULT '',
  role TEXT NOT NULL DEFAULT 'user',            -- 'user' | 'admin'
  is_admin INTEGER NOT NULL DEFAULT 0,          -- authoritative admin flag
  is_verified INTEGER NOT NULL DEFAULT 0,
  avatar_color TEXT NOT NULL DEFAULT '#8B7CFF',
  banned INTEGER NOT NULL DEFAULT 0,
  last_seen TEXT NOT NULL DEFAULT (datetime('now')),
  last_login TEXT DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Every authentication event, shown in the admin dashboard.
CREATE TABLE IF NOT EXISTS login_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
  email TEXT DEFAULT '',
  event TEXT NOT NULL DEFAULT 'login',          -- login|admin_login|logout|register|password_reset
  success INTEGER NOT NULL DEFAULT 1,
  ip TEXT DEFAULT '',
  user_agent TEXT DEFAULT '',
  detail TEXT DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_login_history_time ON login_history(created_at);
CREATE INDEX IF NOT EXISTS idx_login_history_user ON login_history(user_id, created_at);

CREATE TABLE IF NOT EXISTS user_skills (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('offer','want')),
  name TEXT NOT NULL,
  level TEXT NOT NULL DEFAULT 'beginner' CHECK (level IN ('beginner','intermediate','advanced'))
);
CREATE INDEX IF NOT EXISTS idx_user_skills ON user_skills(user_id, kind);
CREATE INDEX IF NOT EXISTS idx_skill_name ON user_skills(name);

CREATE TABLE IF NOT EXISTS projects (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  description TEXT DEFAULT '',
  tools TEXT DEFAULT '',
  github_url TEXT DEFAULT '',
  demo_url TEXT DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_projects_user ON projects(user_id);

CREATE TABLE IF NOT EXISTS follows (
  follower_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  following_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (follower_id, following_id)
);

CREATE TABLE IF NOT EXISTS likes (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (user_id, project_id)
);

CREATE TABLE IF NOT EXISTS comments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  body TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  recipient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  body TEXT NOT NULL,
  is_read INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_messages_pair ON messages(sender_id, recipient_id);
CREATE INDEX IF NOT EXISTS idx_messages_recipient ON messages(recipient_id, is_read);

CREATE TABLE IF NOT EXISTS swap_requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  from_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  to_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  message TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','accepted','declined','completed','cancelled')),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_swap_status ON swap_requests(status);

CREATE TABLE IF NOT EXISTS reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  request_id INTEGER NOT NULL REFERENCES swap_requests(id) ON DELETE CASCADE,
  reviewer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  reviewee_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
  comment TEXT DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

# (table, column, definition) — added only when missing, so existing rows survive.
MIGRATIONS = [
    ("users", "is_admin", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "last_login", "TEXT DEFAULT ''"),
    ("users", "banned", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "is_verified", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "avatar_color", "TEXT NOT NULL DEFAULT '#8B7CFF'"),
    ("swap_requests", "message", "TEXT DEFAULT ''"),
]

DEMO_USERS = [
    {"name": "Priya Sharma", "email": "priya@demo.io", "bio": "Product designer. I turn messy ideas into clean slides and brands.", "city": "Mumbai",
     "offer": [("Graphic Design", "advanced"), ("Presentation Design", "advanced"), ("Canva", "advanced")],
     "want": [("Python Programming", "beginner"), ("Flask", "beginner")]},
    {"name": "Sam Okafor", "email": "sam@demo.io", "bio": "Backend dev. Python, Flask and clean SQL. Learning design one pixel at a time.", "city": "Lagos",
     "offer": [("Python Programming", "advanced"), ("Flask", "intermediate"), ("SQLite", "intermediate")],
     "want": [("Graphic Design", "beginner"), ("Public Speaking", "beginner")]},
    {"name": "Ana Torres", "email": "ana@demo.io", "bio": "Guitar teacher by night, data analyst by day.", "city": "Madrid",
     "offer": [("Guitar", "advanced"), ("Data Analysis", "intermediate")],
     "want": [("Web Development", "beginner")]},
    {"name": "Leo Zhang", "email": "leo@demo.io", "bio": "Frontend tinkerer. Love CSS animations and teaching beginners.", "city": "Singapore",
     "offer": [("Web Development", "advanced"), ("CSS", "advanced")],
     "want": [("Guitar", "beginner"), ("Data Analysis", "beginner")]},
    {"name": "Maya Patel", "email": "maya@demo.io", "bio": "Content writer and public speaking coach.", "city": "Delhi",
     "offer": [("Public Speaking", "advanced"), ("Content Writing", "advanced")],
     "want": [("Python Programming", "beginner")]},
    {"name": "Tom Becker", "email": "tom@demo.io", "bio": "Photographer. Swapping photo editing for anything music.", "city": "Berlin",
     "offer": [("Photography", "advanced"), ("Photo Editing", "intermediate")],
     "want": [("Guitar", "beginner"), ("Music Theory", "beginner")]},
]

DEMO_PASSWORD = "password123"
COLORS = ["#7C6BE0", "#5558C9", "#8B7CFF", "#6C5CE7", "#A99CFF", "#4F46E5"]


def _connect(db_path):
    con = sqlite3.connect(db_path or Config.DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def _columns(con, table):
    try:
        return {r["name"] for r in con.execute(f"PRAGMA table_info({table})").fetchall()}
    except sqlite3.DatabaseError:
        return set()


def ensure_schema(db_path=None):
    """Create missing tables, then add missing columns. Safe to call repeatedly."""
    con = _connect(db_path)
    try:
        con.executescript(SCHEMA)
        for table, column, definition in MIGRATIONS:
            cols = _columns(con, table)
            if cols and column not in cols:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        # Keep the two role representations consistent for databases created earlier.
        con.execute("UPDATE users SET is_admin = 1 WHERE role = 'admin' AND is_admin = 0")
        con.execute("UPDATE users SET role = 'admin' WHERE is_admin = 1 AND role != 'admin'")
        con.commit()
    finally:
        con.close()


def create_admin(email, password, name="Site Admin", con=None, db_path=None, update_if_exists=True):
    """Create (or update) an administrator. The password is only ever stored hashed."""
    email = (email or "").strip().lower()
    if not email or "@" not in email:
        raise ValueError("A valid email address is required")
    if not password or len(password) < 6:
        raise ValueError("The admin password must be at least 6 characters")

    own = con is None
    if own:
        ensure_schema(db_path)   # never open a second connection mid-transaction
    con = con or _connect(db_path)
    try:
        existing = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        pw_hash = generate_password_hash(password)
        if existing:
            if not update_if_exists:
                raise ValueError(f"An account with {email} already exists")
            con.execute(
                "UPDATE users SET password_hash=?, role='admin', is_admin=1, banned=0, is_verified=1,"
                " name=COALESCE(NULLIF(name,''), ?) WHERE id=?",
                (pw_hash, name, existing["id"]))
            action = "updated"
            uid = existing["id"]
        else:
            cur = con.execute(
                "INSERT INTO users (name, email, password_hash, bio, city, role, is_admin, is_verified, avatar_color)"
                " VALUES (?,?,?,?,?, 'admin', 1, 1, '#252D50')",
                (name, email, pw_hash, "Keeping SkillSwap safe and healthy.", "HQ"))
            action = "created"
            uid = cur.lastrowid
        con.commit()
        return {"id": uid, "email": email, "action": action}
    finally:
        if own:
            con.close()


def seed(db_path=None, admin_email=None, admin_password=None):
    """Wipe and refill the database with the demo community (+ optional admin)."""
    path = db_path or Config.DB_PATH
    ensure_schema(path)
    con = _connect(path)
    try:
        for table in ["login_history", "reviews", "messages", "swap_requests", "comments", "likes",
                      "follows", "projects", "user_skills", "users"]:
            con.execute(f"DELETE FROM {table}")
        con.execute("DELETE FROM sqlite_sequence WHERE name IN"
                    " ('users','projects','messages','swap_requests','login_history')")

        ids = {}
        for u in DEMO_USERS:
            cur = con.execute(
                "INSERT INTO users (name, email, password_hash, bio, city, role, is_admin, is_verified, avatar_color)"
                " VALUES (?,?,?,?,?, 'user', 0, 1, ?)",
                (u["name"], u["email"], generate_password_hash(DEMO_PASSWORD), u["bio"], u["city"],
                 random.choice(COLORS)))
            uid = cur.lastrowid
            ids[u["email"]] = uid
            for name, level in u["offer"]:
                con.execute("INSERT INTO user_skills (user_id, kind, name, level) VALUES (?, 'offer', ?, ?)",
                            (uid, name, level))
            for name, level in u["want"]:
                con.execute("INSERT INTO user_skills (user_id, kind, name, level) VALUES (?, 'want', ?, ?)",
                            (uid, name, level))

        # Admin account — only when credentials are supplied (env / CLI), never hardcoded.
        email = (admin_email or os.environ.get("ADMIN_EMAIL") or "").strip().lower()
        password = admin_password or os.environ.get("ADMIN_PASSWORD") or ""
        if email and password:
            create_admin(email, password, con=con, db_path=path)

        def project(user_email, title, desc, tools, github, demo=""):
            cur = con.execute(
                "INSERT INTO projects (user_id, title, description, tools, github_url, demo_url)"
                " VALUES (?,?,?,?,?,?)",
                (ids[user_email], title, desc, tools, github, demo))
            return cur.lastrowid

        p_priya = project("priya@demo.io", "Brand identity for a chai startup",
                          "Full logo, palette and packaging mockups. Built the whole identity from a 2-line brief.",
                          "Figma, Illustrator, Canva", "https://github.com/priya-demo/chai-brand")
        p_sam = project("sam@demo.io", "Flask skill-swap matcher API",
                        "REST API that scores mutual skill matches between users. Clean endpoints, SQLite behind them.",
                        "Python, Flask, SQLite", "https://github.com/sam-demo/matcher-api")
        project("leo@demo.io", "Animated weather dashboard",
                "CSS-only weather cards with live API data and smooth 60fps transitions.",
                "HTML, CSS, JavaScript, OpenWeather API", "https://github.com/leo-demo/weather-dash",
                "https://leo-demo.github.io/weather-dash")
        project("ana@demo.io", "Beginner guitar chord trainer",
                "Interactive web app that shows chord finger positions and plays the sound.",
                "JavaScript, Tone.js", "https://github.com/ana-demo/chord-trainer")

        for a, b in [("priya@demo.io", "sam@demo.io"), ("sam@demo.io", "priya@demo.io"),
                     ("leo@demo.io", "sam@demo.io"), ("maya@demo.io", "priya@demo.io")]:
            con.execute("INSERT OR IGNORE INTO follows (follower_id, following_id) VALUES (?,?)",
                        (ids[a], ids[b]))

        cur = con.execute(
            "INSERT INTO swap_requests (from_user_id, to_user_id, message, status) VALUES (?,?,?, 'completed')",
            (ids["priya@demo.io"], ids["sam@demo.io"],
             "Hi Sam! I can teach you presentation design if you help me with Python basics."))
        swap_id = cur.lastrowid
        con.execute("INSERT INTO reviews (request_id, reviewer_id, reviewee_id, rating, comment) VALUES (?,?,?,?,?)",
                    (swap_id, ids["priya@demo.io"], ids["sam@demo.io"], 5,
                     "Sam is a patient teacher. Explained Flask like a friend, not a textbook."))
        con.execute("INSERT INTO reviews (request_id, reviewer_id, reviewee_id, rating, comment) VALUES (?,?,?,?,?)",
                    (swap_id, ids["sam@demo.io"], ids["priya@demo.io"], 5,
                     "My slides went from painful to beautiful. Highly recommend."))
        con.execute("INSERT INTO swap_requests (from_user_id, to_user_id, message, status) VALUES (?,?,?, 'pending')",
                    (ids["maya@demo.io"], ids["priya@demo.io"],
                     "Would love to learn Python too — I can coach your public speaking!"))
        con.execute("INSERT INTO swap_requests (from_user_id, to_user_id, message, status) VALUES (?,?,?, 'accepted')",
                    (ids["tom@demo.io"], ids["leo@demo.io"],
                     "Photo editing for CSS help — deal?"))

        msgs = [
            (ids["priya@demo.io"], ids["sam@demo.io"], "Hey Sam! Thanks for accepting the swap 😊", 1),
            (ids["sam@demo.io"], ids["priya@demo.io"], "Anytime! When do you want to start? I am free evenings.", 1),
            (ids["priya@demo.io"], ids["sam@demo.io"], "Evenings work. Saturday 7pm your time?", 1),
            (ids["sam@demo.io"], ids["priya@demo.io"], "Saturday works! I will bring my Python notes 📘", 0),
        ]
        con.executemany("INSERT INTO messages (sender_id, recipient_id, body, is_read) VALUES (?,?,?,?)", msgs)

        con.execute("INSERT INTO likes (user_id, project_id) VALUES (?,?)", (ids["sam@demo.io"], p_priya))
        con.execute("INSERT INTO likes (user_id, project_id) VALUES (?,?)", (ids["priya@demo.io"], p_sam))
        con.execute("INSERT INTO comments (user_id, project_id, body) VALUES (?,?,?)",
                    (ids["leo@demo.io"], p_sam, "This matcher is clean. Would love a code walkthrough sometime!"))

        # Sample login history so the dashboard has real rows on a fresh demo DB.
        for offset, user_email in enumerate(["priya@demo.io", "sam@demo.io", "leo@demo.io", "priya@demo.io"]):
            con.execute(
                "INSERT INTO login_history (user_id, email, event, success, ip, user_agent, created_at)"
                " VALUES (?,?,?,1,'127.0.0.1','seed','datetime')".replace("'datetime'", f"datetime('now','-{offset * 3} hours')"),
                (ids[user_email], user_email, "login"))
        con.commit()
    finally:
        con.close()

    print("Seed complete.")
    print(f"  Members: priya@demo.io, sam@demo.io, ana@demo.io, leo@demo.io, maya@demo.io, tom@demo.io / {DEMO_PASSWORD}")
    if email and password:
        print(f"  Admin  : {email}  (password as supplied — it is stored hashed)")
    else:
        print("  Admin  : not created (run: python init_db.py --email you@example.com --password '...')")


def _cli():
    ap = argparse.ArgumentParser(description="Initialise / upgrade the SkillSwap database.")
    ap.add_argument("db_path", nargs="?", default=None, help="optional path to the SQLite file")
    ap.add_argument("--no-seed", action="store_true", help="only create/upgrade tables, keep existing data")
    ap.add_argument("--email", help="admin email (creates or updates that admin account)")
    ap.add_argument("--password", help="admin password (prompted securely if omitted)")
    ap.add_argument("--name", default="Site Admin", help="admin display name")
    args = ap.parse_args()

    if args.email:
        password = args.password
        if not password:
            password = getpass.getpass(f"New password for {args.email}: ")
            confirm = getpass.getpass("Repeat password: ")
            if password != confirm:
                sys.exit("Passwords do not match.")
        try:
            result = create_admin(args.email, password, name=args.name, db_path=args.db_path)
        except ValueError as exc:
            sys.exit(f"Error: {exc}")
        print(f"Admin {result['action']}: {result['email']} (id {result['id']}) — password stored hashed.")
        return

    if args.no_seed:
        ensure_schema(args.db_path)
        print(f"Schema ready at {args.db_path or Config.DB_PATH} (existing data kept).")
        return

    seed(args.db_path)


if __name__ == "__main__":
    _cli()
