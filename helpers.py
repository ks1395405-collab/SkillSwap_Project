"""Shared helpers: session auth guards (user + admin), audit trail, serialisation."""
import datetime
import random
from functools import wraps

from flask import jsonify, redirect, request, session

from db import get_db

AVATAR_COLORS = ["#7C6BE0", "#5558C9", "#8B7CFF", "#6C5CE7", "#A99CFF", "#4F46E5"]


def rand_color():
    return random.choice(AVATAR_COLORS)


def _row_keys(row):
    try:
        return row.keys()
    except AttributeError:
        return []


def current_user():
    """The logged-in user row from SQLite, or None. Session only stores the id."""
    uid = session.get("uid")
    if not uid:
        return None
    return get_db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


def is_admin(user):
    """Single source of truth for the admin role — always read from the database row."""
    if not user:
        return False
    keys = _row_keys(user)
    if "is_admin" in keys:
        return bool(user["is_admin"]) and not bool(user["banned"])
    return user["role"] == "admin" and not bool(user["banned"])


def login_required(fn):
    """Decorator for JSON APIs: passes the logged-in user row into the view."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        u = current_user()
        if not u:
            return jsonify({"error": "Login required", "code": "login_required"}), 401
        if u["banned"]:
            return jsonify({"error": "Account suspended", "code": "suspended"}), 403
        return fn(u, *args, **kwargs)
    return wrapper


def admin_required(fn):
    """Server-side admin gate for every /api/admin endpoint.

    401 when nobody is signed in, 403 for a signed-in normal user — even if the
    caller types the URL by hand or crafts the request with curl.
    """
    @wraps(fn)
    def wrapper(*args, **kwargs):
        u = current_user()
        if not u:
            return jsonify({"error": "Admin authentication required", "code": "login_required"}), 401
        if u["banned"]:
            return jsonify({"error": "Account suspended", "code": "suspended"}), 403
        if not is_admin(u):
            return jsonify({"error": "Admin access only", "code": "forbidden"}), 403
        return fn(u, *args, **kwargs)
    return wrapper


def admin_page_required(fn):
    """Server-side gate for the HTML dashboard at /admin (no JavaScript involved)."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        u = current_user()
        if not u:
            return redirect("/?next=/admin", code=302)
        if not is_admin(u):
            return (
                "<!doctype html><meta charset='utf-8'><title>403 · Admin only</title>"
                "<div style='font-family:system-ui;padding:64px;text-align:center'>"
                "<h1 style='font-size:22px'>403 — Admin access only</h1>"
                "<p style='color:#667'>This account does not have administrator rights.</p>"
                "<p><a href='/'>Back to SkillSwap</a></p></div>",
                403,
            )
        return fn(u, *args, **kwargs)
    return wrapper


# ---------------- audit trail ----------------

def client_ip():
    fwd = request.headers.get("X-Forwarded-For", "")
    if fwd:
        return fwd.split(",")[0].strip()[:64]
    return (request.remote_addr or "")[:64]


def record_login(user_id, email, event, success=True, detail=""):
    """Append one row to login_history. Never raises into the request path."""
    try:
        db = get_db()
        db.execute(
            "INSERT INTO login_history (user_id, email, event, success, ip, user_agent, detail)"
            " VALUES (?,?,?,?,?,?,?)",
            (user_id, (email or "")[:190], event, 1 if success else 0,
             client_ip(), (request.headers.get("User-Agent") or "")[:250], (detail or "")[:190]))
        db.commit()
    except Exception:  # pragma: no cover - auditing must never break a login
        pass


def failed_logins(email, minutes=15):
    db = get_db()
    row = db.execute(
        "SELECT COUNT(*) c FROM login_history"
        " WHERE email=? AND success=0 AND event='login'"
        "   AND created_at >= datetime('now', ?)", (email, f"-{int(minutes)} minutes")).fetchone()
    return row["c"] if row else 0


def is_online(last_seen, window=300):
    try:
        t = datetime.datetime.strptime(last_seen, "%Y-%m-%d %H:%M:%S")
        return (datetime.datetime.utcnow() - t).total_seconds() < window
    except (TypeError, ValueError):
        return False


# ---------------- serialisation ----------------

def public_user(u):
    """Serialise a user row into the public JSON shape the frontend expects."""
    db = get_db()
    offers = [dict(r) for r in db.execute(
        "SELECT name, level FROM user_skills WHERE user_id=? AND kind='offer'", (u["id"],)).fetchall()]
    wants = [dict(r) for r in db.execute(
        "SELECT name, level FROM user_skills WHERE user_id=? AND kind='want'", (u["id"],)).fetchall()]
    swaps = db.execute(
        "SELECT COUNT(*) c FROM swap_requests WHERE status='completed' AND (from_user_id=? OR to_user_id=?)",
        (u["id"], u["id"])).fetchone()["c"]
    rating = db.execute(
        "SELECT ROUND(AVG(rating),1) r, COUNT(*) c FROM reviews WHERE reviewee_id=?", (u["id"],)).fetchone()
    followers = db.execute("SELECT COUNT(*) c FROM follows WHERE following_id=?", (u["id"],)).fetchone()["c"]
    projects = db.execute("SELECT COUNT(*) c FROM projects WHERE user_id=?", (u["id"],)).fetchone()["c"]
    return {
        "id": u["id"], "name": u["name"], "email": u["email"], "bio": u["bio"], "city": u["city"],
        "role": "admin" if is_admin(u) else "user",
        "is_admin": is_admin(u),
        "is_verified": bool(u["is_verified"]), "avatar_color": u["avatar_color"],
        "banned": bool(u["banned"]), "created_at": u["created_at"], "last_seen": u["last_seen"],
        "skills": {"offers": offers, "wants": wants},
        "stats": {
            "swaps_completed": swaps,
            "rating": rating["r"],
            "reviews": rating["c"],
            "followers": followers,
            "projects": projects,
        },
    }


def match_score(me_id, other_id):
    """+50 per skill they offer that I want, +50 per skill I offer that they want."""
    db = get_db()
    mine = db.execute("SELECT kind, name FROM user_skills WHERE user_id=?", (me_id,)).fetchall()
    theirs = db.execute("SELECT kind, name FROM user_skills WHERE user_id=?", (other_id,)).fetchall()
    norm = lambda s: s.strip().lower()
    my_wants = {norm(r["name"]) for r in mine if r["kind"] == "want"}
    my_offers = {norm(r["name"]) for r in mine if r["kind"] == "offer"}
    their_wants = {norm(r["name"]) for r in theirs if r["kind"] == "want"}
    their_offers = {norm(r["name"]) for r in theirs if r["kind"] == "offer"}
    they_teach_me = len(their_offers & my_wants)
    i_teach_them = len(my_offers & their_wants)
    score = they_teach_me * 50 + i_teach_them * 50
    if they_teach_me and i_teach_them:
        label = "Great match"
    elif score > 0:
        label = "Good match"
    else:
        label = "Possible"
    return {"score": score, "label": label, "theyTeachMe": they_teach_me, "iTeachThem": i_teach_them}
