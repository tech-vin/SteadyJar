import os
from datetime import timedelta

DEFAULT_SECRET_KEY = "dev-secret-change-me"
IS_PRODUCTION = os.environ.get("FLASK_ENV") == "production"


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", DEFAULT_SECRET_KEY)

    basedir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

    # Some providers (Heroku-style) hand out URLs starting with "postgres://",
    # which SQLAlchemy 2.x no longer accepts — normalize to "postgresql://".
    _database_url = os.environ.get("DATABASE_URL")
    if _database_url and _database_url.startswith("postgres://"):
        _database_url = "postgresql://" + _database_url[len("postgres://"):]

    SQLALCHEMY_DATABASE_URI = _database_url or f"sqlite:///{os.path.join(basedir, 'instance', 'fundflow.db')}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Recycle connections periodically so a long-idle worker doesn't hand out
    # a connection the database has already closed (common with managed
    # Postgres on free/shared tiers, which drop idle connections).
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(days=30)

    # Only send cookies over HTTPS when running in production.
    SESSION_COOKIE_SECURE = IS_PRODUCTION

    WTF_CSRF_TIME_LIMIT = None

    # Reject request bodies larger than this (bytes). Generous enough for
    # fund backups with hundreds of entries, small enough to bound memory use.
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_CONTENT_LENGTH", 512 * 1024))

    # Storage backend for rate-limit counters. The default in-memory store is
    # fine for a single process; use Redis (e.g. redis://localhost:6379) when
    # running multiple workers/instances so limits are shared across them.
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")

    # Outgoing mail (used for password reset emails). If MAIL_SERVER is left
    # empty, emails are printed to the console instead of sent — useful for
    # local development without a real mail provider.
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "true").lower() == "true"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "no-reply@steadyjar.com")

    # How long a password reset link stays valid, in seconds.
    PASSWORD_RESET_MAX_AGE = int(os.environ.get("PASSWORD_RESET_MAX_AGE", 3600))
