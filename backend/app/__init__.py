import hmac
import time

import click
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_jwt_extended.exceptions import JWTExtendedException
from jwt.exceptions import PyJWTError

from . import rules
from .config import Config
from .extensions import db, jwt
from .models import User
from .security import check_production_config
from .utils import ApiError, error_response

_last_checks = {"at": 0.0}


def create_app(config_overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    # On the live server, refuse to start with settings that are only safe on a laptop.
    if app.config.get("IS_PRODUCTION") and not app.config.get("TESTING"):
        problems = check_production_config(app.config)
        if problems:
            raise RuntimeError("Unsafe production settings (APP_ENV=production):\n  - "
                               + "\n  - ".join(problems))
        # Hosting platforms put a proxy in front of the app: trust it for the client address.
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    jwt.init_app(app)

    # Say clearly which database is in use, so a missing .env is noticed at once.
    if not app.config.get("TESTING"):
        uri = app.config["SQLALCHEMY_DATABASE_URI"]
        if uri.startswith("sqlite"):
            print("\n*** WARNING: no DATABASE_URL found in backend/.env, so the app is using a "
                  "local SQLite file (booking.db), NOT MySQL.\n*** Copy .env.example to .env "
                  "in the backend folder and restart Flask.\n", flush=True)
        else:
            safe = uri.split("@")[-1]
            print(f" * Database: MySQL at {safe}", flush=True)
    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    @jwt.user_lookup_loader
    def load_user(_header, payload):
        user = db.session.get(User, int(payload["sub"]))
        # A deactivated account is signed out everywhere on its next request
        return None if user is None or user.deactivated_at else user

    @jwt.unauthorized_loader
    def missing_token(reason):
        return jsonify({"error": "Please log in."}), 401

    @jwt.invalid_token_loader
    def bad_token(reason):
        return jsonify({"error": "Your session is invalid. Please log in again."}), 401

    @jwt.expired_token_loader
    def expired_token(_header, _payload):
        return jsonify({"error": "Your session has expired. Please log in again."}), 401

    from .routes import (admin, analytics, announcements, auth, bookings, photos, resources, schedule,
                         theses)
    for module in (auth, resources, bookings, admin, analytics, photos, schedule, announcements, theses):
        app.register_blueprint(module.bp)

    app.register_error_handler(ApiError, error_response)

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if app.config.get("IS_PRODUCTION"):
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response

    @app.get("/api/health")
    def health():
        """Is the API up, and can it reach the database? Says what is wrong without secrets."""
        from sqlalchemy import inspect, text
        info = {"api": "ok", "production": bool(app.config.get("IS_PRODUCTION")),
                "email": "brevo" if app.config.get("BREVO_API_KEY") else
                         "smtp" if app.config.get("MAIL_SERVER") else "not set (printed to log)"}
        try:
            db.session.execute(text("SELECT 1"))
            tables = set(inspect(db.engine).get_table_names())
            needed = {"users", "resources", "bookings", "usage_logs", "notifications", "opening_hours",
                      "closures", "waitlist_entries", "profile_photos", "score_events",
                      "maintenance_records"}
            missing = sorted(needed - tables)
            info["database"] = "ok" if not missing else "connected, but tables are missing"
            if missing:
                info["missing_tables"] = missing
                info["fix"] = "Run: flask --app wsgi init-db (with DATABASE_URL pointing here)"
            else:
                cols = {c["name"] for c in inspect(db.engine).get_columns("users")}
                if {c.name for c in User.__table__.columns} - cols:
                    info["database"] = "connected, but older than the code"
                    info["fix"] = "Run: flask --app wsgi upgrade-db (with DATABASE_URL pointing here)"
                else:
                    info["admins"] = User.query.filter_by(role="admin").count()
            status = 200 if info["database"] == "ok" else 503
        except Exception as err:  # noqa: BLE001
            db.session.rollback()
            text_ = str(err)
            hint = "Check DATABASE_URL (host, port 4000, user with its prefix, password, database name)."
            if "insecure transport" in text_ or "SSL" in text_ or "ssl" in text_:
                hint = "TiDB needs SSL: deploy the latest code (config.py turns SSL on for tidbcloud.com)."
            elif "Access denied" in text_:
                hint = "Wrong TiDB user or password in DATABASE_URL (the user looks like 2aBcD3eF.root)."
            elif "Unknown database" in text_:
                hint = "The database name in DATABASE_URL does not exist: CREATE DATABASE booking_system;"
            elif "Can't connect" in text_ or "timed out" in text_:
                hint = "Cannot reach the database host: check the host and port 4000 in DATABASE_URL."
            info.update(database="error", error_type=type(err).__name__, fix=hint)
            status = 503
        return jsonify(info), status

    @app.route("/api/cron/run-checks", methods=["GET", "POST"])
    def cron_run_checks():
        """For an outside scheduler (e.g. cron-job.org) every few minutes. It runs reminders,
        no-shows, overdue alerts and maintenance checks, and keeps a free server awake.
        Needs CRON_TOKEN, sent as the X-Cron-Token header or ?token=."""
        expected = app.config.get("CRON_TOKEN") or ""
        given = request.headers.get("X-Cron-Token") or request.args.get("token") or ""
        if not expected:
            return jsonify({"error": "Not found."}), 404
        if not hmac.compare_digest(given.encode(), expected.encode()):
            return jsonify({"error": "Wrong token."}), 403
        from .services.checks import run_checks
        _last_checks["at"] = time.time()
        try:
            return jsonify({"ok": True, **run_checks()})
        except Exception as err:  # noqa: BLE001 - report the kind of failure, never secrets
            db.session.rollback()
            app.logger.exception("Cron checks failed")
            return jsonify({"ok": False, "error_type": type(err).__name__,
                            "see": "/api/health for what is wrong"}), 500

    @app.errorhandler(404)
    def not_found(_e):
        return jsonify({"error": "Not found."}), 404

    @app.errorhandler(413)
    def too_large(_e):
        return jsonify({"error": "The file is too large. Photos must be under 2 MB and thesis PDFs under 20 MB."}), 413

    @app.errorhandler(JWTExtendedException)
    @app.errorhandler(PyJWTError)
    def jwt_error(_e):
        return jsonify({"error": "Please log in again."}), 401

    @app.before_request
    def maybe_run_checks():
        """Run the scheduled checks at most once a minute while the API is in use."""
        if not app.config.get("AUTO_RUN_CHECKS"):
            return
        if time.time() - _last_checks["at"] < rules.CHECKS_MIN_INTERVAL_SECONDS:
            return
        _last_checks["at"] = time.time()
        from .services.checks import run_checks
        try:
            run_checks()
        except Exception:  # never block a user's request because of a background check
            db.session.rollback()
            app.logger.exception("Scheduled checks failed")

    @app.cli.command("init-db")
    def init_db():
        """Create all tables and the default opening hours (no accounts, no demo data)."""
        from .services.hours import ensure_default_hours
        db.create_all()
        ensure_default_hours()
        click.echo("Tables created, with default opening hours. Next: flask create-admin")

    @app.cli.command("create-admin")
    @click.option("--email", prompt="Administrator email")
    @click.option("--name", prompt="Full name")
    @click.password_option(prompt="Password (at least 10 characters)")
    def create_admin(email, name, password):
        """Create (or promote) an administrator account with a password you choose."""
        email = email.strip().lower()
        if len(password) < 10 or password.isdigit() or password.isalpha():
            raise click.ClickException("Use at least 10 characters with letters and numbers.")
        user = User.query.filter_by(email=email).first()
        if user is None:
            user = User(email=email, full_name=name.strip(), role="admin")
            db.session.add(user)
        user.role = "admin"
        user.department = None
        user.email_verified = True
        user.set_password(password)
        user.failed_logins = 0      # also unlocks an account locked by wrong passwords
        user.locked_until = None
        db.session.commit()
        click.echo(f"Administrator ready: {email}. Sign in and add staff from the Users page.")

    @app.cli.command("seed-resources")
    def seed_resources_command():
        """Add the sample library and laboratory resources only (no accounts)."""
        from .seed import seed_resources
        db.create_all()
        click.echo(seed_resources())

    @app.cli.command("seed-books")
    def seed_books_command():
        """Add the library's 100 books (skips any already there; no accounts)."""
        from .books import seed_books
        db.create_all()
        click.echo(seed_books())

    @app.cli.command("seed-lab-equipment")
    def seed_lab_equipment_command():
        """Add the laboratory's 35 equipment items (skips any already there; no accounts)."""
        from .lab_equipment import seed_lab_equipment
        db.create_all()
        click.echo(seed_lab_equipment())

    @app.cli.command("upgrade-db")
    def upgrade_db():
        """Add columns introduced after the first release to an existing database."""
        from sqlalchemy import inspect, text
        db.create_all()
        columns = {c["name"] for c in inspect(db.engine).get_columns("users")}
        added = []
        with db.engine.begin() as conn:
            if "email_verified" not in columns:
                # Accounts that already exist were created before verification, so mark them verified.
                conn.execute(text("ALTER TABLE users ADD COLUMN email_verified BOOLEAN NOT NULL DEFAULT 1"))
                added.append("users.email_verified")
            if "email_verified_at" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN email_verified_at DATETIME NULL"))
                added.append("users.email_verified_at")
            if "photo_key" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN photo_key VARCHAR(40) NULL"))
                added.append("users.photo_key")

            # Staff feedback on approvals and rejections
            mysql = db.engine.dialect.name == "mysql"
            note_cols = {c["name"]: c for c in inspect(db.engine).get_columns("notifications")}
            if "feedback" not in note_cols:
                conn.execute(text("ALTER TABLE notifications ADD COLUMN feedback TEXT NULL"))
                added.append("notifications.feedback")
            if "sender_id" not in note_cols:
                if mysql:
                    conn.execute(text(
                        "ALTER TABLE notifications ADD COLUMN sender_id INTEGER NULL, "
                        "ADD CONSTRAINT fk_notifications_sender FOREIGN KEY (sender_id) "
                        "REFERENCES users (id) ON DELETE SET NULL"))
                else:
                    conn.execute(text("ALTER TABLE notifications ADD COLUMN sender_id INTEGER NULL"))
                added.append("notifications.sender_id")
            # Staff departments: library staff handle library bookings, laboratory staff lab bookings
            if "department" not in columns:
                kind = "ENUM('library','laboratory')" if mysql else "VARCHAR(10)"
                conn.execute(text(f"ALTER TABLE users ADD COLUMN department {kind} NULL"))
                added.append("users.department")
                # Give existing staff a department from their email or name; the admin can change it.
                staff = conn.execute(text(
                    "SELECT id, email, full_name FROM users WHERE role = 'staff'")).fetchall()
                for uid, email, name in staff:
                    words = f"{email} {name}".lower()
                    dept = "library" if "librar" in words else "laboratory" if "lab" in words else None
                    if dept:
                        conn.execute(text("UPDATE users SET department = :d WHERE id = :i"),
                                     {"d": dept, "i": uid})
                        added.append(f"{email} set to {dept}")
            booking_cols = {c["name"]: c for c in inspect(db.engine).get_columns("bookings")}
            if mysql and "TEXT" not in str(booking_cols["decision_note"]["type"]).upper():
                conn.execute(text("ALTER TABLE bookings MODIFY decision_note TEXT NULL"))
                added.append("bookings.decision_note (now TEXT)")

            # Reminders, condition at return, notification links
            new_columns = [
                ("bookings", "start_reminder_sent", "BOOLEAN NOT NULL DEFAULT 0"),
                ("bookings", "due_reminder_sent", "BOOLEAN NOT NULL DEFAULT 0"),
                ("users", "email_reminders", "BOOLEAN NOT NULL DEFAULT 1"),
                ("usage_logs", "return_condition",
                 "ENUM('ok','damaged','missing_parts') NULL" if mysql else "VARCHAR(13) NULL"),
                ("usage_logs", "return_note", "TEXT NULL"),
                ("notifications", "link", "VARCHAR(255) NULL"),
                ("users", "failed_logins", "INTEGER NOT NULL DEFAULT 0"),
                ("users", "locked_until", "DATETIME NULL"),
                # Accounts made by an administrator; existing accounts count as already set up
                ("users", "activated", "BOOLEAN NOT NULL DEFAULT 1"),
                ("users", "invited_at", "DATETIME NULL"),
                ("users", "deactivated_at", "DATETIME NULL"),
                ("users", "thesis_terms_at", "DATETIME NULL"),
            ]
            for table, column, kind in new_columns:
                if column not in {c["name"] for c in inspect(db.engine).get_columns(table)}:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {kind}"))
                    added.append(f"{table}.{column}")
            if mysql:
                reason = {c["name"]: c for c in inspect(db.engine).get_columns("maintenance_records")}["reason"]
                if "damage" not in (getattr(reason["type"], "enums", None) or []):
                    conn.execute(text("ALTER TABLE maintenance_records MODIFY reason "
                                      "ENUM('usage_count','time_interval','manual','damage') NOT NULL"))
                    added.append("maintenance_records.reason (now includes damage)")
        # Default opening hours for any area that has none yet
        from .services.hours import ensure_default_hours
        for area in ensure_default_hours():
            added.append(f"default opening hours for the {area}")
        click.echo("Added: " + ", ".join(added) if added else "Database is already up to date.")

    @app.cli.command("seed")
    @click.option("--with-history", is_flag=True,
                  help="Also add 30 days of past demo bookings for the analytics page.")
    def seed_command(with_history):
        """Create tables and load demo users and resources."""
        if app.config.get("IS_PRODUCTION"):
            raise click.ClickException(
                "seed creates demo accounts with a published password, so it is disabled when "
                "APP_ENV=production. Use: flask init-db, flask create-admin, and optionally "
                "flask seed-resources.")
        from .seed import seed, seed_history
        db.create_all()
        click.echo(seed())
        if with_history:
            click.echo(seed_history())

    @app.cli.command("run-checks")
    def run_checks_command():
        """Mark no-shows, send overdue alerts, flag due equipment, end suspensions."""
        from .services.checks import run_checks
        click.echo(run_checks())

    return app
