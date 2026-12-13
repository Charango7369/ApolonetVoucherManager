from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.models.domain import MikrotikConfig, VoucherStatus
from app.repositories import voucher_repo
from app.services.mikrotik import OWN_PARENT_QUEUE_NAME, get_mikrotik_gateway


def format_limit_uptime(duration_minutes: int) -> str:
    if duration_minutes % 1440 == 0:
        return f"{duration_minutes // 1440}d"
    return f"{duration_minutes // 60}h"


def sync_profiles_to_router(db: Session, tenant_id: int, cfg: MikrotikConfig) -> list[str]:
    profiles = voucher_repo.list_active_profiles(db, tenant_id)
    gw = get_mikrotik_gateway(cfg)
    has_parent = bool(cfg.limite_subida_mbps and cfg.limite_bajada_mbps)
    parent_name = OWN_PARENT_QUEUE_NAME if has_parent else None
    synced = []
    for p in profiles:
        gw.ensure_hotspot_profile(
            name=p.mikrotik_profile,
            rate_limit=p.rate_limit,
            session_timeout=format_limit_uptime(p.duration_minutes),
            parent_queue=parent_name,
        )
        synced.append(p.mikrotik_profile)
    return synced


def apply_speed_limits_to_router(cfg: MikrotikConfig) -> dict:
    gw = get_mikrotik_gateway(cfg)
    if cfg.limite_subida_mbps is None or cfg.limite_bajada_mbps is None:
        return {"applied": False, "reason": "Límites vacíos: no se crea cola padre.", "fasttrack_warning": False}

    fasttrack_active = gw.has_active_fasttrack()
    gw.apply_parent_queue(cfg.hotspot_cidr, cfg.limite_subida_mbps, cfg.limite_bajada_mbps)
    return {
        "applied": True,
        "max_limit": f"{cfg.limite_subida_mbps}M/{cfg.limite_bajada_mbps}M",
        "target": cfg.hotspot_cidr,
        "fasttrack_warning": fasttrack_active,
        "warning_detail": (
            "FastTrack está activo en el firewall del router; las colas no verán el tráfico hasta desactivarlo."
            if fasttrack_active
            else None
        ),
    }


def retry_pending_and_reconcile(db: Session, tenant_id: int, cfg: MikrotikConfig, parse_uptime_fn) -> dict:
    gw = get_mikrotik_gateway(cfg)
    pending_vouchers = voucher_repo.list_pending_vouchers(db, tenant_id, cfg.id)
    retried_ok = 0
    for pv in pending_vouchers:
        try:
            gw.create_hotspot_user(
                username=pv.username,
                password=pv.password,
                profile=pv.profile.mikrotik_profile,
                limit_uptime=format_limit_uptime(pv.profile.duration_minutes),
                limit_bytes=pv.profile.data_limit_bytes,
            )
            pv.status = VoucherStatus.DISPONIBLE
            pv.synced_mikrotik = True
            retried_ok += 1
        except ConnectionError:
            break

    mk_users = {u.get("name"): u for u in gw.get_hotspot_users() if u.get("name")}
    mk_active = {a.get("user") for a in gw.get_active_users() if a.get("user")}

    vouchers = voucher_repo.list_syncable_vouchers(db, tenant_id, cfg.id)
    updated = 0
    cleaned_flash = 0
    for v in vouchers:
        if v.status == VoucherStatus.PENDIENTE:
            continue
        u = mk_users.get(v.username)
        if not u:
            continue
        uptime_sec = parse_uptime_fn(u.get("uptime"))
        bytes_total = int(u.get("bytes-in", 0) or 0) + int(u.get("bytes-out", 0) or 0)
        limit_sec = v.profile.duration_minutes * 60
        limit_bytes = v.profile.data_limit_bytes

        new_status = v.status
        if uptime_sec >= limit_sec or (limit_bytes and bytes_total >= limit_bytes):
            new_status = VoucherStatus.EXPIRADO
        elif v.username in mk_active or uptime_sec > 0:
            new_status = VoucherStatus.ACTIVO
            if not v.activated_at:
                v.activated_at = datetime.now(timezone.utc)

        if v.uptime_seconds != uptime_sec or v.bytes_total != bytes_total or v.status != new_status:
            v.uptime_seconds = uptime_sec
            v.bytes_total = bytes_total
            v.status = new_status
            updated += 1

        if v.status == VoucherStatus.EXPIRADO:
            try:
                gw.delete_hotspot_user(v.username)
                cleaned_flash += 1
            except ConnectionError:
                pass

    cfg.last_sync_at = datetime.now(timezone.utc)
    return {
        "retried_pending": retried_ok,
        "synced_checked": len(vouchers),
        "updated": updated,
        "cleaned_from_router": cleaned_flash,
        "active_now": len(mk_active),
    }
