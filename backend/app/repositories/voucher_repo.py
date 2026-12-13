from uuid import UUID
from sqlalchemy.orm import Session, joinedload

from app.models.domain import HotspotProfile, MikrotikConfig, Tenant, Voucher, VoucherStatus


def get_tenant_by_id(db: Session, tenant_id: int) -> Tenant | None:
    return db.get(Tenant, tenant_id)


def get_active_mikrotik(db: Session, tenant_id: int, mikrotik_id: int | None = None) -> MikrotikConfig | None:
    q = db.query(MikrotikConfig).filter(MikrotikConfig.tenant_id == tenant_id, MikrotikConfig.is_active == True)
    if mikrotik_id is not None:
        q = q.filter(MikrotikConfig.id == mikrotik_id)
    return q.first()


def list_mikrotiks(db: Session, tenant_id: int) -> list[MikrotikConfig]:
    return db.query(MikrotikConfig).filter(MikrotikConfig.tenant_id == tenant_id).order_by(MikrotikConfig.id).all()


def get_profile_by_id(db: Session, tenant_id: int, profile_id: int) -> HotspotProfile | None:
    return (
        db.query(HotspotProfile)
        .filter(HotspotProfile.tenant_id == tenant_id, HotspotProfile.id == profile_id)
        .first()
    )


def list_active_profiles(db: Session, tenant_id: int) -> list[HotspotProfile]:
    return (
        db.query(HotspotProfile)
        .filter(HotspotProfile.tenant_id == tenant_id, HotspotProfile.is_active == True)
        .order_by(HotspotProfile.duration_minutes)
        .all()
    )


def list_vouchers(
    db: Session,
    tenant_id: int,
    *,
    status_filter: VoucherStatus | None = None,
    limit: int = 200,
) -> list[Voucher]:
    q = (
        db.query(Voucher)
        .options(joinedload(Voucher.profile))
        .filter(Voucher.tenant_id == tenant_id)
        .order_by(Voucher.created_at.desc())
    )
    if status_filter:
        q = q.filter(Voucher.status == status_filter)
    return q.limit(limit).all()


def get_voucher_by_id(db: Session, tenant_id: int, voucher_id: UUID) -> Voucher | None:
    return (
        db.query(Voucher)
        .options(joinedload(Voucher.profile))
        .filter(Voucher.tenant_id == tenant_id, Voucher.id == voucher_id)
        .first()
    )


def get_vouchers_by_ids(db: Session, tenant_id: int, voucher_ids: list[UUID]) -> list[Voucher]:
    return (
        db.query(Voucher)
        .options(joinedload(Voucher.profile))
        .filter(Voucher.tenant_id == tenant_id, Voucher.id.in_(voucher_ids))
        .all()
    )


def username_exists_in_mikrotik(db: Session, mikrotik_id: int, username: str) -> bool:
    return (
        db.query(Voucher.id)
        .filter(Voucher.mikrotik_id == mikrotik_id, Voucher.username == username)
        .first()
        is not None
    )


def count_available_stock_for_mikrotik(db: Session, tenant_id: int, mikrotik_id: int) -> int:
    return (
        db.query(Voucher.id)
        .filter(
            Voucher.tenant_id == tenant_id,
            Voucher.mikrotik_id == mikrotik_id,
            Voucher.status == VoucherStatus.DISPONIBLE,
            Voucher.synced_mikrotik == True,
        )
        .count()
    )


def list_pending_vouchers(db: Session, tenant_id: int, mikrotik_id: int) -> list[Voucher]:
    return (
        db.query(Voucher)
        .options(joinedload(Voucher.profile))
        .filter(
            Voucher.tenant_id == tenant_id,
            Voucher.mikrotik_id == mikrotik_id,
            Voucher.status == VoucherStatus.PENDIENTE,
        )
        .order_by(Voucher.created_at.asc())
        .all()
    )


def list_syncable_vouchers(db: Session, tenant_id: int, mikrotik_id: int) -> list[Voucher]:
    return (
        db.query(Voucher)
        .options(joinedload(Voucher.profile))
        .filter(
            Voucher.tenant_id == tenant_id,
            Voucher.mikrotik_id == mikrotik_id,
            Voucher.status != VoucherStatus.ANULADO,
        )
        .all()
    )
