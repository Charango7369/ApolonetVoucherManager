"""multi-tenant schema, refresh tokens, roles and RLS

Revision ID: 0002_multi_tenant
Revises: 0001_initial
Create Date: 2026-12-12
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_multi_tenant"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

RLS_TABLES = ["mikrotik_configs", "hotspot_profiles", "vouchers", "sales", "audit_logs"]


def upgrade() -> None:
    # 1. Crear tabla tenants y refresh_tokens
    op.create_table(
        "tenants",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("business_name", sa.String(120), nullable=False),
        sa.Column("logo_data", sa.Text(), nullable=True),
        sa.Column("currency_symbol", sa.String(10), nullable=False, server_default="Bs"),
        sa.Column("currency_decimals", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="America/La_Paz"),
        sa.Column("ticket_width_mm", sa.Integer(), nullable=False, server_default="58"),
        sa.Column("plan", sa.String(50), nullable=False, server_default="Pro"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_tenants_slug", "tenants", ["slug"])

    op.create_table(
        "refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"])
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])

    # 2. Agregar tenant_id (nullable primero) y columnas nuevas
    op.add_column("users", sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id"), nullable=True))
    op.add_column("mikrotik_configs", sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id"), nullable=True))
    op.add_column("mikrotik_configs", sa.Column("ssid", sa.String(64), nullable=False, server_default="APOLONET_WIFI"))
    op.add_column("mikrotik_configs", sa.Column("wifi_password_enc", sa.String(512), nullable=True))
    op.add_column("hotspot_profiles", sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id"), nullable=True))
    op.add_column("vouchers", sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id"), nullable=True))
    op.add_column("sales", sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id"), nullable=True))
    op.add_column("sales", sa.Column("mikrotik_id", sa.Integer(), sa.ForeignKey("mikrotik_configs.id"), nullable=True))
    op.add_column("sales", sa.Column("currency_symbol", sa.String(10), nullable=False, server_default="Bs"))
    op.add_column("audit_logs", sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id"), nullable=True))

    # 3. Insertar Tenant A (APOLONET) y asignar todo lo existente
    op.execute(
        """
        INSERT INTO tenants (id, name, slug, business_name, currency_symbol, currency_decimals, timezone, ticket_width_mm, plan, is_active)
        VALUES (1, 'APOLONET', 'apolonet', 'INTERNET APOLONET', 'Bs', 2, 'America/La_Paz', 58, 'Pro', true)
        ON CONFLICT (slug) DO NOTHING;
        SELECT setval(pg_get_serial_sequence('tenants', 'id'), COALESCE((SELECT MAX(id) FROM tenants), 1), true);
        """
    )

    op.execute("UPDATE users SET tenant_id = 1 WHERE tenant_id IS NULL;")
    op.execute("UPDATE mikrotik_configs SET tenant_id = 1 WHERE tenant_id IS NULL;")
    op.execute("UPDATE hotspot_profiles SET tenant_id = 1 WHERE tenant_id IS NULL;")
    op.execute("UPDATE vouchers SET tenant_id = 1 WHERE tenant_id IS NULL;")
    op.execute(
        """
        UPDATE sales s
        SET tenant_id = 1,
            mikrotik_id = v.mikrotik_id
        FROM vouchers v
        WHERE s.voucher_id = v.id;
        """
    )
    op.execute("UPDATE audit_logs SET tenant_id = 1 WHERE tenant_id IS NULL;")

    # 4. Migrar roles al enum SaaS (super_admin, tenant_admin, operador, solo_lectura)
    op.execute(
        """
        CREATE TYPE user_role_v2_enum AS ENUM ('super_admin', 'tenant_admin', 'operador', 'solo_lectura');
        ALTER TABLE users
            ALTER COLUMN role TYPE user_role_v2_enum
            USING (
                CASE role::text
                    WHEN 'Administrador' THEN 'tenant_admin'
                    WHEN 'Operador' THEN 'operador'
                    WHEN 'Solo lectura' THEN 'solo_lectura'
                    ELSE 'operador'
                END
            )::user_role_v2_enum;
        DROP TYPE user_role_enum;
        ALTER TYPE user_role_v2_enum RENAME TO user_role_enum;
        """
    )
    op.create_check_constraint(
        "ck_users_tenant_role",
        "users",
        "(role = 'super_admin' AND tenant_id IS NULL) OR (role != 'super_admin' AND tenant_id IS NOT NULL)",
    )

    # 5. Hacer tenant_id NOT NULL y actualizar restricciones únicas e índices
    op.alter_column("mikrotik_configs", "tenant_id", nullable=False)
    op.alter_column("hotspot_profiles", "tenant_id", nullable=False)
    op.alter_column("vouchers", "tenant_id", nullable=False)
    op.alter_column("sales", "tenant_id", nullable=False)
    op.alter_column("sales", "mikrotik_id", nullable=False)

    op.execute("ALTER TABLE hotspot_profiles DROP CONSTRAINT IF EXISTS hotspot_profiles_name_key;")
    op.execute("ALTER TABLE hotspot_profiles DROP CONSTRAINT IF EXISTS hotspot_profiles_mikrotik_profile_key;")
    op.create_unique_constraint("uq_profiles_tenant_name", "hotspot_profiles", ["tenant_id", "name"])
    op.create_unique_constraint("uq_profiles_tenant_mk_profile", "hotspot_profiles", ["tenant_id", "mikrotik_profile"])

    op.execute("ALTER TABLE vouchers DROP CONSTRAINT IF EXISTS vouchers_username_key;")
    op.create_unique_constraint("uq_vouchers_mk_username", "vouchers", ["mikrotik_id", "username"])

    op.create_index("ix_users_tenant_id", "users", ["tenant_id"])
    op.create_index("ix_mikrotik_configs_tenant_id", "mikrotik_configs", ["tenant_id"])
    op.create_index("ix_hotspot_profiles_tenant_id", "hotspot_profiles", ["tenant_id"])
    op.create_index("ix_vouchers_tenant_status_created", "vouchers", ["tenant_id", "status", "created_at"])
    op.create_index("ix_sales_tenant_sold_at", "sales", ["tenant_id", "sold_at"])
    op.create_index("ix_audit_tenant_created", "audit_logs", ["tenant_id", "created_at"])

    # 6. Activar PostgreSQL Row-Level Security (red de seguridad adicional)
    for tbl in RLS_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_{tbl} ON {tbl}
            USING (
                current_setting('app.is_super_admin', true) = 'true'
                OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::int
            )
            WITH CHECK (
                current_setting('app.is_super_admin', true) = 'true'
                OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::int
            );
            """
        )


def downgrade() -> None:
    for tbl in RLS_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{tbl} ON {tbl};")
        op.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;")

    op.drop_index("ix_audit_tenant_created", "audit_logs")
    op.drop_index("ix_sales_tenant_sold_at", "sales")
    op.drop_index("ix_vouchers_tenant_status_created", "vouchers")
    op.drop_index("ix_hotspot_profiles_tenant_id", "hotspot_profiles")
    op.drop_index("ix_mikrotik_configs_tenant_id", "mikrotik_configs")
    op.drop_index("ix_users_tenant_id", "users")

    op.drop_constraint("uq_vouchers_mk_username", "vouchers", type_="unique")
    op.create_unique_constraint("vouchers_username_key", "vouchers", ["username"])

    op.drop_constraint("uq_profiles_tenant_mk_profile", "hotspot_profiles", type_="unique")
    op.drop_constraint("uq_profiles_tenant_name", "hotspot_profiles", type_="unique")
    op.create_unique_constraint("hotspot_profiles_name_key", "hotspot_profiles", ["name"])
    op.create_unique_constraint("hotspot_profiles_mikrotik_profile_key", "hotspot_profiles", ["mikrotik_profile"])

    op.drop_constraint("ck_users_tenant_role", "users", type_="check")
    op.execute(
        """
        DELETE FROM users WHERE role = 'super_admin';
        CREATE TYPE user_role_old_enum AS ENUM ('Administrador', 'Operador', 'Solo lectura');
        ALTER TABLE users
            ALTER COLUMN role TYPE user_role_old_enum
            USING (
                CASE role::text
                    WHEN 'tenant_admin' THEN 'Administrador'
                    WHEN 'operador' THEN 'Operador'
                    WHEN 'solo_lectura' THEN 'Solo lectura'
                    ELSE 'Operador'
                END
            )::user_role_old_enum;
        DROP TYPE user_role_enum;
        ALTER TYPE user_role_old_enum RENAME TO user_role_enum;
        """
    )

    op.drop_column("audit_logs", "tenant_id")
    op.drop_column("sales", "currency_symbol")
    op.drop_column("sales", "mikrotik_id")
    op.drop_column("sales", "tenant_id")
    op.drop_column("vouchers", "tenant_id")
    op.drop_column("hotspot_profiles", "tenant_id")
    op.drop_column("mikrotik_configs", "wifi_password_enc")
    op.drop_column("mikrotik_configs", "ssid")
    op.drop_column("mikrotik_configs", "tenant_id")
    op.drop_column("users", "tenant_id")

    op.drop_table("refresh_tokens")
    op.drop_table("tenants")
