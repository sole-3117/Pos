from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .bot import accept_order, notify_low_stock, notify_order
from .core import STAFF, admin, audit, current_user, db, require, staff
from .models import Order, OrderItem, OrderTransferLog, Product, ReturnLog, Setting, User

router = APIRouter(prefix="/api")
MAX_MONEY = 10**12
SETTING_KEYS = ("allow_return_by_order_id", "allow_manual_return")


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = Field("", max_length=80)
    image_url: str | None = Field(None, pattern=r"^/api/images/[0-9a-f]{32}$")
    cost_price: int = Field(ge=0, le=MAX_MONEY)
    sale_price: int = Field(gt=0, le=MAX_MONEY)
    stock_qty: int = Field(ge=0, le=10**6)
    low_stock_threshold: int = Field(ge=0, le=10**6)
    note: str = Field("", max_length=2000)


class ProductPatch(BaseModel):
    name: str = Field(None, min_length=1, max_length=200)
    category: str = Field(None, max_length=80)
    image_url: str | None = Field(None, pattern=r"^/api/images/[0-9a-f]{32}$")
    cost_price: int = Field(None, ge=0, le=MAX_MONEY)
    sale_price: int = Field(None, gt=0, le=MAX_MONEY)
    stock_qty: int = Field(None, ge=0, le=10**6)
    low_stock_threshold: int = Field(None, ge=0, le=10**6)
    note: str = Field(None, max_length=2000)


class CartLine(BaseModel):
    product_id: int
    qty: int = Field(gt=0, le=1000)


class OrderIn(BaseModel):
    items: list[CartLine] = Field(min_length=1, max_length=100)
    recipient_name: str = Field(min_length=1, max_length=160)
    recipient_phone: str = Field(min_length=7, max_length=30)
    address_text: str = Field(min_length=3, max_length=500)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class StatusIn(BaseModel):
    status: Literal["in_progress", "delivered", "cancelled"]


class TransferIn(BaseModel):
    to_seller_id: int
    note: str = Field("", max_length=500)


class ReturnIn(BaseModel):
    mode: Literal["by_order_id", "manual"]
    order_code: str | None = Field(None, max_length=20)
    product_id: int
    qty: int = Field(gt=0, le=10000)
    reason: str = Field("", max_length=500)


def product_out(p: Product, user: User) -> dict:
    out = {k: getattr(p, k) for k in ("id", "name", "category", "image_url", "sale_price", "stock_qty")}
    if user.role in STAFF:
        out |= {k: getattr(p, k) for k in ("cost_price", "low_stock_threshold", "note")}
    return out


async def orders_out(s: AsyncSession, orders: list[Order]) -> list[dict]:
    ids = [o.assigned_seller_id for o in orders if o.assigned_seller_id]
    names = {u.id: f"{u.first_name} {u.last_name}" for u in await s.scalars(select(User).where(User.id.in_(ids)))}
    returned = dict()
    rows = await s.execute(select(ReturnLog.order_id, ReturnLog.product_id, func.sum(ReturnLog.qty))
                           .where(ReturnLog.order_id.in_([o.id for o in orders]))
                           .group_by(ReturnLog.order_id, ReturnLog.product_id))
    for order_id, product_id, qty in rows:
        returned[order_id, product_id] = int(qty)
    fields = ("id", "order_code", "status", "assigned_seller_id", "recipient_name", "recipient_phone",
              "address_text", "lat", "lng", "map_url", "total_amount", "created_at")
    return [{k: getattr(o, k) for k in fields} | {
        "seller_name": names.get(o.assigned_seller_id),
        "items": [{"product_id": i.product_id, "name": i.product_name_snapshot, "qty": i.qty,
                   "unit_price": i.unit_price_snapshot, "line_total": i.line_total,
                   "returned": returned.get((o.id, i.product_id), 0)} for i in o.items]} for o in orders]


async def lock_products(s: AsyncSession, ids) -> dict[int, Product]:
    # id tartibida qulflash deadlockning oldini oladi
    rows = await s.scalars(select(Product).where(Product.id.in_(list(ids))).order_by(Product.id).with_for_update())
    return {p.id: p for p in rows}


@router.get("/products")
async def products(q: str = "", user: User = Depends(current_user), s: AsyncSession = Depends(db)):
    query = select(Product).where(Product.is_active).order_by(Product.id.desc()).limit(500)
    if q.strip():
        term = q.strip()
        query = query.where(or_(Product.name.icontains(term, autoescape=True),
                                Product.category.icontains(term, autoescape=True)))
    return [product_out(p, user) for p in await s.scalars(query)]


@router.get("/products/low-stock")
async def low_stock(user: User = Depends(staff), s: AsyncSession = Depends(db)):
    rows = await s.scalars(select(Product).where(Product.is_active, Product.stock_qty <= Product.low_stock_threshold)
                           .order_by(Product.stock_qty))
    return [product_out(p, user) for p in rows]


@router.post("/products")
async def add_product(data: ProductIn, tasks: BackgroundTasks, user: User = Depends(staff),
                      s: AsyncSession = Depends(db)):
    p = Product(created_by=user.id, **data.model_dump())
    s.add(p)
    await s.flush()
    audit(s, user.id, "CREATE_PRODUCT", "product", p.id, **data.model_dump())
    await s.commit()
    if p.stock_qty <= p.low_stock_threshold:
        tasks.add_task(notify_low_stock, [p.id])
    return product_out(p, user)


@router.patch("/products/{product_id}")
async def edit_product(product_id: int, data: ProductPatch, tasks: BackgroundTasks,
                       user: User = Depends(staff), s: AsyncSession = Depends(db)):
    p = (await lock_products(s, [product_id])).get(product_id)
    if not p or not p.is_active:
        raise HTTPException(404, "Mahsulot topilmadi")
    was_low = p.stock_qty <= p.low_stock_threshold
    changes = data.model_dump(exclude_unset=True)
    before = {k: getattr(p, k) for k in changes}
    for key, value in changes.items():
        setattr(p, key, value)
    audit(s, user.id, "UPDATE_PRODUCT", "product", p.id, before=before, after=changes)
    await s.commit()
    if not was_low and p.stock_qty <= p.low_stock_threshold:
        tasks.add_task(notify_low_stock, [p.id])
    return product_out(p, user)


@router.post("/orders")
async def create_order(data: OrderIn, tasks: BackgroundTasks, user: User = Depends(require("customer")),
                       s: AsyncSession = Depends(db)):
    wanted: dict[int, int] = {}
    for line in data.items:
        wanted[line.product_id] = wanted.get(line.product_id, 0) + line.qty
    found = await lock_products(s, wanted)
    items, low = [], []
    for pid, qty in wanted.items():
        p = found.get(pid)
        if not p or not p.is_active:
            raise HTTPException(400, "Savatchadagi mahsulot endi sotuvda yo'q")
        if p.stock_qty < qty:
            raise HTTPException(409, f"{p.name}: omborda {p.stock_qty} dona bor")
        was_low = p.stock_qty <= p.low_stock_threshold
        p.stock_qty -= qty
        if not was_low and p.stock_qty <= p.low_stock_threshold:
            low.append(pid)
        items.append(OrderItem(product_id=pid, product_name_snapshot=p.name, unit_price_snapshot=p.sale_price,
                               qty=qty, line_total=p.sale_price * qty))
    order = Order(customer_id=user.id, items=items, total_amount=sum(i.line_total for i in items),
                  map_url=f"https://maps.google.com/?q={data.lat:.6f},{data.lng:.6f}",
                  **data.model_dump(exclude={"items"}))
    s.add(order)
    await s.flush()
    order.order_code = f"ORD-{1000 + order.id}"
    audit(s, user.id, "CREATE_ORDER", "order", order.id, total=order.total_amount)
    await s.commit()
    tasks.add_task(notify_order, order.id)
    tasks.add_task(notify_low_stock, low)
    return {"id": order.id, "order_code": order.order_code, "total_amount": order.total_amount}


@router.get("/orders")
async def list_orders(user: User = Depends(current_user), s: AsyncSession = Depends(db)):
    q = select(Order).order_by(Order.id.desc()).limit(200)
    if user.role == "customer":
        q = q.where(Order.customer_id == user.id)
    elif user.role == "seller":
        q = q.where(or_(Order.assigned_seller_id == user.id,
                        (Order.status == "new") & Order.assigned_seller_id.is_(None)))
    return await orders_out(s, list(await s.scalars(q)))


@router.post("/orders/{order_id}/accept")
async def accept(order_id: int, user: User = Depends(staff), s: AsyncSession = Depends(db)):
    if not await accept_order(s, order_id, user):
        raise HTTPException(409, "Buyurtma allaqachon olingan")
    return {"ok": True}


@router.patch("/orders/{order_id}/status")
async def set_status(order_id: int, data: StatusIn, user: User = Depends(staff), s: AsyncSession = Depends(db)):
    order = await s.get(Order, order_id, with_for_update=True)
    if not order or (user.role == "seller" and order.assigned_seller_id != user.id):
        raise HTTPException(404, "Buyurtma topilmadi")
    allowed = {"new": {"cancelled"}, "assigned": {"in_progress", "cancelled"},
               "in_progress": {"delivered", "cancelled"}}
    if data.status not in allowed.get(order.status, set()):
        raise HTTPException(409, "Bu holatga o'tkazib bo'lmaydi")
    if data.status == "cancelled":
        found = await lock_products(s, [i.product_id for i in order.items])
        for item in order.items:
            found[item.product_id].stock_qty += item.qty
    audit(s, user.id, "UPDATE_ORDER_STATUS", "order", order.id, before=order.status, after=data.status)
    order.status = data.status
    await s.commit()
    return {"ok": True}


@router.post("/orders/{order_id}/transfer")
async def transfer(order_id: int, data: TransferIn, tasks: BackgroundTasks, user: User = Depends(admin),
                   s: AsyncSession = Depends(db)):
    order = await s.get(Order, order_id, with_for_update=True)
    if not order:
        raise HTTPException(404, "Buyurtma topilmadi")
    if order.status not in ("new", "assigned", "in_progress"):
        raise HTTPException(409, "Yopilgan buyurtma ko'chirilmaydi")
    target = await s.get(User, data.to_seller_id)
    if not target or not target.is_active or target.role not in STAFF:
        raise HTTPException(400, "Sotuvchi topilmadi")
    if target.id == order.assigned_seller_id:
        raise HTTPException(409, "Buyurtma shu sotuvchida")
    s.add(OrderTransferLog(order_id=order.id, from_seller_id=order.assigned_seller_id,
                           to_seller_id=target.id, transferred_by=user.id, note=data.note))
    audit(s, user.id, "TRANSFER_ORDER", "order", order.id, from_id=order.assigned_seller_id, to_id=target.id)
    order.assigned_seller_id = target.id
    if order.status == "new":
        order.status = "assigned"
    await s.commit()
    tasks.add_task(notify_order, order.id, target.id, "🔁 Sizga buyurtma ko'chirildi")
    return {"ok": True}


async def read_settings(s: AsyncSession) -> dict[str, bool]:
    stored = {r.key: r.value == "true" for r in await s.scalars(select(Setting))}
    return {key: stored.get(key, False) for key in SETTING_KEYS}


@router.get("/returns/modes")
async def return_modes(user: User = Depends(staff), s: AsyncSession = Depends(db)):
    return await read_settings(s)


@router.post("/returns")
async def make_return(data: ReturnIn, user: User = Depends(staff), s: AsyncSession = Depends(db)):
    modes = await read_settings(s)
    key = "allow_return_by_order_id" if data.mode == "by_order_id" else "allow_manual_return"
    if not modes[key]:
        raise HTTPException(403, "Bu vazvrat rejimi o'chirilgan")
    order = None
    if data.mode == "by_order_id":
        order = await s.scalar(select(Order).where(Order.order_code == (data.order_code or "").strip().upper())
                               .with_for_update())
        if not order or (user.role == "seller" and order.assigned_seller_id != user.id):
            raise HTTPException(404, "Buyurtma topilmadi")
        if order.status != "delivered":
            raise HTTPException(409, "Faqat yetkazilgan buyurtma qaytariladi")
        item = next((i for i in order.items if i.product_id == data.product_id), None)
        if not item:
            raise HTTPException(400, "Bu mahsulot buyurtmada yo'q")
        done = dict((await s.execute(select(ReturnLog.product_id, func.sum(ReturnLog.qty))
                                     .where(ReturnLog.order_id == order.id)
                                     .group_by(ReturnLog.product_id))).all())
        left = item.qty - int(done.get(item.product_id, 0))
        if data.qty > left:
            raise HTTPException(409, f"Ko'pi bilan {left} dona qaytarish mumkin")
    product = (await lock_products(s, [data.product_id])).get(data.product_id)
    if not product:
        raise HTTPException(404, "Mahsulot topilmadi")
    price = item.unit_price_snapshot if order else product.sale_price
    product.stock_qty += data.qty
    record = ReturnLog(mode=data.mode, order_id=order.id if order else None, product_id=product.id,
                       qty=data.qty, refund_amount=price * data.qty, reason=data.reason, processed_by=user.id)
    s.add(record)
    await s.flush()
    if order:
        done[item.product_id] = int(done.get(item.product_id, 0)) + data.qty
        if all(int(done.get(i.product_id, 0)) >= i.qty for i in order.items):
            order.status = "returned"
    audit(s, user.id, "RETURN_PRODUCT", "return", record.id, mode=data.mode, product_id=product.id,
          qty=data.qty, refund=record.refund_amount)
    await s.commit()
    return {"refund_amount": record.refund_amount}
