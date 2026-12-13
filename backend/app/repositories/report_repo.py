from datetime import date, datetime
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.domain import AuditLog, HotspotProfile, Sale, User, Voucher, VoucherStatus


def _local_sale_date(db: Session, tz_name: str):
    dialect = db.bind.dialect.name if db.bind else "postgresql"
    if dialect == "postgresql":
        return func.date(func.timezone(tz_name, Sale.sold_at))
    return func.date(Sale.sold_at)


def get_sales_summary_since(db: Session, tenant_id: int, since_dt: datetime) -> tuple[int, float]:
    count, total = (
        db.query(
            func.count(Sale.id),
            func.coalesce(func.sum(Sale.amount_bob), 0),
        )
        .filter(Sale.tenant_id == tenant_id, Sale.sold_at >= since_dt)
        .one()
    )
    return int(count or 0), float(total or 0)


def count_available_vouchers(db: Session, tenant_id: int) -> int:
    return (
        db.query(func.count(Voucher.id))
        .filter(Voucher.tenant_id == tenant_id, Voucher.status == VoucherStatus.DISPONIBLE)
        .scalar()
        or 0
    )


def get_daily_sales_chart(db: Session, tenant_id: int, since_dt: datetime, tz_name: str = "America/La_Paz") -> list[dict]:
    day_expr = _local_sale_date(db, tz_name)
    rows = (
        db.query(day_expr.label("day"), func.coalesce(func.sum(Sale.amount_bob), 0).label("total"))
        .filter(Sale.tenant_id == tenant_id, Sale.sold_at >= since_dt)
        .group_by(day_expr)
        .order_by(day_expr)
        .all()
    )
    return [{"date": str(r.day), "total_bob": float(r.total)} for r in rows]


def get_sales_by_profile_and_operator(
    db: Session,
    tenant_id: int,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
    tz_name: str = "America/La_Paz",
) -> dict:
    day_expr = _local_sale_date(db, tz_name)
    q_profile = (
        db.query(
            HotspotProfile.name.label("label"),
            func.count(Sale.id).label("count"),
            func.coalesce(func.sum(Sale.amount_bob), 0).label("total_bob"),
        )
        .join(Voucher, Sale.voucher_id == Voucher.id)
        .join(HotspotProfile, Voucher.profile_id == HotspotProfile.id)
        .filter(Sale.tenant_id == tenant_id)
    )
    q_op = (
        db.query(
            User.username.label("label"),
            func.count(Sale.id).label("count"),
            func.coalesce(func.sum(Sale.amount_bob), 0).label("total_bob"),
        )
        .join(User, Sale.operator_id == User.id)
        .filter(Sale.tenant_id == tenant_id)
    )
    if from_date:
        q_profile = q_profile.filter(day_expr >= from_date)
        q_op = q_op.filter(day_expr >= from_date)
    if to_date:
        q_profile = q_profile.filter(day_expr <= to_date)
        q_op = q_op.filter(day_expr <= to_date)

    return {
        "by_profile": [
            {"label": r.label, "count": int(r.count), "total_bob": float(r.total_bob)}
            for r in q_profile.group_by(HotspotProfile.name).all()
        ],
        "by_operator": [
            {"label": r.label, "count": int(r.count), "total_bob": float(r.total_bob)}
            for r in q_op.group_by(User.username).all()
        ],
    }


def list_audit_logs(db: Session, tenant_id: int | None, *, limit: int = 100) -> list[AuditLog]:
    q = db.query(AuditLog)
    if tenant_id is not None:
        q = q.filter(AuditLog.tenant_id == tenant_id)
    return q.order_by(AuditLog.created_at.desc()).limit(limit).all()
