import secrets
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .bot import bot
from .core import audit, check_password, current_user, db, hash_password, make_token, user_out
from .models import Image, User

router = APIRouter(prefix="/api")
_attempts: dict[str, list[float]] = {}


class Profile(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    phone: str = Field(min_length=7, max_length=30)
    avatar_url: str | None = Field(None, pattern=r"^/api/images/[0-9a-f]{32}$")


class NewUser(Profile):
    email: str = Field(max_length=200, pattern=r"^\s*[^@\s]+@[^@\s]+\.[^@\s]+\s*$")
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize(cls, v):
        return v.strip().lower()


class Credentials(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=128)


async def create_user(s: AsyncSession, data: NewUser, role: str) -> User:
    user = User(role=role, login=data.email, password_hash=hash_password(data.password),
                **data.model_dump(exclude={"password"}))
    s.add(user)
    try:
        await s.flush()
    except IntegrityError:
        raise HTTPException(409, "Bu email band")
    return user


@router.post("/auth/register")
async def register(data: NewUser, s: AsyncSession = Depends(db)):
    data.avatar_url = None
    user = await create_user(s, data, "customer")
    audit(s, user.id, "REGISTER", "user", user.id)
    await s.commit()
    return {"token": make_token(user), "user": user_out(user)}


@router.post("/auth/login")
async def login(data: Credentials, s: AsyncSession = Depends(db)):
    email = data.email.strip().lower()
    now = time.monotonic()
    recent = [t for t in _attempts.get(email, []) if now - t < 300]
    if len(recent) >= 10:
        raise HTTPException(429, "Ko'p urinish. 5 daqiqadan keyin qayta urining")
    user = await s.scalar(select(User).where(User.login == email, User.is_active))
    if not user or not check_password(data.password, user.password_hash):
        _attempts[email] = recent + [now]
        raise HTTPException(401, "Email yoki parol noto'g'ri")
    _attempts.pop(email, None)
    audit(s, user.id, "LOGIN", "user", user.id)
    await s.commit()
    return {"token": make_token(user), "user": user_out(user)}


@router.get("/me")
async def me(user: User = Depends(current_user)):
    return user_out(user)


@router.patch("/me")
async def update_me(data: Profile, user: User = Depends(current_user), s: AsyncSession = Depends(db)):
    changes = data.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(user, key, value)
    audit(s, user.id, "UPDATE_PROFILE", "user", user.id, **changes)
    await s.commit()
    return user_out(user)


@router.post("/me/telegram-link")
async def telegram_link(user: User = Depends(current_user), s: AsyncSession = Depends(db)):
    if not bot:
        raise HTTPException(503, "Bot sozlanmagan")
    user.link_token = secrets.token_urlsafe(24)
    user.link_expires = datetime.now(timezone.utc) + timedelta(minutes=10)
    await s.commit()
    return {"url": f"https://t.me/{(await bot.me()).username}?start={user.link_token}"}


@router.post("/images")
async def upload(file: UploadFile = File(...), user: User = Depends(current_user), s: AsyncSession = Depends(db)):
    data = await file.read(3 * 1024 * 1024 + 1)
    if len(data) > 3 * 1024 * 1024:
        raise HTTPException(413, "Rasm 3 MB dan katta")
    if data.startswith(b"\xff\xd8\xff"):
        kind = "image/jpeg"
    elif data.startswith(b"\x89PNG"):
        kind = "image/png"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind = "image/webp"
    else:
        raise HTTPException(415, "Faqat JPG, PNG yoki WEBP")
    image = Image(id=secrets.token_hex(16), content_type=kind, data=data, created_by=user.id)
    s.add(image)
    await s.commit()
    return {"url": f"/api/images/{image.id}"}


@router.get("/images/{image_id}")
async def get_image(image_id: str, s: AsyncSession = Depends(db)):
    image = await s.get(Image, image_id)
    if not image:
        raise HTTPException(404, "Rasm topilmadi")
    return Response(image.data, media_type=image.content_type, headers={
        "Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"})
