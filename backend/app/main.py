import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select

from . import config, routes_admin, routes_auth, routes_shop
from .bot import bot, run_bot
from .core import audit, hash_password
from .models import Base, Session, User, engine

logging.basicConfig(level=logging.INFO)
DIST = (Path(__file__).resolve().parents[2] / "frontend" / "dist").resolve()


async def seed_admin():
    if not config.ADMIN_EMAIL or len(config.ADMIN_PASSWORD) < 8:
        return
    async with Session() as s:
        if await s.scalar(select(User.id).where(User.role == "admin", User.is_active).limit(1)):
            return
        if await s.scalar(select(User.id).where(User.login == config.ADMIN_EMAIL)):
            logging.warning("ADMIN_EMAIL oddiy hisobga tegishli, admin yaratilmadi")
            return
        user = User(role="admin", first_name="Admin", last_name="", email=config.ADMIN_EMAIL,
                    login=config.ADMIN_EMAIL, password_hash=hash_password(config.ADMIN_PASSWORD))
        s.add(user)
        await s.flush()
        audit(s, user.id, "SEED_ADMIN", "user", user.id)
        await s.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await seed_admin()
    task = asyncio.create_task(run_bot()) if bot else None
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        await bot.session.close()
    await engine.dispose()


app = FastAPI(title="Sotuv paneli", lifespan=lifespan)
app.include_router(routes_auth.router)
app.include_router(routes_shop.router)
app.include_router(routes_admin.router)


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/{path:path}", include_in_schema=False)
async def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    file = (DIST / path).resolve()
    if file.is_file() and file.is_relative_to(DIST):
        return FileResponse(file)
    if (DIST / "index.html").exists():
        return FileResponse(DIST / "index.html")
    raise HTTPException(404, "Frontend build qilinmagan: cd frontend && npm run build")
