"""Production safety checks and simple request limits.

With APP_ENV=production the app refuses to start with settings that are only safe on a
laptop (default secret keys, CORS open to every site, no MySQL), so a forgotten setting
fails loudly at deploy time instead of quietly leaving the site open.
"""
import threading
import time
from collections import defaultdict, deque

from flask import current_app, request

from .utils import ApiError

WEAK_SECRETS = {"", "change-me", "change-me-too", "dev-secret-change-me", "secret", "password"}


def check_production_config(config):
    """Return a list of problems that make the configuration unsafe for a live site."""
    problems = []
    for key in ("SECRET_KEY", "JWT_SECRET_KEY"):
        value = config.get(key) or ""
        if value in WEAK_SECRETS or len(value) < 32:
            problems.append(f"{key} must be a long random value (at least 32 characters). "
                            f"Generate one with: python -c \"import secrets; print(secrets.token_hex(32))\"")
    if config.get("SECRET_KEY") and config.get("SECRET_KEY") == config.get("JWT_SECRET_KEY"):
        problems.append("SECRET_KEY and JWT_SECRET_KEY must be different values.")
    origins = config.get("CORS_ORIGINS")
    if not origins or origins == "*" or "*" in origins:
        problems.append("CORS_ORIGINS must list your frontend's address, e.g. https://your-app.vercel.app")
    if str(config.get("SQLALCHEMY_DATABASE_URI", "")).startswith("sqlite"):
        problems.append("DATABASE_URL must point to your MySQL database.")
    if not (config.get("BREVO_API_KEY") or config.get("MAIL_SERVER")):
        problems.append("Email is not set up: set BREVO_API_KEY (or MAIL_SERVER). Students confirm "
                        "their accounts by email.")
    if "localhost" in str(config.get("FRONTEND_URL", "")):
        problems.append("FRONTEND_URL must be your frontend's public address (it is used in emailed links).")
    return problems


class RateLimiter:
    """Counts requests per key in a sliding window, in memory.

    Enough for one server process (a typical free-tier deployment). Behind several
    processes each one counts separately, which still slows an attacker down.
    """

    def __init__(self):
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key, limit, window_seconds):
        """Record a request; raise 429 if the key has gone over the limit."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                wait = int(window_seconds - (now - hits[0])) + 1
                minutes = max(1, round(wait / 60))
                raise ApiError(f"Too many attempts. Please wait {minutes} minute"
                               f"{'s' if minutes != 1 else ''} and try again.", 429, "rate_limited")
            hits.append(now)

    def reset(self):
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def client_ip():
    # In production ProxyFix has already put the real client address in remote_addr.
    return request.remote_addr or "unknown"


def limit(name, per_ip, window_seconds):
    """Limit how often one address may call an endpoint (sign-in, password emails...)."""
    cfg = current_app.config
    if cfg.get("TESTING") and not cfg.get("RATE_LIMITS_IN_TESTS"):
        return  # the test suite signs in many times from one address
    limiter.hit(f"{name}:{client_ip()}", per_ip, window_seconds)
