from datetime import datetime

from sqlalchemy import (BigInteger, Boolean, CheckConstraint, DateTime, Float, ForeignKey,
                        LargeBinary, String, Text, func)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from . import config

engine = create_async_engine(config.DATABASE_URL, connect_args=config.DB_ARGS, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def created():
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def user_fk(nullable=True):
    return mapped_column(ForeignKey("users.id"), nullable=nullable, index=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(String(10), default="customer")
    first_name: Mapped[str] = mapped_column(String(80))
    last_name: Mapped[str] = mapped_column(String(80), default="")
    phone: Mapped[str] = mapped_column(String(30), default="")
    email: Mapped[str] = mapped_column(String(200), unique=True)
    avatar_url: Mapped[str | None] = mapped_column(String(200))
    login: Mapped[str] = mapped_column(String(200), unique=True)  # = email
    password_hash: Mapped[str] = mapped_column(String(300))
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    link_token: Mapped[str | None] = mapped_column(String(64), unique=True)
    link_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = created()


class Setting(Base):
    __tablename__ = "settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(60), unique=True)
    value: Mapped[str] = mapped_column(String(10))
    updated_by: Mapped[int | None] = user_fk()
    updated_at: Mapped[datetime] = created()


class Image(Base):
    """Rasmlar bazada: Koyeb/Render diski qayta deployda tozalanadi."""
    __tablename__ = "images"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    content_type: Mapped[str] = mapped_column(String(30))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_by: Mapped[int] = user_fk(False)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (CheckConstraint("stock_qty >= 0", name="stock_not_negative"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(80), default="")
    image_url: Mapped[str | None] = mapped_column(String(200))
    cost_price: Mapped[int] = mapped_column(BigInteger)
    sale_price: Mapped[int] = mapped_column(BigInteger)
    stock_qty: Mapped[int] = mapped_column(default=0)
    low_stock_threshold: Mapped[int] = mapped_column(default=0)
    note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int] = user_fk(False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_code: Mapped[str | None] = mapped_column(String(20), unique=True)
    customer_id: Mapped[int] = user_fk(False)
    assigned_seller_id: Mapped[int | None] = user_fk()
    status: Mapped[str] = mapped_column(String(15), default="new", index=True)
    recipient_name: Mapped[str] = mapped_column(String(160))
    recipient_phone: Mapped[str] = mapped_column(String(30))
    address_text: Mapped[str] = mapped_column(Text)
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    map_url: Mapped[str] = mapped_column(String(200))
    total_amount: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    items: Mapped[list["OrderItem"]] = relationship(lazy="selectin", order_by="OrderItem.id")


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    product_name_snapshot: Mapped[str] = mapped_column(String(200))
    unit_price_snapshot: Mapped[int] = mapped_column(BigInteger)
    qty: Mapped[int]
    line_total: Mapped[int] = mapped_column(BigInteger)


class OrderTransferLog(Base):
    __tablename__ = "order_transfer_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    from_seller_id: Mapped[int | None] = user_fk()
    to_seller_id: Mapped[int | None] = user_fk()
    transferred_by: Mapped[int] = user_fk(False)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = created()


class ReturnLog(Base):
    __tablename__ = "return_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    mode: Mapped[str] = mapped_column(String(15))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    qty: Mapped[int]
    refund_amount: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(Text, default="")
    processed_by: Mapped[int] = user_fk(False)
    created_at: Mapped[datetime] = created()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_user_id: Mapped[int | None] = user_fk()
    action: Mapped[str] = mapped_column(String(40))
    entity_type: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[int | None]
    payload_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = created()
