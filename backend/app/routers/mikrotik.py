from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import encrypt_secret, log_audit, require_roles, resolve_tenant_id
from app.models.domain import HotspotProfile, MikrotikConfig, User, UserRole
from app.repositories import voucher_repo
from app.schemas.schemas import (
    HotspotProfileIn,
    HotspotProfileOut,
    MikrotikConfigIn,
    MikrotikConfigOut,
    MikrotikLimitsUpdate,
)
from app.services.hotspot_service import apply_speed_limits_to_router, sync_profiles_to_router
from app.services.mikrotik import get_mikrotik_gateway
from app.services.portal_template import render_login_html

router = APIRouter(prefix="/api/mikrotik", tags=["MikroTik"])


def _to_out(db: Session, cfg: MikrotikConfig) -> MikrotikConfigOut:
    stock = voucher_repo.count_available_stock_for_mikrotik(db, cfg.tenant_id, cfg.id)
    return MikrotikConfigOut(
        id=cfg.id,
        tenant_id=cfg.tenant_id,
        name=cfg.name,
        host_ip=cfg.host_ip,
        api_port=cfg.api_port,
        api_user=cfg.api_user,
        use_ssl=cfg.use_ssl,
        ssid=cfg.ssid,
        has_wifi_password=bool(cfg.wifi_password_enc),
        is_active=cfg.is_active,
        mode=cfg.mode,
        routeros_version=cfg.routeros_version,
        tunnel_type=cfg.tunnel_type,
        tunnel_ip=cfg.tunnel_ip,
        hotspot_cidr=cfg.hotspot_cidr,
        limite_subida_mbps=cfg.limite_subida_mbps,
        limite_bajada_mbps=cfg.limite_bajada_mbps,
        stock_max=cfg.stock_max,
        stock_low_threshold=cfg.stock_low_threshold,
        stock_available=stock,
        low_stock_alert=stock < cfg.stock_low_threshold,
        last_sync_at=cfg.last_sync_at,
    )


@router.get("", response_model=list[MikrotikConfigOut])
def list_routers(
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR, UserRole.READONLY])),
    db: Session = Depends(get_db),
):
    return [_to_out(db, cfg) for cfg in voucher_repo.list_mikrotiks(db, tenant_id)]


@router.post("", response_model=MikrotikConfigOut, status_code=201)
def create_router(
    request: Request,
    payload: MikrotikConfigIn,
    tenant_id: int = Depends(resolve_tenant_id),
    current_user: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN])),
    db: Session = Depends(get_db),
):
    cfg = MikrotikConfig(
        tenant_id=tenant_id,
        name=payload.name,
        host_ip=payload.host_ip,
        api_port=payload.api_port,
        api_user=payload.api_user,
        api_password_enc=encrypt_secret(payload.api_password or settings.MIKROTIK_DEFAULT_PASSWORD),
        use_ssl=payload.use_ssl,
        ssid=payload.ssid,
        wifi_password_enc=encrypt_secret(payload.wifi_password) if payload.wifi_password else None,
        mode=payload.mode,
        routeros_version=payload.routeros_version,
        tunnel_type=payload.tunnel_type,
        tunnel_ip=payload.tunnel_ip,
        hotspot_cidr=payload.hotspot_cidr,
        stock_max=payload.stock_max,
        stock_low_threshold=payload.stock_low_threshold,
    )
    db.add(cfg)
    db.flush()
    log_audit(
        db,
        user_id=current_user.id,
        tenant_id=tenant_id,
        action="CREATE_MIKROTIK",
        entity="MikrotikConfig",
        entity_id=str(cfg.id),
        request=request,
        details={"name": cfg.name, "host_ip": cfg.host_ip, "tunnel_type": cfg.tunnel_type},
    )
    db.commit()
    db.refresh(cfg)
    return _to_out(db, cfg)


@router.get("/config", response_model=MikrotikConfigOut)
def get_config(
    mikrotik_id: int | None = None,
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR, UserRole.READONLY])),
    db: Session = Depends(get_db),
):
    cfg = voucher_repo.get_active_mikrotik(db, tenant_id, mikrotik_id)
    if not cfg:
        raise HTTPException(status_code=404, detail="No existe configuración de MikroTik para este tenant")
    return _to_out(db, cfg)


@router.put("/config", response_model=MikrotikConfigOut)
def update_config(
    request: Request,
    payload: MikrotikConfigIn,
    mikrotik_id: int | None = None,
    tenant_id: int = Depends(resolve_tenant_id),
    current_user: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN])),
    db: Session = Depends(get_db),
):
    cfg = voucher_repo.get_active_mikrotik(db, tenant_id, mikrotik_id)
    if not cfg:
        return create_router(request=request, payload=payload, tenant_id=tenant_id, current_user=current_user, db=db)

    cfg.name = payload.name
    cfg.host_ip = payload.host_ip
    cfg.api_port = payload.api_port
    cfg.api_user = payload.api_user
    if payload.api_password:
        cfg.api_password_enc = encrypt_secret(payload.api_password)
    cfg.use_ssl = payload.use_ssl
    cfg.ssid = payload.ssid
    if payload.wifi_password is not None:
        cfg.wifi_password_enc = encrypt_secret(payload.wifi_password) if payload.wifi_password else None
    cfg.mode = payload.mode
    cfg.routeros_version = payload.routeros_version
    cfg.tunnel_type = payload.tunnel_type
    cfg.tunnel_ip = payload.tunnel_ip
    cfg.hotspot_cidr = payload.hotspot_cidr
    cfg.stock_max = payload.stock_max
    cfg.stock_low_threshold = payload.stock_low_threshold

    db.flush()
    log_audit(
        db,
        user_id=current_user.id,
        tenant_id=tenant_id,
        action="UPDATE_MIKROTIK_CONFIG",
        entity="MikrotikConfig",
        entity_id=str(cfg.id),
        request=request,
        details={"host_ip": payload.host_ip, "api_port": payload.api_port},
    )
    db.commit()
    db.refresh(cfg)
    return _to_out(db, cfg)


@router.patch("/{mikrotik_id}/limits")
def update_speed_limits(
    mikrotik_id: int,
    request: Request,
    payload: MikrotikLimitsUpdate,
    tenant_id: int = Depends(resolve_tenant_id),
    current_user: User = Depends(require_roles([UserRole.SUPER_ADMIN])),
    db: Session = Depends(get_db),
):
    cfg = voucher_repo.get_active_mikrotik(db, tenant_id, mikrotik_id)
    if not cfg:
        raise HTTPException(status_code=404, detail="MikroTik no encontrado")

    cfg.limite_subida_mbps = payload.limite_subida_mbps
    cfg.limite_bajada_mbps = payload.limite_bajada_mbps

    try:
        apply_result = apply_speed_limits_to_router(cfg)
    except ConnectionError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    log_audit(
        db,
        user_id=current_user.id,
        tenant_id=tenant_id,
        action="UPDATE_SPEED_LIMITS",
        entity="MikrotikConfig",
        entity_id=str(cfg.id),
        request=request,
        details={"subida_mbps": cfg.limite_subida_mbps, "bajada_mbps": cfg.limite_bajada_mbps},
    )
    db.commit()
    return {"mikrotik_id": cfg.id, **apply_result}


@router.post("/{mikrotik_id}/sync-profiles")
def sync_profiles(
    mikrotik_id: int,
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN])),
    db: Session = Depends(get_db),
):
    cfg = voucher_repo.get_active_mikrotik(db, tenant_id, mikrotik_id)
    if not cfg:
        raise HTTPException(status_code=404, detail="MikroTik no encontrado")
    try:
        synced = sync_profiles_to_router(db, tenant_id, cfg)
    except ConnectionError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return {"mikrotik_id": cfg.id, "synced_profiles": synced}


@router.get("/{mikrotik_id}/login-html")
def download_login_html(
    mikrotik_id: int,
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN])),
    db: Session = Depends(get_db),
):
    cfg = voucher_repo.get_active_mikrotik(db, tenant_id, mikrotik_id)
    if not cfg:
        raise HTTPException(status_code=404, detail="MikroTik no encontrado")
    tenant = voucher_repo.get_tenant_by_id(db, tenant_id)
    profiles = voucher_repo.list_active_profiles(db, tenant_id)
    content = render_login_html(tenant, profiles)
    return Response(
        content=content,
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=login.html"},
    )


@router.post("/test")
def test_connection(
    mikrotik_id: int | None = None,
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN])),
    db: Session = Depends(get_db),
):
    cfg = voucher_repo.get_active_mikrotik(db, tenant_id, mikrotik_id)
    if not cfg:
        raise HTTPException(status_code=404, detail="MikroTik no configurado para este tenant")
    gw = get_mikrotik_gateway(cfg)
    try:
        info = gw.test_connection()
        cfg.last_sync_at = datetime.now(timezone.utc)
        db.commit()
        return info
    except ConnectionError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/profiles", response_model=list[HotspotProfileOut])
def list_profiles(
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR, UserRole.READONLY])),
    db: Session = Depends(get_db),
):
    return voucher_repo.list_active_profiles(db, tenant_id)


@router.post("/profiles", response_model=HotspotProfileOut, status_code=201)
def create_profile(
    payload: HotspotProfileIn,
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN])),
    db: Session = Depends(get_db),
):
    if (
        db.query(HotspotProfile)
        .filter(HotspotProfile.tenant_id == tenant_id, HotspotProfile.mikrotik_profile == payload.mikrotik_profile)
        .first()
    ):
        raise HTTPException(status_code=409, detail="Ese perfil MikroTik ya existe en el catálogo del tenant")
    p = HotspotProfile(tenant_id=tenant_id, **payload.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@router.get("/active")
def list_active_sessions(
    mikrotik_id: int | None = None,
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR, UserRole.READONLY])),
    db: Session = Depends(get_db),
):
    cfg = voucher_repo.get_active_mikrotik(db, tenant_id, mikrotik_id)
    if not cfg:
        raise HTTPException(status_code=404, detail="MikroTik no configurado")
    gw = get_mikrotik_gateway(cfg)
    try:
        return gw.get_active_users()
    except ConnectionError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
