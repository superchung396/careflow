"""partial index supporting failed-login throttling queries

Revision ID: 0005
Revises: 0004
Create Date: 2020-07-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX ix_audit_failed_logins ON audit_log (ip_address, created_at) "
        "WHERE action = 'auth.login_failed'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_audit_failed_logins")
