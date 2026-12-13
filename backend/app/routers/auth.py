from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.limiter import limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    get_current_user,
    hash_token,
    log_audit,
    set_rls_context,
    verify_password,
)
from app.models.domain import RefreshToken, User, UserRole
from app.schemas.schemas import LoginRequest, LogoutRequest, RefreshRequest, TokenResponse, UserOut

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])


@router.post("/login", response_model=TokenResponse)
@limiter.limit("10/minute")
def login(request: Request, payload: LoginRequest, db: Session = Depends(get_db)):
    set_rls_context(db, tenant_id=None, is_super_admin=True)
    user = db.query(User).filter(User.username == payload.username).first()
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contraseña incorrectos",
        )
    if user.role != UserRole.SUPER_ADMIN and user.tenant and not user.tenant.is_active:
        raise HTTPException(status_code=403, detail="Tenant inactivo o suspendido")

    access = create_access_token(user)
    refresh = create_refresh_token(db, user)
    log_audit(
        db,
        user_id=user.id,
        tenant_id=user.tenant_id,
        action="LOGIN",
        entity="User",
        entity_id=str(user.id),
        request=request,
    )
    db.commit()
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        tenant_id=user.tenant_id,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(payload: RefreshRequest, db: Session = Depends(get_db)):
    set_rls_context(db, tenant_id=None, is_super_admin=True)
    tok = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_token(payload.refresh_token)).first()
    if not tok or tok.revoked_at is not None or tok.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Refresh token inválido o revocado")

    user = db.get(User, tok.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Usuario inactivo")
    if user.role != UserRole.SUPER_ADMIN and user.tenant and not user.tenant.is_active:
        raise HTTPException(status_code=403, detail="Tenant inactivo o suspendido")

    # Rotación de refresh token
    tok.revoked_at = datetime.now(timezone.utc)
    new_access = create_access_token(user)
    new_refresh = create_refresh_token(db, user)
    db.commit()
    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        tenant_id=user.tenant_id,
    )


@router.post("/logout")
def logout(
    request: Request,
    payload: LogoutRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    if payload and payload.refresh_token:
        tok = (
            db.query(RefreshToken)
            .filter(RefreshToken.token_hash == hash_token(payload.refresh_token), RefreshToken.user_id == current_user.id)
            .first()
        )
        if tok and tok.revoked_at is None:
            tok.revoked_at = now
    else:
        db.query(RefreshToken).filter(
            RefreshToken.user_id == current_user.id, RefreshToken.revoked_at.is_(None)
        ).update({"revoked_at": now})

    log_audit(
        db,
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        action="LOGOUT",
        entity="User",
        entity_id=str(current_user.id),
        request=request,
    )
    db.commit()
    return {"message": "Sesión cerrada correctamente"}


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user
