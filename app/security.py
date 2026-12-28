"""Password hashing, session tokens and login throttling (Week 9 - Member B).

Design notes:
- Only the Python standard library is used (no extra crypto dependency).
- Passwords: PBKDF2-HMAC-SHA256 with a per-user 16-byte random salt.
  Stored format: ``pbkdf2_sha256$<iterations>$<salt_b64>$<hash_b64>``.
- Session tokens: 256-bit random opaque tokens; only their SHA-256 digest is
  persisted, so a database leak does not reveal usable bearer tokens.
- Comparisons use ``hmac.compare_digest`` (constant time).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta

ALGORITHM = "pbkdf2_sha256"
SALT_BYTES = 16
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


def _b64e(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


def hash_password(password: str, iterations: int = 600_000, salt: bytes | None = None) -> str:
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string.")
    salt = salt if salt is not None else secrets.token_bytes(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{ALGORITHM}${iterations}${_b64e(salt)}${_b64e(digest)}"


def parse_iterations(stored_hash: str) -> int | None:
    try:
        algorithm, iterations, _salt, _digest = stored_hash.split("$")
    except (AttributeError, ValueError):
        return None
    if algorithm != ALGORITHM:
        return None
    try:
        return int(iterations)
    except ValueError:
        return None


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Constant-time verification. Returns False for malformed or missing hashes."""
    if not stored_hash or not isinstance(password, str):
        return False
    try:
        algorithm, iterations_s, salt_b64, digest_b64 = stored_hash.split("$")
        if algorithm != ALGORITHM:
            return False
        iterations = int(iterations_s)
        salt = _b64d(salt_b64)
        expected = _b64d(digest_b64)
    except (ValueError, TypeError):
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected)


# A fixed dummy hash lets unknown-email logins spend the same CPU time as real
# ones, reducing user enumeration through response timing (OWASP WSTG-IDNT-04).
_DUMMY_SALT = b"labreserve-dummy"


def dummy_verify(password: str, iterations: int) -> None:
    hashlib.pbkdf2_hmac("sha256", (password or "x").encode("utf-8"), _DUMMY_SALT, iterations)


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass
class _FailureState:
    failures: int = 0
    locked_until: datetime | None = None


class LoginThrottle:
    """In-memory brute-force protection keyed by normalized e-mail.

    After ``max_failures`` consecutive failures the account is locked for
    ``lockout`` (HTTP 429). A successful login resets the counter.
    Limitation: state is per-process (documented in the OWASP checklist).
    """

    def __init__(self, max_failures: int, lockout: timedelta) -> None:
        self.max_failures = max_failures
        self.lockout = lockout
        self._state: dict[str, _FailureState] = {}
        self._lock = threading.Lock()

    def seconds_until_unlock(self, key: str, now: datetime) -> int:
        with self._lock:
            st = self._state.get(key)
            if st is None or st.locked_until is None:
                return 0
            if now >= st.locked_until:
                self._state.pop(key, None)
                return 0
            return max(1, int((st.locked_until - now).total_seconds()))

    def register_failure(self, key: str, now: datetime) -> None:
        with self._lock:
            st = self._state.setdefault(key, _FailureState())
            st.failures += 1
            if st.failures >= self.max_failures:
                st.locked_until = now + self.lockout

    def register_success(self, key: str) -> None:
        with self._lock:
            self._state.pop(key, None)
