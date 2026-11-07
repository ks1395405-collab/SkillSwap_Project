"""SkillSwap configuration.

Secrets come from environment variables. A local `.env` file is loaded
automatically (tiny built-in parser, no extra dependency) so `python app.py`
in CMD picks up your settings. Nothing sensitive is ever committed — see
`.gitignore` and `.env.example`.
"""
import os
import pathlib
import secrets

BASE_DIR = pathlib.Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"


def load_env_file(path=None):
    """Load KEY=VALUE pairs from `.env` without overriding real env vars."""
    p = pathlib.Path(path) if path else BASE_DIR / ".env"
    if not p.is_file():
        return False
    try:
        for raw in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            if key.lower().startswith("export "):
                key = key[7:].strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            os.environ.setdefault(key, value)
        return True
    except OSError:
        return False


load_env_file()


def _dev_secret_key():
    """Create (once) and reuse a random dev secret so sessions survive restarts."""
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    key_file = INSTANCE_DIR / "secret_key"
    if key_file.is_file():
        value = key_file.read_text(encoding="utf-8").strip()
        if value:
            return value
    value = secrets.token_urlsafe(48)
    key_file.write_text(value, encoding="utf-8")
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    return value


def _flag(name, default="0"):
    return (os.environ.get(name, default) or "").strip().lower() in ("1", "true", "yes", "on")


def _db_path():
    raw = (os.environ.get("DATABASE_URL") or "").strip()
    if not raw:
        return str(BASE_DIR / "skillswap.db")
    for prefix in ("sqlite:///", "sqlite://"):
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
    p = pathlib.Path(raw)
    return str(p if p.is_absolute() else (BASE_DIR / p))


class Config:
    """Central configuration object read by the Flask app factory."""

    SECRET_KEY = os.environ.get("SECRET_KEY") or _dev_secret_key()
    SECRET_KEY_IS_GENERATED = not bool(os.environ.get("SECRET_KEY"))

    DB_PATH = _db_path()

    # --- Session hardening -------------------------------------------------
    PERMANENT_SESSION_LIFETIME_HOURS = int(os.environ.get("SESSION_HOURS", "168"))  # 7 days
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _flag("COOKIE_SECURE")      # turn on behind HTTPS
    SESSION_REFRESH_EACH_REQUEST = True
    SESSION_COOKIE_NAME = "skillswap_session"

    # --- Admin / auth policy ----------------------------------------------
    ADMIN_MIN_PASSWORD_LENGTH = int(os.environ.get("ADMIN_MIN_PASSWORD_LENGTH", "12"))
    ADMIN_EMAIL = (os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD") or ""       # only used by setup commands
    LOGIN_MAX_FAILURES = int(os.environ.get("LOGIN_MAX_FAILURES", "5"))
    LOGIN_LOCKOUT_MINUTES = int(os.environ.get("LOGIN_LOCKOUT_MINUTES", "15"))
    ONLINE_WINDOW_SECONDS = int(os.environ.get("ONLINE_WINDOW_SECONDS", "300"))

    # --- Misc --------------------------------------------------------------
    DEMO_MODE = _flag("DEMO_MODE", "1")            # show demo-account chips on the login page
    JSON_SORT_KEYS = False
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024
