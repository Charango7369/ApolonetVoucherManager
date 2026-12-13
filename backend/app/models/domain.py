import enum
import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, Enum,
    ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class UserRole(str, enum.Enum):
    SUPER_ADMIN = "super_admin"
    TENANT_ADMIN = "tenant_admin"
    OPERATOR = "operador"
    READONLY = "solo_lectura"


class VoucherStatus(str, enum.Enum):
    PENDIENTE = "Pendiente"
    DISPONIBLE = "Disponible"
    VENDIDO = "Vendido"
    ACTIVO = "Activo"
    EXPIRADO = "Expirado"
    ANULADO = "Anulado"


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    business_name: Mapped[str] = mapped_column(String(120), nullable=False)
    logo_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_qr_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    hotspot_login_url: Mapped[str] = mapped_column(String(255), default="http://wifi.apolodigital.lat", nullable=False)
    currency_symbol: Mapped[str] = mapped_column(String(10), default="Bs", nullable=False)
    currency_decimals: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="America/La_Paz", nullable=False)
    ticket_width_mm: Mapped[int] = mapped_column(Integer, default=58, nullable=False)
    plan: Mapped[str] = mapped_column(String(50), default="Pro", nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "(role = 'super_admin' AND tenant_id IS NULL) OR (role != 'super_admin' AND tenant_id IS NOT NULL)",
            name="ck_users_tenant_role",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id"), nullable=True, index=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role_enum", values_callable=lambda e: [x.value for x in e]),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    tenant: Mapped["Tenant | None"] = relationship()
    created_vouchers: Mapped[list["Voucher"]] = relationship(back_populates="creator")
    sales: Mapped[list["Sale"]] = relationship(back_populates="operator")


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (Index("ix_refresh_tokens_user_id", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MikrotikConfig(Base):
    __tablename__ = "mikrotik_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False, default="MK-APOLONET-CORE")
    host_ip: Mapped[str] = mapped_column(String(64), nullable=False)
    api_port: Mapped[int] = mapped_column(Integer, nullable=False, default=8728)
    api_user: Mapped[str] = mapped_column(String(64), nullable=False)
    api_password_enc: Mapped[str] = mapped_column(String(512), nullable=False)
    use_ssl: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ssid: Mapped[str] = mapped_column(String(64), default="APOLONET_WIFI", nullable=False)
    wifi_password_enc: Mapped[str | None] = mapped_column(String(512), nullable=True)
    mode: Mapped[str] = mapped_column(String(16), default="real", nullable=False)
    routeros_version: Mapped[str] = mapped_column(String(16), default="v7", nullable=False)
    tunnel_type: Mapped[str] = mapped_column(String(20), default="direct", nullable=False)
    tunnel_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    hotspot_cidr: Mapped[str] = mapped_column(String(32), default="10.50.0.0/24", nullable=False)
    limite_subida_mbps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    limite_bajada_mbps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stock_max: Mapped[int] = mapped_column(Integer, default=150, nullable=False)
    stock_low_threshold: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class HotspotProfile(Base):
    __tablename__ = "hotspot_profiles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_profiles_tenant_name"),
        UniqueConstraint("tenant_id", "mikrotik_profile", name="uq_profiles_tenant_mk_profile"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    mikrotik_profile: Mapped[str] = mapped_column(String(50), nullable=False)
    prefix: Mapped[str] = mapped_column(String(10), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    rate_limit: Mapped[str] = mapped_column(String(32), default="1M/5M", nullable=False)
    data_limit_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    price_bob: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Voucher(Base):
    __tablename__ = "vouchers"
    __table_args__ = (
        UniqueConstraint("mikrotik_id", "username", name="uq_vouchers_mk_username"),
        Index("ix_vouchers_tenant_status_created", "tenant_id", "status", "created_at"),
        CheckConstraint("uptime_seconds >= 0", name="ck_vouchers_uptime_non_neg"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    username: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    password: Mapped[str] = mapped_column(String(32), nullable=False)
    profile_id: Mapped[int] = mapped_column(ForeignKey("hotspot_profiles.id"), nullable=False)
    mikrotik_id: Mapped[int] = mapped_column(ForeignKey("mikrotik_configs.id"), nullable=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[VoucherStatus] = mapped_column(
        Enum(VoucherStatus, name="voucher_status_enum", values_callable=lambda e: [x.value for x in e]),
        default=VoucherStatus.DISPONIBLE,
        nullable=False,
    )
    uptime_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    bytes_total: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    synced_mikrotik: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    profile: Mapped["HotspotProfile"] = relationship()
    creator: Mapped["User"] = relationship(back_populates="created_vouchers")
    sale: Mapped["Sale | None"] = relationship(back_populates="voucher", uselist=False)


class Sale(Base):
    __tablename__ = "sales"
    __table_args__ = (
        Index("ix_sales_tenant_sold_at", "tenant_id", "sold_at"),
        Index("ix_sales_operator_sold_at", "operator_id", "sold_at"),
        CheckConstraint("amount_bob >= 0", name="ck_sales_amount_non_neg"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    mikrotik_id: Mapped[int] = mapped_column(ForeignKey("mikrotik_configs.id"), nullable=False)
    voucher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vouchers.id"), unique=True, nullable=False)
    operator_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    amount_bob: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency_symbol: Mapped[str] = mapped_column(String(10), default="Bs", nullable=False)
    payment_method: Mapped[str] = mapped_column(String(30), default="Efectivo", nullable=False)
    sold_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    voucher: Mapped["Voucher"] = relationship(back_populates="sale")
    operator: Mapped["User"] = relationship(back_populates="sales")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_tenant_created", "tenant_id", "created_at"),
        Index("ix_audit_user_action", "user_id", "action"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id"), nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    entity: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ip_address: Mapped[str] = mapped_column(String(45), nullable=False)
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
