from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import log_audit, require_roles, resolve_tenant_id
from app.models.domain import Sale, User, UserRole, VoucherStatus
from app.repositories import sale_repo, voucher_repo
from app.schemas.schemas import SaleCreateRequest, SaleOut

router = APIRouter(prefix="/api/sales", tags=["Ventas"])


def _to_out(s: Sale) -> SaleOut:
    return SaleOut(
        id=s.id,
        tenant_id=s.tenant_id,
        mikrotik_id=s.mikrotik_id,
        voucher_id=s.voucher_id,
        voucher_username=s.voucher.username if s.voucher else None,
        profile_name=s.voucher.profile.name if s.voucher and s.voucher.profile else None,
        operator_username=s.operator.username if s.operator else None,
        amount_bob=s.amount_bob,
        currency_symbol=s.currency_symbol,
        payment_method=s.payment_method,
        sold_at=s.sold_at,
    )


@router.get("", response_model=list[SaleOut])
def list_sales(
    limit: int = 100,
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR, UserRole.READONLY])),
    db: Session = Depends(get_db),
):
    rows = sale_repo.list_sales(db, tenant_id, limit=limit)
    return [_to_out(s) for s in rows]


@router.post("", response_model=SaleOut)
def register_sale(
    request: Request,
    payload: SaleCreateRequest,
    tenant_id: int = Depends(resolve_tenant_id),
    current_user: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR])),
    db: Session = Depends(get_db),
):
    v = voucher_repo.get_voucher_by_id(db, tenant_id, payload.voucher_id)
    if not v:
        raise HTTPException(status_code=404, detail="Voucher no encontrado")
    if v.status == VoucherStatus.PENDIENTE or not v.synced_mikrotik:
        raise HTTPException(
            status_code=409,
            detail="El voucher está pendiente de sincronizar con el MikroTik y no puede venderse.",
        )
    if v.status != VoucherStatus.DISPONIBLE:
        raise HTTPException(
            status_code=409,
            detail=f"El voucher está en estado {v.status.value} y no puede venderse.",
        )

    tenant = voucher_repo.get_tenant_by_id(db, tenant_id)
    currency = tenant.currency_symbol if tenant else "Bs"
    sale = Sale(
        tenant_id=tenant_id,
        mikrotik_id=v.mikrotik_id,
        voucher_id=v.id,
        operator_id=current_user.id,
        amount_bob=v.profile.price_bob,
        currency_symbol=currency,
        payment_method=payload.payment_method,
    )
    v.status = VoucherStatus.VENDIDO
    db.add(sale)
    db.flush()

    log_audit(
        db,
        user_id=current_user.id,
        tenant_id=tenant_id,
        action="REGISTER_SALE",
        entity="Sale",
        entity_id=str(sale.id),
        request=request,
        details={"voucher": v.username, "amount": float(sale.amount_bob), "currency": currency},
    )
    db.commit()
    db.refresh(sale)
    sale.voucher = v
    sale.operator = current_user
    return _to_out(sale)
