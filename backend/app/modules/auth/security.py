from datetime import datetime, timedelta, timezone
import base64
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

    # Support existing ERP PBKDF2-SHA256 hashes
    if hashed_password.startswith("pbkdf2_sha256$"):
        try:
            algorithm, iterations, salt, stored_hash = (
                hashed_password.split("$")
            )

            iterations = int(iterations)

            calculated_hash = hashlib.pbkdf2_hmac(
                "sha256",
                plain_password.encode("utf-8"),
                salt.encode("utf-8"),
                iterations,
            )

            calculated_hash_base64 = (
                base64.b64encode(calculated_hash)
                .decode("utf-8")
                .rstrip("=")
            )

            return hmac.compare_digest(
                calculated_hash_base64,
                stored_hash,
            )

        except (ValueError, TypeError):
            return False

    # Unsupported hash format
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