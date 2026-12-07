"""Add embedding_model and chunk_embedding tables (ADR 0010, SEC-009).

Revision ID: a77fc8d4288c
Revises: e2e20cdff9ba
Create Date: 2026-12-07 10:33:10.461395
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.types import UserDefinedType

revision: str = "a77fc8d4288c"
down_revision: str | Sequence[str] | None = "e2e20cdff9ba"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


class _VectorType(UserDefinedType[Any]):
    """Unconstrained pgvector column type so models with varying sizes coexist."""

    cache_ok = True

    def get_col_spec(self, **kw: Any) -> str:
        """Return the PostgreSQL `vector` type without fixed dimensions."""
        return "vector"


def upgrade() -> None:
    """Create `embedding_model` and `chunk_embedding` tables and indexes."""
    op.create_table(
        "embedding_model",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Text(),
            server_default=sa.text("'building'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "provider",
            "name",
            "version",
            name="uq_embedding_model_provider_name_version",
        ),
        sa.CheckConstraint("dimensions > 0", name="ck_embedding_model_dimensions"),
        sa.CheckConstraint(
            "status IN ('active', 'building', 'retired')",
            name="ck_embedding_model_status",
        ),
    )
    op.create_index(
        "ux_embedding_model_single_active",
        "embedding_model",
        ["status"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )

    op.create_table(
        "chunk_embedding",
        sa.Column(
            "chunk_id",
            sa.BigInteger(),
            sa.ForeignKey("chunk.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "embedding_model_id",
            sa.BigInteger(),
            sa.ForeignKey("embedding_model.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("embedding", _VectorType(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "chunk_id", "embedding_model_id", name="pk_chunk_embedding"
        ),
    )
    op.create_index(
        "ix_chunk_embedding_model_id",
        "chunk_embedding",
        ["embedding_model_id"],
    )


def downgrade() -> None:
    """Drop `chunk_embedding` and `embedding_model` tables and indexes."""
    op.drop_index("ix_chunk_embedding_model_id", table_name="chunk_embedding")
    op.drop_table("chunk_embedding")

    op.drop_index("ux_embedding_model_single_active", table_name="embedding_model")
    op.drop_table("embedding_model")
