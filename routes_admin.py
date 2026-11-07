"""Admin API + the server-rendered dashboard.

Every route here is wrapped in @admin_required, which reads the role from the
database on each request. A normal user who types /api/admin/... or /admin by
hand gets 403; an anonymous visitor gets 401 (API) or a redirect to the login
page (HTML).
"""
from flask import Blueprint, jsonify, render_template, request

import admin_queries as q
from db import get_db
from helpers import admin_page_required, admin_required, is_admin, public_user

bp = Blueprint("admin", __name__)


# ---------------- server-rendered dashboard ----------------

def dashboard_page(admin_user=None):
    """GET /admin — protected HTML dashboard, rendered from the real database.

    `admin_user` is the row that already passed the server-side role check in
    app.py; it is passed in so the template never has to look it up again.
    """
    if admin_user is None:
        return None
    return render_template(
        "admin.html",
        data=q.summary(),
        admin={"id": admin_user["id"], "name": admin_user["name"], "email": admin_user["email"]},
    )


# ---------------- JSON API ----------------

@bp.get("/summary")
@admin_required
def summary(u):
    payload = q.summary()
    payload["admin"] = {"id": u["id"], "name": u["name"], "email": u["email"]}
    return jsonify(payload)


@bp.get("/stats")
@admin_required
def stats(u):
    return jsonify(q.overview())


@bp.get("/users")
@admin_required
def users(u):
    search = (request.args.get("q") or "").strip()
    return jsonify({"users": q.user_list(search=search), "is_admin": True})


@bp.get("/login-history")
@admin_required
def login_history(u):
    limit = min(int(request.args.get("limit", 50)), 500)
    email = request.args.get("email")
    return jsonify({"history": q.login_history(limit, email)})


@bp.get("/requests")
@admin_required
def requests_overview(u):
    return jsonify(q.request_breakdown(50))


@bp.get("/activity")
@admin_required
def activity(u):
    return jsonify({"activity": q.activity_feed(30)})


@bp.post("/users/<int:uid>/ban")
@admin_required
def ban(u, uid):
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not target:
        return jsonify({"error": "User not found"}), 404
    if target["id"] == u["id"]:
        return jsonify({"error": "You cannot ban your own admin account"}), 400
    if is_admin(target):
        return jsonify({"error": "You cannot ban an admin account"}), 400
    banned = 0 if target["banned"] else 1
    db.execute("UPDATE users SET banned=? WHERE id=?", (banned, uid))
    db.commit()
    return jsonify({"id": uid, "banned": bool(banned)})


@bp.post("/users/<int:uid>/verify")
@admin_required
def verify(u, uid):
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not target:
        return jsonify({"error": "User not found"}), 404
    v = 0 if target["is_verified"] else 1
    db.execute("UPDATE users SET is_verified=? WHERE id=?", (v, uid))
    db.commit()
    return jsonify({"id": uid, "is_verified": bool(v)})


@bp.delete("/users/<int:uid>")
@admin_required
def delete_user(u, uid):
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not target:
        return jsonify({"error": "User not found"}), 404
    if target["id"] == u["id"] or is_admin(target):
        return jsonify({"error": "Admin accounts cannot be deleted from the dashboard"}), 400
    db.execute("DELETE FROM users WHERE id=?", (uid,))
    db.commit()
    return jsonify({"ok": True})


@bp.post("/users/<int:uid>/admin")
@admin_required
def set_admin(u, uid):
    """Grant / revoke the admin flag. Guarded so the platform cannot be locked out."""
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not target:
        return jsonify({"error": "User not found"}), 404
    make_admin = not is_admin(target)
    if not make_admin and target["id"] == u["id"]:
        return jsonify({"error": "You cannot remove your own admin access"}), 400
    if not make_admin and q.admin_count() <= 1:
        return jsonify({"error": "At least one admin must remain"}), 400
    db.execute("UPDATE users SET is_admin=?, role=? WHERE id=?",
               (1 if make_admin else 0, "admin" if make_admin else "user", uid))
    db.commit()
    return jsonify({"id": uid, "is_admin": make_admin})


@bp.get("/projects")
@admin_required
def projects(u):
    rows = get_db().execute(
        """SELECT p.*, u.name author_name, u.email author_email
           FROM projects p JOIN users u ON u.id=p.user_id ORDER BY p.id DESC""").fetchall()
    return jsonify({"projects": [dict(r) for r in rows]})


@bp.delete("/projects/<int:pid>")
@admin_required
def delete_project(u, pid):
    db = get_db()
    if not db.execute("SELECT id FROM projects WHERE id=?", (pid,)).fetchone():
        return jsonify({"error": "Project not found"}), 404
    db.execute("DELETE FROM projects WHERE id=?", (pid,))
    db.commit()
    return jsonify({"ok": True})


@bp.get("/reports")
@admin_required
def reports(u):
    rows = get_db().execute(
        """SELECT r.reviewee_id, u.name, ROUND(AVG(r.rating),2) avg_rating, COUNT(*) review_count
           FROM reviews r JOIN users u ON u.id=r.reviewee_id
           GROUP BY r.reviewee_id HAVING AVG(r.rating) < 3""").fetchall()
    return jsonify({"low_rated": [dict(r) for r in rows]})
