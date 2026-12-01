from datetime import datetime, timedelta, timezone
import base64
import binascii
import hashlib
import hmac

import jwt
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import settings


password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """
    Hash a password using the recommended password hashing algorithm.
    Used when creating or changing passwords.
    """

    return password_hash.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    """
    Verify passwords stored using either Argon2
    or the existing PBKDF2-SHA256 format.
    """

    # Support Argon2 hashes
    if hashed_password.startswith("$argon2"):
        try:
            return password_hash.verify(
                plain_password,
                hashed_password,
            )
        except Exception:
            return False

    # Hashes written by the old backend (docs/reference/old_backend_reference,
    # core/security.py): pbkdf2_sha256$<iterations>$<salt>$<digest>, where salt
    # and digest are URL-safe base64 without padding and the salt is hashed as
    # decoded bytes.
    if hashed_password.startswith("pbkdf2_sha256$"):
        return _verify_legacy_pbkdf2(plain_password, hashed_password)

    # Unsupported hash format
    return False


def _b64decode_unpadded(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _verify_legacy_pbkdf2(plain_password: str, stored: str) -> bool:
    try:
        if not plain_password:
            return False
        algorithm, iterations, salt_text, digest_text = stored.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iteration_count = int(iterations)
        if not 100_000 <= iteration_count <= 2_000_000:
            return False
        salt = _b64decode_unpadded(salt_text)
        expected_digest = _b64decode_unpadded(digest_text)
        if len(salt) != 16 or len(expected_digest) != 32:
            return False
        actual_digest = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            salt,
            iteration_count,
        )
        return hmac.compare_digest(actual_digest, expected_digest)
    except (ValueError, TypeError, AttributeError, binascii.Error):
        return False


def create_access_token(subject: str) -> str:
    """
    Create a JWT access token for an authenticated user.
    """

    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": subject,
        "exp": expires_at,
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    return token


def decode_access_token(token: str) -> dict | None:
    """
    Decode and validate a JWT access token.
    Returns the payload if valid, otherwise None.
    """

    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )

        return payload

    except InvalidTokenError:
        return None