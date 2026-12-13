from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import require_roles, resolve_tenant_id
from app.models.domain import User, UserRole
from app.repositories import report_repo, voucher_repo
from app.schemas.schemas import AuditLogOut
from app.services.mikrotik import get_mikrotik_gateway

router = APIRouter(prefix="/api/reports", tags=["Reportes y Monitoreo"])


@router.get("/dashboard")
def get_dashboard(
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR, UserRole.READONLY])),
    db: Session = Depends(get_db),
):
    tenant = voucher_repo.get_tenant_by_id(db, tenant_id)
    tz_name = tenant.timezone if tenant else settings.TZ
    tz = ZoneInfo(tz_name)
    now_local = datetime.now(tz)
    today_start = now_local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    month_start = now_local.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)

    sold_today, income_today = report_repo.get_sales_summary_since(db, tenant_id, today_start)
    sold_month, income_month = report_repo.get_sales_summary_since(db, tenant_id, month_start)
    available_count = report_repo.count_available_vouchers(db, tenant_id)

    cfg = voucher_repo.get_active_mikrotik(db, tenant_id)
    active_sessions = []
    try:
        if cfg:
            active_sessions = get_mikrotik_gateway(cfg).get_active_users()
    except Exception:
        active_sessions = []

    seven_days_ago = (now_local - timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    daily_chart = report_repo.get_daily_sales_chart(db, tenant_id, seven_days_ago, tz_name=tz_name)

    return {
        "active_users": len(active_sessions),
        "available_vouchers": available_count,
        "sold_today": sold_today,
        "income_today_bob": income_today,
        "sold_month": sold_month,
        "income_month_bob": income_month,
        "daily_chart": daily_chart,
    }


@router.get("/sales")
def sales_report(
    from_date: date | None = None,
    to_date: date | None = None,
    tenant_id: int = Depends(resolve_tenant_id),
    _: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN, UserRole.OPERATOR, UserRole.READONLY])),
    db: Session = Depends(get_db),
):
    tenant = voucher_repo.get_tenant_by_id(db, tenant_id)
    tz_name = tenant.timezone if tenant else settings.TZ
    return report_repo.get_sales_by_profile_and_operator(db, tenant_id, from_date=from_date, to_date=to_date, tz_name=tz_name)


@router.get("/audit", response_model=list[AuditLogOut])
def get_audit_logs(
    limit: int = 100,
    tenant_id: int = Depends(resolve_tenant_id),
    current_user: User = Depends(require_roles([UserRole.SUPER_ADMIN, UserRole.TENANT_ADMIN])),
    db: Session = Depends(get_db),
):
    scope_tid = None if current_user.role == UserRole.SUPER_ADMIN else tenant_id
    return report_repo.list_audit_logs(db, scope_tid, limit=limit)
