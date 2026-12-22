from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .core import STAFF, admin, audit, db, user_out
from .models import AuditLog, Order, OrderTransferLog, Product, ReturnLog, Setting, User
from .routes_auth import NewUser, create_user
from .routes_shop import read_settings

router = APIRouter(prefix="/api/admin")


class SettingsIn(BaseModel):
    allow_return_by_order_id: bool | None = None
    allow_manual_return: bool | None = None


@router.get("/sellers")
async def sellers(user: User = Depends(admin), s: AsyncSession = Depends(db)):
    rows = await s.scalars(select(User).where(User.role.in_(STAFF)).order_by(User.id))
    return [user_out(u) for u in rows]


@router.post("/sellers")
async def add_seller(data: NewUser, user: User = Depends(admin), s: AsyncSession = Depends(db)):
    seller = await create_user(s, data, "seller")
    audit(s, user.id, "CREATE_SELLER", "user", seller.id, email=seller.email)
    await s.commit()
    return user_out(seller)


async def active_seller(s: AsyncSession, seller_id: int) -> User:
    seller = await s.get(User, seller_id, with_for_update=True)
    if not seller or seller.role != "seller" or not seller.is_active:
        raise HTTPException(404, "Faol sotuvchi topilmadi")
    return seller


@router.post("/sellers/{seller_id}/promote")
async def promote(seller_id: int, user: User = Depends(admin), s: AsyncSession = Depends(db)):
    seller = await active_seller(s, seller_id)
    seller.role = "admin"
    audit(s, user.id, "PROMOTE_TO_ADMIN", "user", seller.id)
    await s.commit()
    return user_out(seller)


@router.delete("/sellers/{seller_id}")
async def remove(seller_id: int, user: User = Depends(admin), s: AsyncSession = Depends(db)):
    seller = await active_seller(s, seller_id)
    seller.is_active = False
    # Ochiq buyurtmalar yana "yangi" bo'ladi, tarixda saqlanadi
    orders = await s.scalars(select(Order).where(
        Order.assigned_seller_id == seller.id, Order.status.in_(("assigned", "in_progress"))).with_for_update())
    for order in orders:
        s.add(OrderTransferLog(order_id=order.id, from_seller_id=seller.id, to_seller_id=None,
                               transferred_by=user.id, note="Sotuvchi o'chirildi"))
        order.assigned_seller_id, order.status = None, "new"
    audit(s, user.id, "DELETE_SELLER", "user", seller.id)
    await s.commit()
    return {"ok": True}


@router.get("/settings")
async def get_settings(user: User = Depends(admin), s: AsyncSession = Depends(db)):
    return await read_settings(s)


@router.patch("/settings")
async def patch_settings(data: SettingsIn, user: User = Depends(admin), s: AsyncSession = Depends(db)):
    changes = data.model_dump(exclude_none=True)
    for key, value in changes.items():
        row = await s.scalar(select(Setting).where(Setting.key == key))
        if not row:
            row = Setting(key=key)
            s.add(row)
        row.value, row.updated_by, row.updated_at = str(value).lower(), user.id, func.now()
    audit(s, user.id, "UPDATE_SETTINGS", "settings", None, **changes)
    await s.commit()
    return await read_settings(s)


@router.get("/stats")
async def stats(user: User = Depends(admin), s: AsyncSession = Depends(db)):
    delivered = await s.scalar(select(func.coalesce(func.sum(Order.total_amount), 0))
                               .where(Order.status.in_(("delivered", "returned"))))
    refunds = await s.scalar(select(func.coalesce(func.sum(ReturnLog.refund_amount), 0))
                             .where(ReturnLog.mode == "by_order_id"))
    manual = await s.scalar(select(func.coalesce(func.sum(ReturnLog.refund_amount), 0))
                            .where(ReturnLog.mode == "manual"))
    return {
        "orders": await s.scalar(select(func.count(Order.id))),
        "sales": int(delivered) - int(refunds) - int(manual),
        "low_stock": await s.scalar(select(func.count(Product.id)).where(
            Product.is_active, Product.stock_qty <= Product.low_stock_threshold)),
        "returns": await s.scalar(select(func.count(ReturnLog.id))),
    }


@router.get("/logs")
async def logs(offset: int = 0, user: User = Depends(admin), s: AsyncSession = Depends(db)):
    rows = await s.execute(select(AuditLog, User.first_name, User.last_name)
                           .outerjoin(User, User.id == AuditLog.actor_user_id)
                           .order_by(AuditLog.id.desc()).offset(max(offset, 0)).limit(50))
    return [{"id": a.id, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id,
             "payload": a.payload_json, "created_at": a.created_at,
             "actor": f"{first} {last}" if first else "—"} for a, first, last in rows]
