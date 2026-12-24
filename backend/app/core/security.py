"""Password hashing, bearer tokens and the password policy. Standard library only."""

import base64
import hashlib
import hmac
import re
import secrets
from threading import BoundedSemaphore

from app.core.config import settings

_SCRYPT_R = 8
_SCRYPT_P = 2
# Each check needs 64 MB, so many at once would exhaust a small server. The rest wait.
_checks = BoundedSemaphore(2)
_SALT_BYTES = 16
_KEY_BYTES = 32
_MIN_PASSWORD = 10
_MAX_PASSWORD = 128
# Passwords people reach for first; the policy rejects them regardless of length.
_COMMON_PASSWORDS = frozenset(
    {
        "password12",
        "password123",
        "1234567890",
        "12345678910",
        "qwertyuiop",
        "iloveyou123",
        "welcome123",
        "admin12345",
        "letmein1234",
        "passw0rd123",
        "ventureforge",
        "startup1234",
    }
)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    with _checks:
        return hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=_KEY_BYTES,
            maxmem=256 * 1024 * 1024,
        )


def hash_password(password: str) -> str:
    """Return `scrypt$n$r$p$salt$hash`; the parameters travel with the hash."""
    n = settings.password_scrypt_n
    salt = secrets.token_bytes(_SALT_BYTES)
    key = _derive(password, salt, n, _SCRYPT_R, _SCRYPT_P)
    return f"scrypt${n}${_SCRYPT_R}${_SCRYPT_P}${_b64(salt)}${_b64(key)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, expected = stored.split("$")
        if scheme != "scrypt":
            return False
        actual = _derive(password, _unb64(salt), int(n), int(r), int(p))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, _unb64(expected))


def burn_password_check(password: str) -> None:
    """Spend roughly the cost of a real verification so unknown emails and wrong
    passwords take similar time."""
    verify_password(password, _dummy_hash())


_dummy_cache: list[str] = []


def _dummy_hash() -> str:
    # Built lazily so it uses the configured work factor.
    if not _dummy_cache or f"${settings.password_scrypt_n}$" not in _dummy_cache[0]:
        _dummy_cache[:] = [hash_password("not-a-real-password")]
    return _dummy_cache[0]


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Tokens are high-entropy random values, so an unsalted SHA-256 is sufficient."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_recovery_code() -> str:
    """Twenty random characters grouped for readability, e.g. 'ABCD-EFGH-JKLM-NPQR-STUV'."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(alphabet) for _ in range(20))
    return "-".join(raw[i : i + 4] for i in range(0, 20, 4))


def normalize_recovery_code(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", code.upper())


def hash_recovery_code(code: str) -> str:
    return hash_token(normalize_recovery_code(code))


def constant_time_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def password_problem(password: str, email: str = "") -> str | None:
    """Return a user-facing reason the password is unacceptable, or None."""
    if len(password) < _MIN_PASSWORD:
        return f"Use at least {_MIN_PASSWORD} characters."
    if len(password) > _MAX_PASSWORD:
        return f"Use at most {_MAX_PASSWORD} characters."
    if len(set(password)) < 5:
        return "Use a greater variety of characters."
    lowered = password.lower()
    if lowered in _COMMON_PASSWORDS:
        return "That password is too common."
    local_part = email.split("@")[0].lower()
    if len(local_part) >= 4 and local_part in lowered:
        return "The password must not contain your email name."
    return None
