from sqlalchemy.orm import Session, joinedload

from app.models.domain import Sale, Voucher


def list_sales(db: Session, tenant_id: int, *, limit: int = 100) -> list[Sale]:
    return (
        db.query(Sale)
        .options(joinedload(Sale.voucher).joinedload(Voucher.profile), joinedload(Sale.operator))
        .filter(Sale.tenant_id == tenant_id)
        .order_by(Sale.sold_at.desc())
        .limit(limit)
        .all()
    )
