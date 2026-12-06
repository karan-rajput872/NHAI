"""Argon2id password hashing and HS256 JWT token utilities."""

from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import uuid
import jwt
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import Settings, get_settings

_password_hash = PasswordHash.recommended()

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


class PasswordPolicyError(ValueError):
    """Raised when a supplied password violates the password policy."""


class TokenValidationError(Exception):
    """Raised when a JWT access token is missing, malformed, expired, or invalid."""


def validate_password_policy(password: str) -> None:
    """Enforce minimum and maximum password length without echoing the password."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordPolicyError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise PasswordPolicyError(
            f"Password must not exceed {MAX_PASSWORD_LENGTH} characters."
        )


def hash_password(password: str) -> str:
    """Validate password policy and return a salted Argon2id hash."""
    validate_password_policy(password)
    return _password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash in constant time."""
    if not plain_password or not hashed_password:
        return False
    try:
        return bool(_password_hash.verify(plain_password, hashed_password))
    except Exception:
        return False


def create_access_token(
    subject: str,
    *,
    settings: Settings | None = None,
    expires_minutes: int | None = None,
) -> tuple[str, int]:
    """Create a signed JWT access token and return (token, expires_in_seconds)."""
    cfg = settings or get_settings()
    ttl_minutes = expires_minutes if expires_minutes is not None else cfg.access_token_expire_minutes
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=ttl_minutes)
    payload = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(
        payload,
        cfg.resolved_jwt_secret,
        algorithm=cfg.jwt_algorithm,
    )
    return token, ttl_minutes * 60


def decode_access_token(
    token: str,
    *,
    settings: Settings | None = None,
) -> dict:
    """Validate JWT signature, explicit algorithm, expiration, and required subject claim."""
    cfg = settings or get_settings()
    if not token or not token.strip():
        raise TokenValidationError("Missing authentication token.")
    try:
        payload = jwt.decode(
            token.strip(),
            cfg.resolved_jwt_secret,
            algorithms=[cfg.jwt_algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )
    except InvalidTokenError as exc:
        raise TokenValidationError("Invalid or expired authentication token.") from exc

    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise TokenValidationError("Token subject is missing or invalid.")
    return payload


def generate_opaque_token() -> str:
    """Return a cryptographically random URL-safe opaque token."""
    return secrets.token_urlsafe(48)


def hash_opaque_token(token: str) -> str:
    """Return the SHA-256 hex digest of an opaque refresh or action token."""
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


_GOOGLE_JWKS_CLIENT = PyJWKClient("https://www.googleapis.com/oauth2/v3/certs")
_GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}


def verify_google_id_token(
    id_token: str,
    *,
    settings: Settings | None = None,
) -> dict:
    """Verify a Google OIDC ID token signature, issuer, audience, expiry, and email_verified."""
    cfg = settings or get_settings()
    allowed_audiences = cfg.google_client_id_list
    if not allowed_audiences:
        raise TokenValidationError("Google Sign-In is not configured on the server.")
    if not id_token or not id_token.strip():
        raise TokenValidationError("Google credential token is missing.")

    try:
        signing_key = _GOOGLE_JWKS_CLIENT.get_signing_key_from_jwt(id_token.strip())
        claims = jwt.decode(
            id_token.strip(),
            signing_key.key,
            algorithms=["RS256"],
            audience=allowed_audiences,
            options={"require": ["sub", "exp", "iat", "iss", "email"]},
        )
    except InvalidTokenError as exc:
        raise TokenValidationError("Invalid or expired Google credential.") from exc
    except Exception as exc:
        raise TokenValidationError("Unable to verify Google credential.") from exc

    if claims.get("iss") not in _GOOGLE_ISSUERS:
        raise TokenValidationError("Invalid Google token issuer.")
    if claims.get("email_verified") is not True:
        raise TokenValidationError("Google account email address is not verified.")
    return claims
