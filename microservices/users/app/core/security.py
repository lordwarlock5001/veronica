import hashlib
import secrets

import bcrypt


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def generate_reset_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Reset tokens are stored hashed so a DB leak doesn't expose usable tokens."""
    return hashlib.sha256(token.encode()).hexdigest()


# Verified against when the email is unknown, so login takes the same time either way.
DUMMY_PASSWORD_HASH = hash_password("veronica-dummy-password")
