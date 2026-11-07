"""SkillSwap — Exchange skills, not money.

Flask + SQLite backend serving a login-gated single-page app, plus a
server-rendered, role-protected admin dashboard at /admin.

Run (CMD / PowerShell / bash):
    python app.py                 ->  http://localhost:3000
    python app.py --port 5000

Create the admin account once (password is only ever stored hashed):
    python init_db.py --email you@example.com --password "YourStrongPass!"
    # or, inside a venv with the app installed:
    flask --app app create-admin --email you@example.com
"""
import datetime
import os
import sys

from flask import Flask, jsonify, redirect, send_from_directory, session

from config import Config
from db import close_db
from init_db import create_admin, ensure_schema

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
DEMO_DIR = os.path.join(BASE_DIR, "demo")


def create_app(config_object=Config):
    app = Flask(__name__, static_folder=None, template_folder="templates")
    app.config.from_object(config_object)
    app.config["PERMANENT_SESSION_LIFETIME"] = datetime.timedelta(
        hours=app.config["PERMANENT_SESSION_LIFETIME_HOURS"])
    app.secret_key = app.config["SECRET_KEY"]

    # New tables / columns for an existing database (idempotent, data preserved).
    ensure_schema(app.config["DB_PATH"])

    app.teardown_appcontext(close_db)

    from routes_admin import bp as admin_bp
    from routes_api import bp as api_bp
    from routes_auth import bp as auth_bp

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(api_bp, url_prefix="/api")
    app.register_blueprint(admin_bp, url_prefix="/api/admin")

    # ---------------- admin dashboard (server-rendered, protected) ----------------
    @app.get("/admin")
    def admin_dashboard():
        from helpers import current_user, is_admin
        from routes_admin import dashboard_page
        u = current_user()
        if not u:
            return redirect("/?next=/admin", code=302)
        if not is_admin(u):
            return (
                "<!doctype html><meta charset='utf-8'><title>403 · Admin only</title>"
                "<div style=\"font-family:system-ui,-apple-system,'Segoe UI',sans-serif;"
                "padding:72px 24px;text-align:center;background:#101426;color:#F1F2F7;min-height:100vh\">"
                "<div style='font-size:44px'>🛡️</div>"
                "<h1 style='font-size:22px;margin:14px 0 8px'>403 — Admin access only</h1>"
                "<p style='color:#A6AEC8;max-width:420px;margin:0 auto 22px'>This account is signed in "
                "but does not have administrator rights. The dashboard is protected on the server, "
                "not just hidden in the menu.</p>"
                "<a href='/' style='color:#8B7CFF;font-weight:600'>← Back to SkillSwap</a></div>",
                403,
            )
        return dashboard_page(u)

    @app.post("/admin/logout")
    def admin_logout():
        session.clear()
        return redirect("/", code=302)

    # ---------------- static app ----------------
    @app.get("/")
    def index():
        return send_from_directory(PUBLIC_DIR, "index.html")

    @app.get("/<path:path>")
    def static_files(path):
        full = os.path.normpath(os.path.join(PUBLIC_DIR, path))
        if full.startswith(PUBLIC_DIR) and os.path.isfile(full):
            return send_from_directory(PUBLIC_DIR, path)
        demo_full = os.path.normpath(os.path.join(DEMO_DIR, path))
        if demo_full.startswith(DEMO_DIR) and os.path.isfile(demo_full):
            return send_from_directory(DEMO_DIR, path)
        if not path.startswith("api/"):
            return send_from_directory(PUBLIC_DIR, "index.html")
        return jsonify({"error": "Not found"}), 404

    @app.get("/api/<path:_rest>")
    def api_404(_rest):
        return jsonify({"error": "Not found"}), 404

    # ---------------- CLI: secure admin creation ----------------
    @app.cli.command("create-admin")
    def create_admin_command():
        """Create or update an admin account. Prompts for the password (never echoed)."""
        import getpass
        email = os.environ.get("ADMIN_EMAIL") or input("Admin email: ").strip()
        password = os.environ.get("ADMIN_PASSWORD")
        if not password:
            password = getpass.getpass("Admin password: ")
            if password != getpass.getpass("Repeat password: "):
                sys.exit("Passwords do not match.")
        if len(password) < app.config["ADMIN_MIN_PASSWORD_LENGTH"]:
            print(f"⚠  Warning: passwords shorter than {app.config['ADMIN_MIN_PASSWORD_LENGTH']} "
                  "characters are weak for an admin account.")
        result = create_admin(email, password, db_path=app.config["DB_PATH"])
        print(f"✅ Admin {result['action']}: {result['email']} (id {result['id']}) — stored hashed.")

    @app.cli.command("list-admins")
    def list_admins_command():
        from db import get_db
        with app.app_context():
            rows = get_db().execute(
                "SELECT id, name, email, is_admin, role, banned FROM users"
                " WHERE is_admin=1 OR role='admin' ORDER BY id").fetchall()
            if not rows:
                print("No admin accounts yet. Run: flask --app app create-admin")
            for r in rows:
                print(f"  #{r['id']:<3} {r['email']:<32} {r['name']}  banned={r['banned']}")

    @app.cli.command("reset-admin-password")
    def reset_admin_password_command():
        import getpass
        email = (os.environ.get("ADMIN_EMAIL") or input("Admin email: ")).strip().lower()
        password = getpass.getpass("New password: ")
        if password != getpass.getpass("Repeat password: "):
            sys.exit("Passwords do not match.")
        result = create_admin(email, password, db_path=app.config["DB_PATH"])
        print(f"✅ Password updated for {result['email']} — stored hashed.")

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 3000))
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])
    print(f"\n  SkillSwap running →  http://localhost:{port}")
    print(f"  Admin dashboard   →  http://localhost:{port}/admin")
    if app.config.get("SECRET_KEY_IS_GENERATED"):
        print("  ℹ  Using a generated dev SECRET_KEY (instance/secret_key). "
              "Set SECRET_KEY in .env for production.\n")
    else:
        print()
    app.run(host="0.0.0.0", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")
