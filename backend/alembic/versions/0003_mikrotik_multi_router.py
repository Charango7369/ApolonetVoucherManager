"""multi-router fields, tunnel metadata, speed limits and Pendiente voucher status

Revision ID: 0003_mikrotik_multi_router
Revises: 0002_multi_tenant
Create Date: 2026-12-12
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_mikrotik_multi_router"
down_revision = "0002_multi_tenant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE voucher_status_enum ADD VALUE IF NOT EXISTS 'Pendiente';")

    op.add_column("mikrotik_configs", sa.Column("mode", sa.String(16), nullable=False, server_default="real"))
    op.add_column("mikrotik_configs", sa.Column("routeros_version", sa.String(16), nullable=False, server_default="v7"))
    op.add_column("mikrotik_configs", sa.Column("tunnel_type", sa.String(20), nullable=False, server_default="direct"))
    op.add_column("mikrotik_configs", sa.Column("tunnel_ip", sa.String(64), nullable=True))
    op.add_column("mikrotik_configs", sa.Column("hotspot_cidr", sa.String(32), nullable=False, server_default="10.50.0.0/24"))
    op.add_column("mikrotik_configs", sa.Column("limite_subida_mbps", sa.Integer(), nullable=True))
    op.add_column("mikrotik_configs", sa.Column("limite_bajada_mbps", sa.Integer(), nullable=True))
    op.add_column("mikrotik_configs", sa.Column("stock_max", sa.Integer(), nullable=False, server_default="150"))
    op.add_column("mikrotik_configs", sa.Column("stock_low_threshold", sa.Integer(), nullable=False, server_default="10"))

    op.add_column("hotspot_profiles", sa.Column("rate_limit", sa.String(32), nullable=False, server_default="1M/5M"))
    op.execute("UPDATE hotspot_profiles SET rate_limit = '2M/8M' WHERE mikrotik_profile IN ('Perfil_6H', 'Perfil_1D', 'Perfil_7D');")
    op.execute("UPDATE hotspot_profiles SET rate_limit = '2M/10M' WHERE mikrotik_profile IN ('Perfil_15D', 'Perfil_30D');")


def downgrade() -> None:
    op.drop_column("hotspot_profiles", "rate_limit")
    op.drop_column("mikrotik_configs", "stock_low_threshold")
    op.drop_column("mikrotik_configs", "stock_max")
    op.drop_column("mikrotik_configs", "limite_bajada_mbps")
    op.drop_column("mikrotik_configs", "limite_subida_mbps")
    op.drop_column("mikrotik_configs", "hotspot_cidr")
    op.drop_column("mikrotik_configs", "tunnel_ip")
    op.drop_column("mikrotik_configs", "tunnel_type")
    op.drop_column("mikrotik_configs", "routeros_version")
    op.drop_column("mikrotik_configs", "mode")
