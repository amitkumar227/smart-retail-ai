"""Initial schema with composite tenant foreign keys and PostgreSQL Row-Level Security.

Revision ID: 0001_initial_rls
Revises:
Create Date: 2026-12-01
"""
from typing import Sequence, Union

from alembic import op

from app.database.base import Base
import app.models  # noqa: F401

revision: str = "0001_initial_rls"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = [
    "stores",
    "categories",
    "suppliers",
    "products",
    "mapping_templates",
    "uploads",
    "sales",
    "sale_items",
    "inventory",
    "stock_movements",
    "purchase_orders",
    "forecasts",
    "alerts",
    "reports",
    "audit_logs",
]


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    if bind.dialect.name == "postgresql":
        for table in TENANT_TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
            op.execute(
                f"""
                CREATE POLICY tenant_isolation_{table} ON {table}
                    USING (business_id = NULLIF(current_setting('app.current_business_id', true), '')::uuid)
                    WITH CHECK (business_id = NULLIF(current_setting('app.current_business_id', true), '')::uuid);
                """
            )
        op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO smartretail_app;")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in TENANT_TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table};")
    Base.metadata.drop_all(bind=bind)
