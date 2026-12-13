import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Iterable
from cryptography.fernet import Fernet
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.domain import AuditLog, RefreshToken, User, UserRole

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
fernet = Fernet(settings.get_fernet_key())

ACCESS_TOKEN_MINUTES = 60
REFRESH_TOKEN_DAYS = 7


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def encrypt_secret(plain: str) -> str:
    return fernet.encrypt(plain.encode()).decode()


def decrypt_secret(token: str) -> str:
    return fernet.decrypt(token.encode()).decode()


def set_rls_context(db: Session, *, tenant_id: int | None, is_super_admin: bool) -> None:
    if db.bind and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.is_super_admin', :sa, true)"), {"sa": "true" if is_super_admin else "false"})
        db.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": str(tenant_id) if tenant_id is not None else ""},
        )


def create_access_token(user: User) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_MINUTES)
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role.value,
        "tenant_id": user.tenant_id,
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(db: Session, user: User) -> str:
    raw = secrets.token_urlsafe(48)
    rt = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw),
        expires_at=datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_DAYS),
    )
    db.add(rt)
    return raw


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido o expirado",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise credentials_exception

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise credentials_exception

    if user.role != UserRole.SUPER_ADMIN and user.tenant and not user.tenant.is_active:
        raise HTTPException(status_code=403, detail="Tenant inactivo o suspendido")

    set_rls_context(db, tenant_id=user.tenant_id, is_super_admin=(user.role == UserRole.SUPER_ADMIN))
    return user


def resolve_tenant_id(
    current_user: User = Depends(get_current_user),
    x_tenant_id: int | None = Header(default=None),
) -> int:
    if current_user.role == UserRole.SUPER_ADMIN:
        return x_tenant_id if x_tenant_id is not None else 1
    if x_tenant_id is not None and x_tenant_id != current_user.tenant_id:
        raise HTTPException(status_code=403, detail="No tiene acceso a otro tenant")
    return current_user.tenant_id


def require_roles(allowed_roles: Iterable[UserRole]):
    allowed = set(allowed_roles)

    def _dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tiene permisos para realizar esta acción",
            )
        return current_user

    return _dependency


def log_audit(
    db: Session,
    *,
    user_id: int | None,
    tenant_id: int | None,
    action: str,
    entity: str,
    entity_id: str | None,
    request: Request | None = None,
    details: dict | None = None,
) -> None:
    ip = "127.0.0.1"
    if request and request.client:
        ip = request.client.host
    entry = AuditLog(
        tenant_id=tenant_id,
        user_id=user_id,
        action=action,
        entity=entity,
        entity_id=entity_id,
        ip_address=ip,
        details=details,
    )
    db.add(entry)
