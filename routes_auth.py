"""Authentication routes: register, login (user + admin), logout, session, profile, reset.

Admin access is decided by the database row (`users.is_admin` / `users.role`),
never by anything the browser sends. Every login attempt is written to
`login_history` so the dashboard shows real activity.
"""
import re

from flask import Blueprint, current_app, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db
from helpers import (AVATAR_COLORS, current_user, failed_logins, is_admin, login_required,
                     public_user, rand_color, record_login)

bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _start_session(user, remember=True):
    """Start a server-signed session. Only the user id (and a display hint) is stored."""
    session.clear()
    session["uid"] = user["id"]
    session["role"] = "admin" if is_admin(user) else "user"
    session.permanent = bool(remember)
    db = get_db()
    db.execute("UPDATE users SET last_seen=datetime('now') WHERE id=?", (user["id"],))
    db.commit()


def _password_ok(user, password):
    return check_password_hash(user["password_hash"], password)


@bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    city = (data.get("city") or "").strip()

    if not name or not email or not password:
        return jsonify({"error": "Name, email and password are required"}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters"}), 400
    if not EMAIL_RE.match(email):
        return jsonify({"error": "Please enter a valid email"}), 400

    db = get_db()
    if db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone():
        return jsonify({"error": "An account with this email already exists"}), 409

    # Self-registration can never create an admin: role/is_admin are fixed here.
    cur = db.execute(
        "INSERT INTO users (name, email, password_hash, city, avatar_color, role, is_admin)"
        " VALUES (?,?,?,?,?, 'user', 0)",
        (name, email, generate_password_hash(password), city, rand_color()))
    db.commit()
    user = db.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
    _start_session(user)
    record_login(user["id"], email, "register", True)
    return jsonify({"user": public_user(user)})


@bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    max_failures = current_app.config["LOGIN_MAX_FAILURES"]
    lockout = current_app.config["LOGIN_LOCKOUT_MINUTES"]
    if failed_logins(email, lockout) >= max_failures:
        return jsonify({"error": f"Too many failed attempts. Try again in {lockout} minutes."}), 429

    user = get_db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    # Same message either way, so attackers cannot learn which emails exist
    if not user or not _password_ok(user, password):
        record_login(user["id"] if user else None, email, "login", False, "bad password")
        return jsonify({"error": "Wrong email or password"}), 401
    if user["banned"]:
        record_login(user["id"], email, "login", False, "suspended account")
        return jsonify({"error": "This account has been suspended"}), 403

    _start_session(user, remember=data.get("remember", True) is not False)
    record_login(user["id"], email, "admin_login" if is_admin(user) else "login", True)
    return jsonify({"user": public_user(user), "is_admin": is_admin(user)})


@bp.post("/logout")
def logout():
    uid = session.get("uid")
    if uid:
        row = get_db().execute("SELECT email FROM users WHERE id=?", (uid,)).fetchone()
        record_login(uid, row["email"] if row else "", "logout", True)
    session.clear()
    return jsonify({"ok": True})


@bp.get("/me")
@login_required
def me(u):
    return jsonify({"user": public_user(u), "is_admin": is_admin(u)})


@bp.put("/profile")
@login_required
def update_profile(u):
    data = request.get_json(silent=True) or {}
    db = get_db()
    name = (data.get("name") or "").strip() or u["name"]
    bio = data.get("bio", u["bio"])
    city = data.get("city", u["city"])
    db.execute("UPDATE users SET name=?, bio=?, city=? WHERE id=?", (name, bio, city, u["id"]))

    if isinstance(data.get("skills"), list):
        db.execute("DELETE FROM user_skills WHERE user_id=?", (u["id"],))
        for s in data["skills"]:
            if s and (s.get("name") or "").strip():
                kind = "want" if s.get("kind") == "want" else "offer"
                level = s.get("level") if s.get("level") in ("beginner", "intermediate", "advanced") else "beginner"
                db.execute("INSERT INTO user_skills (user_id, kind, name, level) VALUES (?,?,?,?)",
                           (u["id"], kind, s["name"].strip()[:60], level))
    db.commit()
    fresh = db.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()
    return jsonify({"user": public_user(fresh)})


@bp.post("/password-reset")
def password_reset():
    """Basic reset flow: verify email + new password together.

    MVP-friendly: a production app would email a signed token instead of
    accepting the new password directly — noted in the README. Admin accounts
    cannot be reset from this public endpoint; use `flask reset-admin-password`.
    """
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    new_password = data.get("new_password") or ""
    if not EMAIL_RE.match(email) or len(new_password) < 6:
        return jsonify({"error": "Valid email and a new password of 6+ characters are required"}), 400
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not user:
        return jsonify({"error": "No account found with that email"}), 404
    if is_admin(user):
        return jsonify({"error": "Admin passwords are changed from the command line, not here."}), 403
    db.execute("UPDATE users SET password_hash=? WHERE id=?",
               (generate_password_hash(new_password), user["id"]))
    db.commit()
    record_login(user["id"], email, "password_reset", True)
    return jsonify({"ok": True})


@bp.get("/bootstrap")
def bootstrap():
    """Public: who am I (if logged in) + the demo member credentials for the login card.

    Admin credentials are deliberately NOT returned here — nothing about the
    admin account is exposed to the browser.
    """
    u = current_user()
    demo = None
    if current_app.config["DEMO_MODE"]:
        demo = {
            "users": ["priya@demo.io", "sam@demo.io", "ana@demo.io", "leo@demo.io", "maya@demo.io", "tom@demo.io"],
            "password": "password123",
        }
    return jsonify({
        "user": public_user(u) if u else None,
        "is_admin": is_admin(u) if u else False,
        "demo": demo,
    })
