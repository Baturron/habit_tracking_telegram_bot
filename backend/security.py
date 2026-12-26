from datetime import datetime, timedelta

import jwt
from passlib.context import CryptContext

from backend.settings import settings

password_context = CryptContext(
    schemes=["bcrypt_sha256", "bcrypt"],
    deprecated="auto",
)


def hash_password(password: str) -> str:
    return password_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_context.verify(password, password_hash)


def create_access_token(telegram_id: int) -> str:
    expires_at = datetime.utcnow() + timedelta(
        minutes=settings.jwt_expiration_minutes
    )
    payload = {
        "sub": str(telegram_id),
        "exp": expires_at,
        "iat": datetime.utcnow(),
    }
    return jwt.encode(
        payload,
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> int:
    payload = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
    )
    return int(payload["sub"])
