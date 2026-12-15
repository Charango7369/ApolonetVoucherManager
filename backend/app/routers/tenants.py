import base64
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, log_audit, require_roles, resolve_tenant_id
from app.models.domain import HotspotProfile, Tenant, User, UserRole
from app.schemas.schemas import TenantCreate, TenantOut, TenantUpdate

router = APIRouter(prefix="/api/tenants", tags=["Tenants"])


@router.get("", response_model=list[TenantOut])
def list_tenants(
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN])),
    db: Session = Depends(get_db),
):
    return db.query(Tenant).order_by(Tenant.id).all()


@router.post("", response_model=TenantOut, status_code=201)
def create_tenant(
    request: Request,
    payload: TenantCreate,
    current_user: User = Depends(require_roles([UserRole.SUPER_ADMIN])),
    db: Session = Depends(get_db),
):
    if db.query(Tenant).filter(Tenant.slug == payload.slug).first():
        raise HTTPException(status_code=409, detail="El slug de tenant ya existe")

    t = Tenant(**payload.model_dump())
    db.add(t)
    db.flush()

    # Catálogo base inicial para el nuevo tenant (editable por tenant_admin)
    for prof in [
        {"name": "1 Hora", "mikrotik_profile": "Perfil_1H", "prefix": "1H", "duration_minutes": 60, "price_bob": Decimal("3.00")},
        {"name": "3 Horas", "mikrotik_profile": "Perfil_3H", "prefix": "3H", "duration_minutes": 180, "price_bob": Decimal("7.00")},
        {"name": "6 Horas", "mikrotik_profile": "Perfil_6H", "prefix": "6H", "duration_minutes": 360, "price_bob": Decimal("12.00")},
    ]:
        db.add(HotspotProfile(tenant_id=t.id, **prof))

    log_audit(
        db,
        user_id=current_user.id,
        tenant_id=t.id,
        action="CREATE_TENANT",
        entity="Tenant",
        entity_id=str(t.id),
        request=request,
        details={"slug": t.slug, "plan": t.plan},
    )
    db.commit()
    db.refresh(t)
    return t


@router.get("/me", response_model=TenantOut)
def get_my_tenant(
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    t = db.get(Tenant, tenant_id)
    if not t:
        raise HTTPException(status_code=404, detail="Tenant no encontrado")
    return t


@router.patch("/me", response_model=TenantOut)
def update_my_tenant_branding(
    request: Request,
    payload: TenantUpdate,
    tenant_id: int = Depends(resolve_tenant_id),
    current_user: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN])),
    db: Session = Depends(get_db),
):
    t = db.get(Tenant, tenant_id)
    if not t:
        raise HTTPException(status_code=404, detail="Tenant no encontrado")

    data = payload.model_dump(exclude_unset=True)
    if "payment_qr_data" in data and data["payment_qr_data"]:
        qr = data["payment_qr_data"]
        if not qr.startswith("data:image/") or len(qr) > 700_000:
            raise HTTPException(status_code=400, detail="QR inválido o demasiado grande (máx ~500KB)")
    if current_user.role != UserRole.SUPER_ADMIN:
        for restricted in ("name", "plan", "expires_at", "is_active"):
            data.pop(restricted, None)

    for k, v in data.items():
        setattr(t, k, v)

    log_audit(
        db,
        user_id=current_user.id,
        tenant_id=t.id,
        action="UPDATE_TENANT",
        entity="Tenant",
        entity_id=str(t.id),
        request=request,
        details=list(data.keys()),
    )
    db.commit()
    db.refresh(t)
    return t


@router.patch("/{target_tenant_id}", response_model=TenantOut)
def admin_update_tenant(
    target_tenant_id: int,
    request: Request,
    payload: TenantUpdate,
    current_user: User = Depends(require_roles([UserRole.SUPER_ADMIN])),
    db: Session = Depends(get_db),
):
    t = db.get(Tenant, target_tenant_id)
    if not t:
        raise HTTPException(status_code=404, detail="Tenant no encontrado")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(t, k, v)
    log_audit(
        db,
        user_id=current_user.id,
        tenant_id=t.id,
        action="ADMIN_UPDATE_TENANT",
        entity="Tenant",
        entity_id=str(t.id),
        request=request,
        details=list(data.keys()),
    )
    db.commit()
    db.refresh(t)
    return t


@router.get("/{target_tenant_id}/payment-qr")
def get_tenant_payment_qr(target_tenant_id: int, db: Session = Depends(get_db)):
    t = db.get(Tenant, target_tenant_id)
    if not t or not t.payment_qr_data:
        raise HTTPException(status_code=404, detail="QR de pago no configurado")
    header, _, b64 = t.payment_qr_data.partition(",")
    media_type = "image/png"
    if header.startswith("data:") and ";" in header:
        media_type = header[5:].split(";", 1)[0]
    try:
        raw = base64.b64decode(b64 or t.payment_qr_data)
    except Exception:
        raise HTTPException(status_code=500, detail="QR almacenado inválido")
    return Response(content=raw, media_type=media_type)
