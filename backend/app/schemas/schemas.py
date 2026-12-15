from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

from app.models.domain import UserRole, VoucherStatus


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    username: str
    full_name: str
    role: UserRole
    tenant_id: int | None = None


class LoginRequest(BaseModel):
    username: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class TenantCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=64)
    business_name: str = Field(min_length=2, max_length=120)
    hotspot_login_url: str = "http://wifi.apolodigital.lat"
    currency_symbol: str = "Bs"
    currency_decimals: int = 2
    timezone: str = "America/La_Paz"
    ticket_width_mm: Literal[58, 80] = 58
    plan: Literal["Basico", "Pro", "WISP"] = "Basico"
    expires_at: datetime | None = None


class TenantUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    business_name: str | None = None
    logo_data: str | None = None
    payment_qr_data: str | None = None
    hotspot_login_url: str | None = None
    currency_symbol: str | None = None
    currency_decimals: int | None = None
    timezone: str | None = None
    ticket_width_mm: Literal[58, 80] | None = None
    plan: Literal["Basico", "Pro", "WISP"] | None = None
    expires_at: datetime | None = None
    is_active: bool | None = None


class TenantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    slug: str
    business_name: str
    logo_data: str | None
    payment_qr_data: str | None
    hotspot_login_url: str
    currency_symbol: str
    currency_decimals: int
    timezone: str
    ticket_width_mm: int
    plan: str
    expires_at: datetime | None
    is_active: bool
    created_at: datetime


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6)
    role: UserRole
    tenant_id: int | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tenant_id: int | None
    username: str
    full_name: str
    role: UserRole
    is_active: bool
    created_at: datetime


class MikrotikConfigIn(BaseModel):
    name: str = "MK-APOLONET-CORE"
    host_ip: str
    api_port: int = 8728
    api_user: str
    api_password: str = ""
    use_ssl: bool = False
    ssid: str = "APOLONET_WIFI"
    wifi_password: str | None = None
    mode: Literal["mock", "real"] = "real"
    routeros_version: Literal["v6", "v7"] = "v7"
    tunnel_type: Literal["direct", "wireguard", "sstp", "openvpn"] = "direct"
    tunnel_ip: str | None = None
    hotspot_cidr: str = "10.50.0.0/24"
    stock_max: int = 150
    stock_low_threshold: int = 10


class MikrotikLimitsUpdate(BaseModel):
    limite_subida_mbps: int | None = Field(default=None, ge=1, le=2000)
    limite_bajada_mbps: int | None = Field(default=None, ge=1, le=2000)


class MikrotikConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tenant_id: int
    name: str
    host_ip: str
    api_port: int
    api_user: str
    use_ssl: bool
    ssid: str
    has_wifi_password: bool = False
    is_active: bool
    mode: str = "real"
    routeros_version: str = "v7"
    tunnel_type: str = "direct"
    tunnel_ip: str | None = None
    hotspot_cidr: str = "10.50.0.0/24"
    limite_subida_mbps: int | None = None
    limite_bajada_mbps: int | None = None
    stock_max: int = 150
    stock_low_threshold: int = 10
    stock_available: int = 0
    low_stock_alert: bool = False
    last_sync_at: datetime | None


class HotspotProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=50)
    mikrotik_profile: str = Field(min_length=2, max_length=50)
    prefix: str = Field(min_length=2, max_length=10)
    duration_minutes: int = Field(ge=5)
    rate_limit: str = "1M/5M"
    data_limit_bytes: int | None = None
    price_bob: Decimal = Field(ge=0)


class HotspotProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tenant_id: int
    name: str
    mikrotik_profile: str
    prefix: str
    duration_minutes: int
    rate_limit: str
    data_limit_bytes: int | None
    price_bob: Decimal


class VoucherGenerateRequest(BaseModel):
    profile_id: int
    quantity: Literal[1, 10, 20, 50, 100] = 1
    mikrotik_id: int | None = None
    queue_if_offline: bool = False


class VoucherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    tenant_id: int
    mikrotik_id: int
    username: str
    password: str
    profile_id: int
    profile_name: str | None = None
    price_bob: Decimal | None = None
    status: VoucherStatus
    uptime_seconds: int
    bytes_total: int
    synced_mikrotik: bool
    created_at: datetime


class VoucherPrintRequest(BaseModel):
    voucher_ids: list[UUID] = Field(min_length=1)
    width_mm: Literal[58, 80] | None = None


class SaleCreateRequest(BaseModel):
    voucher_id: UUID
    payment_method: str = "Efectivo"


class SaleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    tenant_id: int
    mikrotik_id: int
    voucher_id: UUID
    voucher_username: str | None = None
    profile_name: str | None = None
    operator_username: str | None = None
    amount_bob: Decimal
    currency_symbol: str
    payment_method: str
    sold_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tenant_id: int | None
    user_id: int | None
    action: str
    entity: str
    entity_id: str | None
    ip_address: str
    details: dict | None
    created_at: datetime
