import asyncio
import logging
from datetime import datetime, timezone
from html import escape

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message,
                           WebAppInfo)
from sqlalchemy import select, update

from . import config
from .core import STAFF, audit
from .models import Order, Product, Session, User

log = logging.getLogger("bot")
bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML")) if config.BOT_TOKEN else None
dp = Dispatcher()


def money(value: int) -> str:
    return f"{value:,}".replace(",", " ") + " so'm"


def order_text(o: Order, title: str) -> str:
    items = "\n".join(f"• {i.qty} × {escape(i.product_name_snapshot)} = {money(i.line_total)}" for i in o.items)
    # Telegram xabari 4096 belgidan oshmasin
    if len(items) > 3000:
        items = items[:3000].rsplit("\n", 1)[0] + "\n…"
    return (f"<b>{title}</b>\n\n📦 <code>{o.order_code}</code>\n{items}\n\n"
            f"<b>Jami:</b> {money(o.total_amount)}\n"
            f"<b>Qabul qiluvchi:</b> {escape(o.recipient_name)}, {escape(o.recipient_phone)}\n"
            f"<b>Manzil:</b> {escape(o.address_text)}")


def order_keyboard(o: Order, accept: bool) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text="📍 Xaritada ochish", url=o.map_url)]]
    if accept:
        rows.append([InlineKeyboardButton(text="✅ Buyurtmani qabul qilish", callback_data=f"accept:{o.id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _staff_chats(s, user_id: int | None = None) -> list[int]:
    q = select(User.telegram_id).where(User.is_active, User.telegram_id.is_not(None), User.role.in_(STAFF))
    if user_id:
        q = q.where(User.id == user_id)
    return list(await s.scalars(q))


async def _send(chat_id: int, text: str, order: Order | None = None, accept: bool = False):
    try:
        await bot.send_message(chat_id, text, reply_markup=order_keyboard(order, accept) if order else None)
        if order:
            await bot.send_location(chat_id, order.lat, order.lng)
    except Exception as e:  # bitta chatdagi xato qolganlarini to'xtatmasin
        log.warning("Xabar yuborilmadi (%s): %s", chat_id, e)


async def notify_order(order_id: int, seller_id: int | None = None, title: str = "🆕 Yangi buyurtma"):
    if not bot:
        return
    async with Session() as s:
        order = await s.get(Order, order_id)
        chats = await _staff_chats(s, seller_id)
    for chat in chats:
        await _send(chat, order_text(order, title), order, accept=seller_id is None)


async def notify_low_stock(product_ids: list[int]):
    if not bot or not product_ids:
        return
    async with Session() as s:
        products = list(await s.scalars(select(Product).where(Product.id.in_(product_ids))))
        chats = await _staff_chats(s)
    for p in products:
        for chat in chats:
            await _send(chat, f"⚠️ <b>Kam qoldi:</b> {escape(p.name)} — {p.stock_qty} dona "
                              f"(chegara: {p.low_stock_threshold})")


async def accept_order(s, order_id: int, user: User) -> bool:
    """Atomik: birinchi bosgan sotuvchi oladi."""
    result = await s.execute(update(Order).where(
        Order.id == order_id, Order.status == "new", Order.assigned_seller_id.is_(None)
    ).values(assigned_seller_id=user.id, status="assigned"))
    if not result.rowcount:
        return False
    audit(s, user.id, "ACCEPT_ORDER", "order", order_id)
    await s.commit()
    return True


@dp.message(CommandStart())
async def start(message: Message, command: CommandObject):
    text = "Sotuv paneli boti. Hisobni ulash uchun saytdagi «Hisob» bo'limida «Telegramni ulash»ni bosing."
    if command.args and message.chat.type == "private":
        async with Session() as s:
            user = await s.scalar(select(User).where(
                User.link_token == command.args, User.is_active,
                User.link_expires > datetime.now(timezone.utc)))
            if user:
                await s.execute(update(User).where(User.telegram_id == message.from_user.id).values(telegram_id=None))
                user.telegram_id = message.from_user.id
                user.link_token = None
                audit(s, user.id, "LINK_TELEGRAM", "user", user.id)
                await s.commit()
                text = "✅ Hisob ulandi."
            else:
                text = "Havola eskirgan. Saytdan yangisini oling."
    kb = None
    if config.WEBAPP_URL.startswith("https://") and message.chat.type == "private":
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
            text="🛍 Ilovani ochish", web_app=WebAppInfo(url=config.WEBAPP_URL))]])
    await message.answer(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("accept:"))
async def accept(call: CallbackQuery):
    order_id = int(call.data.split(":")[1])
    async with Session() as s:
        user = await s.scalar(select(User).where(
            User.telegram_id == call.from_user.id, User.is_active, User.role.in_(STAFF)))
        if not user:
            return await call.answer("Ruxsat yo'q", show_alert=True)
        ok = await accept_order(s, order_id, user)
        order = await s.get(Order, order_id, populate_existing=True)
    await call.answer("Buyurtma sizga biriktirildi" if ok else "Buyurtma allaqachon olingan", show_alert=not ok)
    if order:
        try:
            await call.message.edit_reply_markup(reply_markup=order_keyboard(order, False))
        except Exception:
            pass


async def run_bot():
    while True:
        try:
            await bot.delete_webhook()
            await dp.start_polling(bot, handle_signals=False, close_bot_session=False)
            return
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Polling to'xtadi, 10 soniyadan keyin qayta")
            await asyncio.sleep(10)
