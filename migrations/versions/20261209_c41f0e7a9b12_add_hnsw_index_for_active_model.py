"""Add the HNSW index of the active embedding model (#175, ADR 0010).

pgvector only indexes vectors of one dimension, and `chunk_embedding.embedding`
has none, so the index is an expression and partial index per model (pgvector
0.8.7 README, "Can I store vectors with different dimensions in the same
column?"). The model id is assigned by the database, so the migration looks up
the active model when it runs and does nothing if there is none (decision 1 of
#175). Activating another model needs this step again (docs/COMMANDS.md).

Revision ID: c41f0e7a9b12
Revises: a77fc8d4288c
Create Date: 2026-12-09 13:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c41f0e7a9b12"
down_revision: str | Sequence[str] | None = "a77fc8d4288c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Build parameters fixed in #175 (pgvector defaults, README "Index Options").
HNSW_M = 16
HNSW_EF_CONSTRUCTION = 64
INDEX_PREFIX = "ix_chunk_embedding_hnsw_model_"


def _positive_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return value


def upgrade() -> None:
    """Create the HNSW index of the active model, if one is active."""
    row = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT id, dimensions FROM embedding_model WHERE status = 'active'"
            )
        )
        .first()
    )
    if row is None:
        print("No active embedding model: HNSW index not created.")
        return
    # DDL cannot take bind parameters. Both values are integers read from
    # embedding_model and validated here (article IV, decision 2 of #175).
    model_id = _positive_int(row[0], "embedding_model.id")
    dimensions = _positive_int(row[1], "embedding_model.dimensions")
    op.execute(
        f"CREATE INDEX IF NOT EXISTS {INDEX_PREFIX}{model_id} ON chunk_embedding "
        f"USING hnsw ((embedding::vector({dimensions})) vector_cosine_ops) "
        f"WITH (m = {HNSW_M}, ef_construction = {HNSW_EF_CONSTRUCTION}) "
        f"WHERE embedding_model_id = {model_id}"
    )


def downgrade() -> None:
    """Drop every per-model HNSW index created by this migration."""
    names = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT indexname FROM pg_indexes "
                "WHERE tablename = 'chunk_embedding' AND indexname LIKE :prefix"
            ),
            {"prefix": f"{INDEX_PREFIX}%"},
        )
        .scalars()
        .all()
    )
    for name in names:
        suffix = name.removeprefix(INDEX_PREFIX)
        if not suffix.isdigit():
            continue
        op.execute(f"DROP INDEX IF EXISTS {INDEX_PREFIX}{int(suffix)}")
