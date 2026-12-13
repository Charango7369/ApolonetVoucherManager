import re
import secrets
from datetime import datetime
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decrypt_secret, log_audit, require_roles, resolve_tenant_id
from app.models.domain import MikrotikConfig, User, UserRole, Voucher, VoucherStatus
from app.repositories import voucher_repo
from app.schemas.schemas import VoucherGenerateRequest, VoucherOut, VoucherPrintRequest
from app.services.hotspot_service import format_limit_uptime, retry_pending_and_reconcile
from app.services.mikrotik import get_mikrotik_gateway
from app.services.ticket_pdf import build_thermal_ticket_pdf

router = APIRouter(prefix="/api/vouchers", tags=["Vouchers"])

ALPHANUM_CHARS = "abcdefghjkmnpqrstuvwxyz23456789"


def _gen_single_code(length: int = 6) -> str:
    return "".join(secrets.choice(ALPHANUM_CHARS) for _ in range(length))


def _format_data_limit(data_bytes: int | None) -> str:
    if not data_bytes:
        return "Ilimitado"
    gb = data_bytes / (1024 * 1024 * 1024)
    if gb >= 1 and data_bytes % (1024 * 1024 * 1024) == 0:
        return f"{int(gb)} GB"
    mb = data_bytes / (1024 * 1024)
    if mb >= 1000:
        return f"{mb / 1000:.1f} GB".replace(".", ",")
    return f"{int(mb)} MB"


def _validity_label(duration_minutes: int) -> str:
    if duration_minutes <= 60:
        return "1 día"
    if duration_minutes <= 180:
        return "2 días"
    if duration_minutes <= 360:
        return "3 días"
    days = max(1, duration_minutes // 1440)
    return "1 día" if days == 1 else f"{days} días"


def _to_out(v: Voucher) -> VoucherOut:
    return VoucherOut(
        id=v.id,
        tenant_id=v.tenant_id,
        mikrotik_id=v.mikrotik_id,
        username=v.username,
        password=v.password,
        profile_id=v.profile_id,
        profile_name=v.profile.name if v.profile else None,
        price_bob=v.profile.price_bob if v.profile else None,
        status=v.status,
        uptime_seconds=v.uptime_seconds,
        bytes_total=v.bytes_total,
        synced_mikrotik=v.synced_mikrotik,
        created_at=v.created_at,
    )


@router.get("", response_model=list[VoucherOut])
def list_vouchers(
    status_filter: VoucherStatus | None = None,
    limit: int = 200,
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR, UserRole.READONLY])),
    db: Session = Depends(get_db),
):
    return [_to_out(v) for v in voucher_repo.list_vouchers(db, tenant_id, status_filter=status_filter, limit=limit)]


@router.post("/generate", response_model=list[VoucherOut])
def generate_vouchers(
    request: Request,
    payload: VoucherGenerateRequest,
    tenant_id: int = Depends(resolve_tenant_id),
    current_user: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR])),
    db: Session = Depends(get_db),
):
    profile = voucher_repo.get_profile_by_id(db, tenant_id, payload.profile_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Perfil Hotspot no encontrado")

    cfg = voucher_repo.get_active_mikrotik(db, tenant_id, payload.mikrotik_id)
    if not cfg:
        raise HTTPException(status_code=400, detail="Configure MikroTik antes de generar vouchers")

    current_stock = voucher_repo.count_available_stock_for_mikrotik(db, tenant_id, cfg.id)
    if current_stock + payload.quantity > cfg.stock_max:
        raise HTTPException(
            status_code=409,
            detail=f"Límite de stock alcanzado para proteger la flash del router ({current_stock}/{cfg.stock_max}).",
        )

    gw = get_mikrotik_gateway(cfg)
    limit_uptime = format_limit_uptime(profile.duration_minutes)
    created: list[Voucher] = []

    for _ in range(payload.quantity):
        while True:
            code = _gen_single_code(6)
            if not voucher_repo.username_exists_in_mikrotik(db, cfg.id, code):
                break
        uname = code
        pwd = code
        try:
            gw.create_hotspot_user(
                username=uname,
                password=pwd,
                profile=profile.mikrotik_profile,
                limit_uptime=limit_uptime,
                limit_bytes=profile.data_limit_bytes,
            )
            synced = True
            v_status = VoucherStatus.DISPONIBLE
        except ConnectionError as exc:
            if not payload.queue_if_offline:
                raise HTTPException(status_code=502, detail=f"MikroTik sin conexión; no se pudo generar stock: {exc}")
            synced = False
            v_status = VoucherStatus.PENDIENTE

        v = Voucher(
            tenant_id=tenant_id,
            username=uname,
            password=pwd,
            profile_id=profile.id,
            mikrotik_id=cfg.id,
            created_by=current_user.id,
            status=v_status,
            synced_mikrotik=synced,
        )
        db.add(v)
        created.append(v)

    db.flush()
    log_audit(
        db,
        user_id=current_user.id,
        tenant_id=tenant_id,
        action="GENERATE_VOUCHERS",
        entity="Voucher",
        entity_id=str(len(created)),
        request=request,
        details={"profile": profile.mikrotik_profile, "quantity": payload.quantity, "mikrotik_id": cfg.id},
    )
    db.commit()
    for v in created:
        db.refresh(v)
        v.profile = profile
    return [_to_out(v) for v in created]


@router.post("/{voucher_id}/void", response_model=VoucherOut)
def void_voucher(
    voucher_id: UUID,
    request: Request,
    tenant_id: int = Depends(resolve_tenant_id),
    current_user: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR])),
    db: Session = Depends(get_db),
):
    v = voucher_repo.get_voucher_by_id(db, tenant_id, voucher_id)
    if not v:
        raise HTTPException(status_code=404, detail="Voucher no encontrado")
    if v.status == VoucherStatus.EXPIRADO:
        raise HTTPException(status_code=409, detail="No se puede anular un voucher ya expirado")

    if v.synced_mikrotik:
        cfg = db.get(MikrotikConfig, v.mikrotik_id)
        gw = get_mikrotik_gateway(cfg)
        try:
            gw.delete_hotspot_user(v.username)
        except ConnectionError as exc:
            raise HTTPException(status_code=502, detail=str(exc))

    v.status = VoucherStatus.ANULADO
    log_audit(
        db,
        user_id=current_user.id,
        tenant_id=tenant_id,
        action="VOID_VOUCHER",
        entity="Voucher",
        entity_id=str(v.id),
        request=request,
        details={"username": v.username},
    )
    db.commit()
    return _to_out(v)


@router.post("/print")
def print_vouchers_pdf(
    payload: VoucherPrintRequest,
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR, UserRole.READONLY])),
    db: Session = Depends(get_db),
):
    vouchers = voucher_repo.get_vouchers_by_ids(db, tenant_id, payload.voucher_ids)
    if not vouchers:
        raise HTTPException(status_code=404, detail="No se encontraron vouchers para imprimir")

    for v in vouchers:
        if v.status == VoucherStatus.PENDIENTE or not v.synced_mikrotik:
            raise HTTPException(
                status_code=409,
                detail=f"El voucher {v.username} está pendiente de sincronizar y no puede imprimirse.",
            )

    tenant = voucher_repo.get_tenant_by_id(db, tenant_id)
    cfg = db.get(MikrotikConfig, vouchers[0].mikrotik_id)
    wifi_pwd = decrypt_secret(cfg.wifi_password_enc) if (cfg and cfg.wifi_password_enc) else None
    width_mm = payload.width_mm or (tenant.ticket_width_mm if tenant else 58)

    now_str = datetime.now().strftime("%d/%m/%Y")
    decimals = tenant.currency_decimals if tenant else 2
    ticket_items = [
        {
            "code": v.username,
            "duration_label": v.profile.name,
            "data_limit_label": _format_data_limit(v.profile.data_limit_bytes),
            "validity_label": _validity_label(v.profile.duration_minutes),
            "price_bob": f"{v.profile.price_bob:.{decimals}f}",
            "date_label": now_str,
        }
        for v in vouchers
    ]
    pdf_bytes = build_thermal_ticket_pdf(
        ticket_items,
        width_mm=width_mm,
        business_name=tenant.business_name if tenant else "INTERNET APOLONET",
        wifi_ssid=cfg.ssid if cfg else "APOLONET_WIFI",
        wifi_password=wifi_pwd,
        currency_symbol=tenant.currency_symbol if tenant else "Bs",
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "inline; filename=tickets_apolonet.pdf"},
    )


def _parse_uptime(val: str | None) -> int:
    if not val:
        return 0
    total = 0
    for num, unit in re.findall(r"(\d+)([wdhms])", val):
        n = int(num)
        if unit == "w":
            total += n * 604800
        elif unit == "d":
            total += n * 86400
        elif unit == "h":
            total += n * 3600
        elif unit == "m":
            total += n * 60
        elif unit == "s":
            total += n
    return total


@router.post("/sync")
def sync_vouchers_from_mikrotik(
    mikrotik_id: int | None = None,
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR])),
    db: Session = Depends(get_db),
):
    cfg = voucher_repo.get_active_mikrotik(db, tenant_id, mikrotik_id)
    if not cfg:
        raise HTTPException(status_code=400, detail="MikroTik no configurado")
    try:
        result = retry_pending_and_reconcile(db, tenant_id, cfg, _parse_uptime)
    except ConnectionError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    db.commit()
    return result
