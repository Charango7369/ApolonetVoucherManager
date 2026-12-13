from decimal import Decimal
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import encrypt_secret, hash_password, set_rls_context
from app.models.domain import HotspotProfile, MikrotikConfig, Tenant, User, UserRole


def seed_initial_data(db: Session) -> None:
    set_rls_context(db, tenant_id=None, is_super_admin=True)

    tenant = db.query(Tenant).filter(Tenant.slug == "apolonet").first()
    if not tenant:
        tenant = Tenant(
            name="APOLONET",
            slug="apolonet",
            business_name="INTERNET APOLONET",
            currency_symbol="Bs",
            currency_decimals=2,
            timezone="America/La_Paz",
            ticket_width_mm=58,
            plan="Pro",
            is_active=True,
        )
        db.add(tenant)
        db.flush()

    if not db.query(User).filter(User.username == "superadmin").first():
        db.add(
            User(
                tenant_id=None,
                username="superadmin",
                full_name="Super Admin ApoloDigital",
                password_hash=hash_password("ApoloSuper2026!"),
                role=UserRole.SUPER_ADMIN,
            )
        )
    if not db.query(User).filter(User.username == "admin").first():
        db.add(
            User(
                tenant_id=tenant.id,
                username="admin",
                full_name="Administrador APOLONET",
                password_hash=hash_password("ApoloAdmin2026!"),
                role=UserRole.TENANT_ADMIN,
            )
        )
    if not db.query(User).filter(User.username == "caja1").first():
        db.add(
            User(
                tenant_id=tenant.id,
                username="caja1",
                full_name="Operador Caja 1",
                password_hash=hash_password("ApoloCaja2026!"),
                role=UserRole.OPERATOR,
            )
        )

    if not db.query(MikrotikConfig).filter(MikrotikConfig.tenant_id == tenant.id).first():
        db.add(
            MikrotikConfig(
                tenant_id=tenant.id,
                name="MK-APOLONET-CORE",
                host_ip=settings.MIKROTIK_DEFAULT_HOST,
                api_port=settings.MIKROTIK_DEFAULT_PORT,
                api_user=settings.MIKROTIK_DEFAULT_USER,
                api_password_enc=encrypt_secret(settings.MIKROTIK_DEFAULT_PASSWORD),
                use_ssl=False,
                ssid="APOLONET_WIFI",
                wifi_password_enc=encrypt_secret("apolonetwifi"),
                is_active=True,
            )
        )

    default_profiles = [
        {"name": "1 Hora", "mikrotik_profile": "Perfil_1H", "prefix": "AP1H", "duration_minutes": 60, "data_limit_bytes": 1500 * 1024 * 1024, "price_bob": Decimal("3.00")},
        {"name": "3 Horas", "mikrotik_profile": "Perfil_3H", "prefix": "AP3H", "duration_minutes": 180, "data_limit_bytes": 4500 * 1024 * 1024, "price_bob": Decimal("7.00")},
        {"name": "6 Horas", "mikrotik_profile": "Perfil_6H", "prefix": "AP6H", "duration_minutes": 360, "data_limit_bytes": 15 * 1024 * 1024 * 1024, "price_bob": Decimal("12.00")},
        {"name": "1 Día", "mikrotik_profile": "Perfil_1D", "prefix": "AP1D", "duration_minutes": 1440, "data_limit_bytes": 30 * 1024 * 1024 * 1024, "price_bob": Decimal("25.00")},
        {"name": "7 Días", "mikrotik_profile": "Perfil_7D", "prefix": "AP7D", "duration_minutes": 10080, "data_limit_bytes": 80 * 1024 * 1024 * 1024, "price_bob": Decimal("80.00")},
        {"name": "15 Días", "mikrotik_profile": "Perfil_15D", "prefix": "AP15D", "duration_minutes": 21600, "data_limit_bytes": 150 * 1024 * 1024 * 1024, "price_bob": Decimal("140.00")},
        {"name": "30 Días", "mikrotik_profile": "Perfil_30D", "prefix": "AP30D", "duration_minutes": 43200, "data_limit_bytes": 250 * 1024 * 1024 * 1024, "price_bob": Decimal("220.00")},
    ]

    for prof in default_profiles:
        existing = (
            db.query(HotspotProfile)
            .filter(
                HotspotProfile.tenant_id == tenant.id,
                HotspotProfile.mikrotik_profile == prof["mikrotik_profile"],
            )
            .first()
        )
        if not existing:
            db.add(HotspotProfile(tenant_id=tenant.id, **prof))

    db.commit()
