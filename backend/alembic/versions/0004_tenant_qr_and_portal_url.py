"""tenant payment QR and hotspot login URL

Revision ID: 0004_tenant_qr_and_portal_url
Revises: 0003_mikrotik_multi_router
Create Date: 2026-12-12
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_tenant_qr_and_portal_url"
down_revision = "0003_mikrotik_multi_router"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenants", sa.Column("payment_qr_data", sa.Text(), nullable=True))
    op.add_column(
        "tenants",
        sa.Column(
            "hotspot_login_url",
            sa.String(length=255),
            nullable=False,
            server_default="http://wifi.apolodigital.lat",
        ),
    )


def downgrade() -> None:
    op.drop_column("tenants", "hotspot_login_url")
    op.drop_column("tenants", "payment_qr_data")
