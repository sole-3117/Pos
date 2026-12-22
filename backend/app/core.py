import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from . import config
from .models import AuditLog, Session, User

STAFF = ("seller", "admin")
bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(actual.hex(), digest)


def make_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(days=7)
    return jwt.encode({"sub": str(user.id), "exp": exp}, config.JWT_SECRET, algorithm="HS256")


async def db():
    async with Session() as session:
        yield session


async def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer),
                       s: AsyncSession = Depends(db)) -> User:
    try:
        uid = int(jwt.decode(cred.credentials, config.JWT_SECRET, algorithms=["HS256"])["sub"])
    except Exception:
        raise HTTPException(401, "Qaytadan kiring")
    user = await s.get(User, uid)
    if not user or not user.is_active:
        raise HTTPException(401, "Hisob faol emas")
    return user


def require(*roles):
    async def check(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Ruxsat yo'q")
        return user
    return check


staff = require(*STAFF)
admin = require("admin")


def audit(s: AsyncSession, actor_id: int | None, action: str, entity: str, entity_id: int | None = None, **payload):
    s.add(AuditLog(actor_user_id=actor_id, action=action, entity_type=entity, entity_id=entity_id, payload_json=payload))


def user_out(u: User) -> dict:
    return {"id": u.id, "role": u.role, "first_name": u.first_name, "last_name": u.last_name,
            "phone": u.phone, "email": u.email, "avatar_url": u.avatar_url,
            "telegram_linked": u.telegram_id is not None, "is_active": u.is_active}
