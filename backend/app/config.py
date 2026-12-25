import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


class Config:
    # "production" on the live server: the app then refuses unsafe settings (see security.py)
    APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
    IS_PRODUCTION = APP_ENV == "production"

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", SECRET_KEY)
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=12)

    # MySQL example: mysql+pymysql://user:password@host:3306/booking_system
    # Falls back to a local SQLite file so the app runs with no setup.
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL") or "sqlite:///booking.db"
    # pool_recycle: hosted databases (TiDB Cloud) close idle connections after a few minutes
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}
    # TiDB Cloud (and DB_SSL=1) need an encrypted connection; certifi supplies the
    # certificate authorities on every system, Windows included.
    if "tidbcloud.com" in SQLALCHEMY_DATABASE_URI or os.getenv("DB_SSL") == "1":
        import certifi
        SQLALCHEMY_ENGINE_OPTIONS["connect_args"] = {"ssl": {"ca": certifi.where()}}
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Largest upload accepted (profile photos). The app resizes photos before upload.
    MAX_CONTENT_LENGTH = 22 * 1024 * 1024  # thesis PDFs up to 20 MB; photos have their own 2 MB limit

    # Comma-separated list of frontend addresses allowed to call the API
    CORS_ORIGINS = [o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
    if CORS_ORIGINS == ["*"]:
        CORS_ORIGINS = "*"

    # Secret for the scheduler that calls /api/cron/run-checks (e.g. cron-job.org). Empty = off.
    CRON_TOKEN = os.getenv("CRON_TOKEN", "")

    # Address of the React app, used in the links sent by email.
    FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")

    # Outgoing email (SMTP). Leave MAIL_SERVER empty during development: the
    # emails, with their links, are then printed in the Flask terminal instead.
    MAIL_SERVER = os.getenv("MAIL_SERVER", "")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "")
    MAIL_USE_TLS = os.getenv("MAIL_USE_TLS", "1") == "1"
    MAIL_USE_SSL = os.getenv("MAIL_USE_SSL", "0") == "1"
    MAIL_FROM = os.getenv("MAIL_FROM", "") or MAIL_USERNAME or "no-reply@campus-booking.local"
    # Email over HTTPS with Brevo (free plan: 300 emails a day). Needed on Render's free plan,
    # which blocks the SMTP ports. When set, it is used instead of MAIL_SERVER.
    BREVO_API_KEY = os.getenv("BREVO_API_KEY", "")

    VERIFY_TOKEN_HOURS = 24
    RESET_TOKEN_MINUTES = 60

    # Set to "0" in tests so the scheduled checks only run when called directly.
    AUTO_RUN_CHECKS = os.getenv("AUTO_RUN_CHECKS", "1") == "1"
