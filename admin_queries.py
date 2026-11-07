"""Read-only aggregation queries behind the admin dashboard.

Every number comes from the real SQLite database — no random or demo values.
Both the server-rendered page (/admin) and the JSON API (/api/admin/summary)
use these functions, so the two views can never disagree.
"""
import datetime

from flask import current_app

from db import all_rows, one, scalar


def online_window():
    return int(current_app.config.get("ONLINE_WINDOW_SECONDS", 300))


def _ts(delta_seconds=0):
    t = datetime.datetime.utcnow() + datetime.timedelta(seconds=delta_seconds)
    return t.strftime("%Y-%m-%d %H:%M:%S")


def overview():
    """Headline platform counters."""
    window = online_window()
    return {
        "users_total": scalar("SELECT COUNT(*) FROM users"),
        "users_7d": scalar("SELECT COUNT(*) FROM users WHERE created_at >= datetime('now','-7 days')"),
        "users_today": scalar("SELECT COUNT(*) FROM users WHERE date(created_at) = date('now')"),
        "admins": scalar("SELECT COUNT(*) FROM users WHERE is_admin=1 OR role='admin'"),
        "banned": scalar("SELECT COUNT(*) FROM users WHERE banned=1"),
        "verified": scalar("SELECT COUNT(*) FROM users WHERE is_verified=1"),
        "online_now": scalar(
            "SELECT COUNT(*) FROM users WHERE last_seen >= ?", (_ts(-window),)),
        "active_today": scalar(
            "SELECT COUNT(*) FROM users WHERE date(last_seen) = date('now')"),
        "never_seen": scalar("SELECT COUNT(*) FROM users WHERE last_seen IS NULL OR last_seen=''"),
        "projects": scalar("SELECT COUNT(*) FROM projects"),
        "messages": scalar("SELECT COUNT(*) FROM messages"),
        "reviews": scalar("SELECT COUNT(*) FROM reviews"),
        "skills": scalar("SELECT COUNT(*) FROM user_skills"),
        "requests_total": scalar("SELECT COUNT(*) FROM swap_requests"),
        "requests_pending": scalar("SELECT COUNT(*) FROM swap_requests WHERE status='pending'"),
        "requests_accepted": scalar("SELECT COUNT(*) FROM swap_requests WHERE status='accepted'"),
        "requests_declined": scalar("SELECT COUNT(*) FROM swap_requests WHERE status='declined'"),
        "requests_completed": scalar("SELECT COUNT(*) FROM swap_requests WHERE status='completed'"),
        "requests_cancelled": scalar("SELECT COUNT(*) FROM swap_requests WHERE status='cancelled'"),
        "logins_today": scalar(
            "SELECT COUNT(*) FROM login_history WHERE success=1 AND date(created_at)=date('now')"),
        "logins_failed_7d": scalar(
            "SELECT COUNT(*) FROM login_history WHERE success=0 AND created_at >= datetime('now','-7 days')"),
        "signups_7d_series": signups_series(7),
        "online_window_seconds": window,
    }


def signups_series(days=7):
    """[{label, count}] for the last `days` days — real registration counts."""
    rows = all_rows(
        "SELECT date(created_at) d, COUNT(*) c FROM users"
        " WHERE created_at >= datetime('now', ?) GROUP BY date(created_at)", (f"-{days} days",))
    counts = {r["d"]: r["c"] for r in rows}
    out = []
    today = datetime.datetime.utcnow().date()
    for i in range(days - 1, -1, -1):
        day = today - datetime.timedelta(days=i)
        key = day.strftime("%Y-%m-%d")
        out.append({"label": day.strftime("%d %b"), "count": counts.get(key, 0)})
    return out


def user_list(limit=None, search=""):
    sql = """
      SELECT u.id, u.name, u.email, u.city, u.role, u.is_admin, u.banned, u.is_verified,
             u.avatar_color, u.created_at, u.last_seen, u.last_login,
             (SELECT COUNT(*) FROM projects p WHERE p.user_id = u.id) AS projects,
             (SELECT COUNT(*) FROM user_skills s WHERE s.user_id = u.id AND s.kind='offer') AS offers,
             (SELECT COUNT(*) FROM user_skills s WHERE s.user_id = u.id AND s.kind='want') AS wants,
             (SELECT COUNT(*) FROM messages m WHERE m.sender_id = u.id) AS messages_sent,
             (SELECT COUNT(*) FROM swap_requests r WHERE r.from_user_id = u.id OR r.to_user_id = u.id) AS swaps,
             (SELECT COUNT(*) FROM login_history l WHERE l.user_id = u.id AND l.success=1) AS logins
        FROM users u
    """
    args = []
    if search:
        sql += " WHERE lower(u.name) LIKE ? OR lower(u.email) LIKE ?"
        args += [f"%{search.lower()}%", f"%{search.lower()}%"]
    sql += " ORDER BY u.id DESC"
    if limit:
        sql += f" LIMIT {int(limit)}"
    rows = all_rows(sql, tuple(args))
    window = _ts(-online_window())
    out = []
    for r in rows:
        d = dict(r)
        d.pop("password_hash", None)
        d["is_admin"] = bool(d["is_admin"]) or d["role"] == "admin"
        d["role"] = "admin" if d["is_admin"] else "user"
        d["banned"] = bool(d["banned"])
        d["is_verified"] = bool(d["is_verified"])
        d["online"] = bool(d["last_seen"] and d["last_seen"] >= window)
        out.append(d)
    return out


def recent_registrations(limit=10):
    return user_list(limit=limit)


def active_users(limit=15):
    """Signed-in members seen inside the online window, most recent first."""
    window = _ts(-online_window())
    rows = all_rows(
        """SELECT id, name, email, role, is_admin, avatar_color, last_seen
             FROM users WHERE last_seen >= ? AND banned = 0
             ORDER BY last_seen DESC LIMIT ?""", (window, limit))
    return [dict(r) for r in rows]


def login_history(limit=25, email=None):
    sql = """
      SELECT l.id, l.user_id, l.email, l.event, l.success, l.ip, l.user_agent, l.detail, l.created_at,
             u.name AS user_name, u.avatar_color, u.is_admin AS user_is_admin
        FROM login_history l LEFT JOIN users u ON u.id = l.user_id
    """
    args = []
    if email:
        sql += " WHERE lower(l.email) = ?"
        args.append(email.lower())
    sql += " ORDER BY l.id DESC LIMIT ?"
    args.append(int(limit))
    out = []
    for r in all_rows(sql, tuple(args)):
        d = dict(r)
        d["success"] = bool(d["success"])
        d["user_is_admin"] = bool(d["user_is_admin"])
        out.append(d)
    return out


def request_breakdown(limit=15):
    """Counts per status plus the most recent swap requests (real rows)."""
    statuses = ["pending", "accepted", "declined", "completed", "cancelled"]
    counts = {s: scalar("SELECT COUNT(*) FROM swap_requests WHERE status=?", (s,)) for s in statuses}
    recent = all_rows(
        """SELECT r.id, r.status, r.message, r.created_at,
                  uf.name AS from_name, uf.email AS from_email, uf.id AS from_id,
                  ut.name AS to_name, ut.email AS to_email, ut.id AS to_id
             FROM swap_requests r
             JOIN users uf ON uf.id = r.from_user_id
             JOIN users ut ON ut.id = r.to_user_id
            ORDER BY r.id DESC LIMIT ?""", (limit,))
    return {"counts": counts, "total": sum(counts.values()), "recent": [dict(r) for r in recent]}


def top_skills(limit=8):
    rows = all_rows(
        """SELECT name, kind, COUNT(*) c FROM user_skills
            GROUP BY lower(name), kind ORDER BY c DESC LIMIT ?""", (limit,))
    return [dict(r) for r in rows]


def activity_feed(limit=20):
    """Union of real platform events, newest first."""
    rows = all_rows(
        """
        SELECT 'signup' AS kind, u.id AS ref_id, u.name AS actor, u.avatar_color,
               u.name || ' joined SkillSwap' AS text, u.created_at AS at
          FROM users u
        UNION ALL
        SELECT 'project', p.id, u.name, u.avatar_color,
               u.name || ' published “' || p.title || '”', p.created_at
          FROM projects p JOIN users u ON u.id = p.user_id
        UNION ALL
        SELECT 'request', r.id, uf.name, uf.avatar_color,
               uf.name || ' sent a swap request to ' || ut.name, r.created_at
          FROM swap_requests r JOIN users uf ON uf.id = r.from_user_id JOIN users ut ON ut.id = r.to_user_id
        UNION ALL
        SELECT 'review', rv.id, u.name, u.avatar_color,
               u.name || ' rated a swap ' || rv.rating || '/5', rv.created_at
          FROM reviews rv JOIN users u ON u.id = rv.reviewer_id
        ORDER BY at DESC LIMIT ?
        """, (limit,))
    return [dict(r) for r in rows]


def summary():
    """Everything the dashboard needs in one payload."""
    return {
        "overview": overview(),
        "users": user_list(limit=200),
        "recent_users": recent_registrations(8),
        "active_users": active_users(12),
        "login_history": login_history(25),
        "requests": request_breakdown(12),
        "top_skills": top_skills(8),
        "activity": activity_feed(18),
    }


def admin_count():
    return scalar("SELECT COUNT(*) FROM users WHERE is_admin=1 OR role='admin'")
