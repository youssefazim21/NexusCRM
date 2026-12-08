"""Authentication helpers: password hashing and session tokens.

Uses only the standard library. Passwords are stored as PBKDF2-HMAC-SHA256
hashes with a per-user random salt.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

PBKDF2_ITERATIONS = 120_000
SESSION_TTL_HOURS = 24 * 7


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    """Return a ``pbkdf2_sha256$iterations$salt_hex$hash_hex`` string."""
    if salt is None:
        salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time verification of a password against a stored hash."""
    try:
        algorithm, iterations, salt_hex, hash_hex = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, int(iterations)
        )
        return hmac.compare_digest(digest, expected)
    except (ValueError, AttributeError):
        return False


def new_token() -> str:
    """Generate a cryptographically secure session token."""
    return secrets.token_urlsafe(32)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat()


def session_expiry(hours: int = SESSION_TTL_HOURS) -> str:
    return iso(utcnow() + timedelta(hours=hours))
