from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import hash_password, log_audit, require_roles, resolve_tenant_id
from app.models.domain import Tenant, User, UserRole
from app.schemas.schemas import UserCreate, UserOut

router = APIRouter(prefix="/api/users", tags=["Usuarios"])


@router.get("", response_model=list[UserOut])
def list_users(
    tenant_id: int = Depends(resolve_tenant_id),
    current_user: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN])),
    db: Session = Depends(get_db),
):
    q = db.query(User)
    if current_user.role != UserRole.SUPER_ADMIN:
        q = q.filter(User.tenant_id == tenant_id)
    else:
        q = q.filter((User.tenant_id == tenant_id) | (User.role == UserRole.SUPER_ADMIN))
    return q.order_by(User.id).all()


@router.post("", response_model=UserOut, status_code=201)
def create_user(
    request: Request,
    payload: UserCreate,
    tenant_id: int = Depends(resolve_tenant_id),
    current_user: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN])),
    db: Session = Depends(get_db),
):
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=409, detail="El nombre de usuario ya existe")

    if current_user.role != UserRole.SUPER_ADMIN:
        if payload.role == UserRole.SUPER_ADMIN:
            raise HTTPException(status_code=403, detail="No puede crear usuarios super_admin")
        target_tenant_id = current_user.tenant_id
    else:
        if payload.role == UserRole.SUPER_ADMIN:
            target_tenant_id = None
        else:
            target_tenant_id = payload.tenant_id if payload.tenant_id is not None else tenant_id
            if not db.get(Tenant, target_tenant_id):
                raise HTTPException(status_code=404, detail="Tenant no encontrado")

    u = User(
        tenant_id=target_tenant_id,
        username=payload.username,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(u)
    db.flush()
    log_audit(
        db,
        user_id=current_user.id,
        tenant_id=target_tenant_id,
        action="CREATE_USER",
        entity="User",
        entity_id=str(u.id),
        request=request,
        details={"username": u.username, "role": u.role.value},
    )
    db.commit()
    db.refresh(u)
    return u
