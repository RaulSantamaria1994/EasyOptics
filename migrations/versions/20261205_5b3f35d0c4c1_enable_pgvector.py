"""Enable the pgvector extension (ADR 0001).

Revision ID: 5b3f35d0c4c1
Revises:
Create Date: 2026-12-05 18:35:28.681852
"""

from collections.abc import Sequence

from alembic import op

revision: str = "5b3f35d0c4c1"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Enable pgvector."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    """Disable pgvector."""
    op.execute("DROP EXTENSION IF EXISTS vector")
