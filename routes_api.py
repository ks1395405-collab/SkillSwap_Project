"""Main API: explore, matches, profiles, follows, feed, projects, requests,
reviews, dashboard stats and the messaging endpoints."""
import time

from flask import Blueprint, jsonify, request

from db import get_db
from helpers import is_online, login_required, match_score, public_user

bp = Blueprint("api", __name__)


@bp.before_app_request
def touch_last_seen():
    """Keep a heartbeat so users (and the admin dashboard) can see who is online."""
    from flask import session
    uid = session.get("uid")
    if uid and request.path.startswith("/api/"):
        db = get_db()
        db.execute("UPDATE users SET last_seen=datetime('now') WHERE id=?", (uid,))
        db.commit()


def _is_online(last_seen):
    return is_online(last_seen)


# ---------------- Explore / search ----------------

@bp.get("/explore")
@login_required
def explore(u):
    q = (request.args.get("q") or "").strip().lower()
    sort = request.args.get("sort", "match")
    db = get_db()
    rows = db.execute("SELECT * FROM users WHERE id != ? AND banned = 0", (u["id"],)).fetchall()
    results = []
    for row in rows:
        pub = public_user(row)
        pub["match"] = match_score(u["id"], row["id"])
        results.append(pub)
    if q:
        results = [x for x in results if q in x["name"].lower()
                   or any(q in s["name"].lower() for s in x["skills"]["offers"])
                   or any(q in s["name"].lower() for s in x["skills"]["wants"])]
    if sort == "rating":
        results.sort(key=lambda x: (x["stats"]["rating"] or 0), reverse=True)
    elif sort == "newest":
        results.sort(key=lambda x: x["id"], reverse=True)
    else:
        results.sort(key=lambda x: (-x["match"]["score"], -x["id"]))
    return jsonify({"users": results})


@bp.get("/suggest")
@login_required
def suggest(u):
    q = (request.args.get("q") or "").strip().lower()
    if len(q) < 2:
        return jsonify({"suggestions": []})
    rows = get_db().execute(
        "SELECT name FROM user_skills WHERE lower(name) LIKE ? GROUP BY name ORDER BY COUNT(*) DESC LIMIT 8",
        ("%" + q + "%",)).fetchall()
    return jsonify({"suggestions": [r["name"] for r in rows]})


@bp.get("/matches")
@login_required
def matches(u):
    db = get_db()
    rows = db.execute("SELECT * FROM users WHERE id != ? AND banned = 0", (u["id"],)).fetchall()
    out = []
    for row in rows:
        ms = match_score(u["id"], row["id"])
        if ms["score"] > 0:
            pub = public_user(row)
            pub["match"] = ms
            out.append(pub)
    out.sort(key=lambda x: -x["match"]["score"])
    return jsonify({"matches": out[:10]})


# ---------------- Profiles / follows ----------------

@bp.get("/users/<int:uid>")
@login_required
def get_user(u, uid):
    db = get_db()
    row = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not row:
        return jsonify({"error": "User not found"}), 404
    projects = db.execute(
        """SELECT p.*, (SELECT COUNT(*) FROM likes l WHERE l.project_id=p.id) likes,
                  (SELECT COUNT(*) FROM comments c WHERE c.project_id=p.id) comments_count
           FROM projects p WHERE p.user_id=? ORDER BY p.id DESC""", (uid,)).fetchall()
    reviews = db.execute(
        """SELECT r.rating, r.comment, r.created_at, u.name reviewer_name, u.avatar_color reviewer_color
           FROM reviews r JOIN users u ON u.id=r.reviewer_id
           WHERE r.reviewee_id=? ORDER BY r.id DESC LIMIT 10""", (uid,)).fetchall()
    following = bool(db.execute("SELECT 1 FROM follows WHERE follower_id=? AND following_id=?",
                                (u["id"], uid)).fetchone())
    return jsonify({
        "user": public_user(row),
        "projects": [dict(p) for p in projects],
        "reviews": [dict(r) for r in reviews],
        "is_following": following,
        "is_online": _is_online(row["last_seen"]),
    })


@bp.post("/users/<int:uid>/follow")
@login_required
def follow(u, uid):
    db = get_db()
    if uid == u["id"]:
        return jsonify({"error": "You cannot follow yourself"}), 400
    if not db.execute("SELECT id FROM users WHERE id=?", (uid,)).fetchone():
        return jsonify({"error": "User not found"}), 404
    if db.execute("SELECT 1 FROM follows WHERE follower_id=? AND following_id=?", (u["id"], uid)).fetchone():
        db.execute("DELETE FROM follows WHERE follower_id=? AND following_id=?", (u["id"], uid))
        db.commit()
        return jsonify({"following": False})
    db.execute("INSERT INTO follows (follower_id, following_id) VALUES (?,?)", (u["id"], uid))
    db.commit()
    return jsonify({"following": True})


# ---------------- Showcase feed / projects ----------------

@bp.get("/feed")
@login_required
def feed(u):
    rows = get_db().execute(
        """SELECT p.*, u.name author_name, u.avatar_color author_color, u.id author_id,
             (SELECT COUNT(*) FROM likes l WHERE l.project_id=p.id) likes,
             (SELECT COUNT(*) FROM comments c WHERE c.project_id=p.id) comments_count,
             (SELECT 1 FROM likes l WHERE l.project_id=p.id AND l.user_id=?) liked_by_me
           FROM projects p JOIN users u ON u.id=p.user_id ORDER BY p.id DESC LIMIT 50""",
        (u["id"],)).fetchall()
    return jsonify({"projects": [dict(r) for r in rows]})


@bp.post("/projects")
@login_required
def create_project(u):
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    if not title:
        return jsonify({"error": "Project title is required"}), 400
    db = get_db()
    cur = db.execute(
        "INSERT INTO projects (user_id, title, description, tools, github_url, demo_url) VALUES (?,?,?,?,?,?)",
        (u["id"], title[:120], (data.get("description") or "")[:2000], (data.get("tools") or "")[:200],
         (data.get("github_url") or "")[:300], (data.get("demo_url") or "")[:300]))
    db.commit()
    return jsonify({"project": dict(db.execute("SELECT * FROM projects WHERE id=?", (cur.lastrowid,)).fetchone())})


@bp.post("/projects/<int:pid>/like")
@login_required
def like(u, pid):
    db = get_db()
    if not db.execute("SELECT id FROM projects WHERE id=?", (pid,)).fetchone():
        return jsonify({"error": "Project not found"}), 404
    liked = bool(db.execute("SELECT 1 FROM likes WHERE user_id=? AND project_id=?", (u["id"], pid)).fetchone())
    if liked:
        db.execute("DELETE FROM likes WHERE user_id=? AND project_id=?", (u["id"], pid))
    else:
        db.execute("INSERT INTO likes (user_id, project_id) VALUES (?,?)", (u["id"], pid))
    db.commit()
    count = db.execute("SELECT COUNT(*) c FROM likes WHERE project_id=?", (pid,)).fetchone()["c"]
    return jsonify({"liked": not liked, "likes": count})


@bp.get("/projects/<int:pid>/comments")
@login_required
def get_comments(u, pid):
    rows = get_db().execute(
        """SELECT c.*, u.name author_name, u.avatar_color author_color
           FROM comments c JOIN users u ON u.id=c.user_id WHERE c.project_id=? ORDER BY c.id ASC""",
        (pid,)).fetchall()
    return jsonify({"comments": [dict(r) for r in rows]})


@bp.post("/projects/<int:pid>/comments")
@login_required
def add_comment(u, pid):
    data = request.get_json(silent=True) or {}
    body = (data.get("body") or "").strip()
    if not body:
        return jsonify({"error": "Comment cannot be empty"}), 400
    db = get_db()
    if not db.execute("SELECT id FROM projects WHERE id=?", (pid,)).fetchone():
        return jsonify({"error": "Project not found"}), 404
    cur = db.execute("INSERT INTO comments (user_id, project_id, body) VALUES (?,?,?)",
                     (u["id"], pid, body[:500]))
    db.commit()
    row = db.execute("""SELECT c.*, u.name author_name, u.avatar_color author_color
                        FROM comments c JOIN users u ON u.id=c.user_id WHERE c.id=?""",
                     (cur.lastrowid,)).fetchone()
    return jsonify({"comment": dict(row)})


# ---------------- Swap requests ----------------

@bp.post("/requests")
@login_required
def send_request(u):
    data = request.get_json(silent=True) or {}
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE id=?", (data.get("to_user_id"),)).fetchone()
    if not target:
        return jsonify({"error": "User not found"}), 404
    if target["id"] == u["id"]:
        return jsonify({"error": "You cannot send a request to yourself"}), 400
    pending = db.execute("SELECT COUNT(*) c FROM swap_requests WHERE from_user_id=? AND status='pending'",
                         (u["id"],)).fetchone()["c"]
    if pending >= 5:
        return jsonify({"error": "You have 5 pending requests. Wait for replies or cancel one."}), 429
    if db.execute("SELECT 1 FROM swap_requests WHERE from_user_id=? AND to_user_id=? AND status='pending'",
                  (u["id"], target["id"])).fetchone():
        return jsonify({"error": "You already have a pending request to this person"}), 409
    cur = db.execute("INSERT INTO swap_requests (from_user_id, to_user_id, message) VALUES (?,?,?)",
                     (u["id"], target["id"], (data.get("message") or "")[:500]))
    db.commit()
    row = db.execute("SELECT * FROM swap_requests WHERE id=?", (cur.lastrowid,)).fetchone()
    return jsonify({"request": dict(row)})


@bp.get("/requests")
@login_required
def list_requests(u):
    db = get_db()
    base = """SELECT r.*, uf.name from_name, uf.avatar_color from_color,
                     ut.name to_name, ut.avatar_color to_color
              FROM swap_requests r JOIN users uf ON uf.id=r.from_user_id
              JOIN users ut ON ut.id=r.to_user_id"""
    incoming = db.execute(base + " WHERE r.to_user_id=? AND r.status != 'cancelled' ORDER BY r.id DESC",
                          (u["id"],)).fetchall()
    outgoing = db.execute(base + " WHERE r.from_user_id=? AND r.status != 'cancelled' ORDER BY r.id DESC",
                          (u["id"],)).fetchall()
    return jsonify({"incoming": [dict(r) for r in incoming], "outgoing": [dict(r) for r in outgoing]})


@bp.post("/requests/<int:rid>/<action>")
@login_required
def request_action(u, rid, action):
    db = get_db()
    r = db.execute("SELECT * FROM swap_requests WHERE id=?", (rid,)).fetchone()
    if not r:
        return jsonify({"error": "Request not found"}), 404
    allowed = {
        "accept": (r["to_user_id"], "pending", "accepted"),
        "decline": (r["to_user_id"], "pending", "declined"),
        "complete": ([r["from_user_id"], r["to_user_id"]], "accepted", "completed"),
        "cancel": (r["from_user_id"], "pending", "cancelled"),
    }
    if action not in allowed:
        return jsonify({"error": "Invalid action"}), 400
    who, from_status, to_status = allowed[action]
    if u["id"] not in ([who] if isinstance(who, int) else who):
        return jsonify({"error": "Not your request"}), 403
    if r["status"] != from_status:
        return jsonify({"error": f"Request is {r['status']}, cannot {action}"}), 409
    db.execute("UPDATE swap_requests SET status=? WHERE id=?", (to_status, rid))
    db.commit()
    return jsonify({"request": dict(db.execute("SELECT * FROM swap_requests WHERE id=?", (rid,)).fetchone())})


@bp.post("/reviews")
@login_required
def review(u):
    data = request.get_json(silent=True) or {}
    db = get_db()
    r = db.execute("SELECT * FROM swap_requests WHERE id=?", (data.get("request_id"),)).fetchone()
    if not r:
        return jsonify({"error": "Request not found"}), 404
    if r["status"] != "completed":
        return jsonify({"error": "You can only review completed swaps"}), 409
    if u["id"] not in (r["from_user_id"], r["to_user_id"]):
        return jsonify({"error": "Not part of this swap"}), 403
    if db.execute("SELECT 1 FROM reviews WHERE request_id=? AND reviewer_id=?", (r["id"], u["id"])).fetchone():
        return jsonify({"error": "You already reviewed this swap"}), 409
    rating = max(1, min(5, int(data.get("rating") or 0)))
    cur = db.execute("INSERT INTO reviews (request_id, reviewer_id, reviewee_id, rating, comment) VALUES (?,?,?,?,?)",
                     (r["id"], u["id"], r["to_user_id"] if u["id"] == r["from_user_id"] else r["from_user_id"],
                      rating, (data.get("comment") or "")[:500]))
    db.commit()
    return jsonify({"review": dict(db.execute("SELECT * FROM reviews WHERE id=?", (cur.lastrowid,)).fetchone())})


# ---------------- Messaging (real DB records, authorization enforced) ----------------

@bp.get("/chats")
@login_required
def chat_list(u):
    rows = get_db().execute(
        """SELECT u.id, u.name, u.avatar_color, u.last_seen,
                  (SELECT body FROM messages m2
                    WHERE (m2.sender_id=? AND m2.recipient_id=u.id) OR (m2.sender_id=u.id AND m2.recipient_id=?)
                    ORDER BY m2.id DESC LIMIT 1) last_message,
                  (SELECT MAX(m3.created_at) FROM messages m3
                    WHERE (m3.sender_id=? AND m3.recipient_id=u.id) OR (m3.sender_id=u.id AND m3.recipient_id=?)) last_at,
                  (SELECT COUNT(*) FROM messages m4
                    WHERE m4.sender_id=u.id AND m4.recipient_id=? AND m4.is_read=0) unread
           FROM users u
           JOIN messages m ON (m.sender_id=? AND m.recipient_id=u.id) OR (m.sender_id=u.id AND m.recipient_id=?)
           GROUP BY u.id ORDER BY last_at DESC""",
        (u["id"],) * 7).fetchall()
    chats = []
    for r in rows:
        d = dict(r)
        d["is_online"] = _is_online(r["last_seen"])
        chats.append(d)
    return jsonify({"chats": chats})


@bp.get("/chats/<int:uid>")
@login_required
def chat_history(u, uid):
    db = get_db()
    if uid == u["id"]:
        return jsonify({"error": "Not authorized"}), 403
    other = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not other:
        return jsonify({"error": "User not found"}), 404
    if not db.execute(
            "SELECT 1 FROM messages WHERE (sender_id=? AND recipient_id=?) OR (sender_id=? AND recipient_id=?) LIMIT 1",
            (u["id"], uid, uid, u["id"])).fetchone():
        return jsonify({"error": "Not authorized"}), 403
    after = request.args.get("after", 0, type=int)
    rows = db.execute(
        """SELECT * FROM messages
           WHERE ((sender_id=? AND recipient_id=?) OR (sender_id=? AND recipient_id=?)) AND id > ?
           ORDER BY id ASC LIMIT 300""",
        (u["id"], uid, uid, u["id"], after)).fetchall()
    db.execute("UPDATE messages SET is_read=1 WHERE sender_id=? AND recipient_id=? AND is_read=0",
               (uid, u["id"]))
    db.commit()
    return jsonify({
        "user": {"id": other["id"], "name": other["name"], "avatar_color": other["avatar_color"],
                 "bio": other["bio"], "city": other["city"]},
        "is_online": _is_online(other["last_seen"]),
        "messages": [dict(m) for m in rows],
        "server_time": int(time.time()),
    })


@bp.post("/chats/<int:uid>/messages")
@login_required
def send_message(u, uid):
    data = request.get_json(silent=True) or {}
    body = (data.get("body") or "").strip()
    if not body:
        return jsonify({"error": "Message cannot be empty"}), 400
    db = get_db()
    if uid == u["id"]:
        return jsonify({"error": "You cannot message yourself"}), 400
    if not db.execute("SELECT id FROM users WHERE id=?", (uid,)).fetchone():
        return jsonify({"error": "User not found"}), 404
    cur = db.execute("INSERT INTO messages (sender_id, recipient_id, body) VALUES (?,?,?)",
                     (u["id"], uid, body[:1000]))
    db.commit()
    return jsonify({"message": dict(db.execute("SELECT * FROM messages WHERE id=?", (cur.lastrowid,)).fetchone())})


@bp.get("/poll")
@login_required
def poll(u):
    db = get_db()
    unread = db.execute("SELECT COUNT(*) c FROM messages WHERE recipient_id=? AND is_read=0",
                        (u["id"],)).fetchone()["c"]
    pending = db.execute("SELECT COUNT(*) c FROM swap_requests WHERE to_user_id=? AND status='pending'",
                         (u["id"],)).fetchone()["c"]
    return jsonify({"unread": unread, "pending_requests": pending, "ts": int(time.time())})


# ---------------- Dashboard ----------------

@bp.get("/stats")
@login_required
def stats(u):
    db = get_db()
    one = lambda sql, *a: db.execute(sql, a).fetchone()
    return jsonify({
        "following": one("SELECT COUNT(*) c FROM follows WHERE follower_id=?", u["id"])["c"],
        "followers": one("SELECT COUNT(*) c FROM follows WHERE following_id=?", u["id"])["c"],
        "pending": one("SELECT COUNT(*) c FROM swap_requests WHERE (from_user_id=? OR to_user_id=?) AND status='pending'", u["id"], u["id"])["c"],
        "completed": one("SELECT COUNT(*) c FROM swap_requests WHERE (from_user_id=? OR to_user_id=?) AND status='completed'", u["id"], u["id"])["c"],
        "projects": one("SELECT COUNT(*) c FROM projects WHERE user_id=?", u["id"])["c"],
        "rating": one("SELECT ROUND(AVG(rating),1) r FROM reviews WHERE reviewee_id=?", u["id"])["r"],
    })
