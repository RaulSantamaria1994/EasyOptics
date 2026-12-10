"""Let one PDF have several versions when its extracted text changes (#206).

`uq_document_version_sha256` allowed one version per `(source_id, sha256)`, so
a PDF whose extracted text changed could not be loaded again for review. The
new column `content_sha256` fingerprints the text of each version
(`easyoptics.domain.chunking.content_sha256`), and the unique constraint now
covers it. Versions loaded before this migration get the same value computed
in SQL from their chunks.

The downgrade fails if a PDF already has more than one version.

Revision ID: d206a1c3e5f7
Revises: c41f0e7a9b12
Create Date: 2026-12-10 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d206a1c3e5f7"
down_revision: str | Sequence[str] | None = "c41f0e7a9b12"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BACKFILL_SQL = """
UPDATE document_version AS dv
SET content_sha256 = encode(
    sha256(convert_to(coalesce(agg.joined, ''), 'UTF8')), 'hex'
)
FROM (
    SELECT v.id,
           string_agg(c.content_hash, E'\\n' ORDER BY c.chunk_index) AS joined
    FROM document_version AS v
    LEFT JOIN chunk AS c ON c.document_version_id = v.id
    GROUP BY v.id
) AS agg
WHERE agg.id = dv.id
"""


def upgrade() -> None:
    """Add and fill `content_sha256`, then widen the unique constraint."""
    op.add_column(
        "document_version", sa.Column("content_sha256", sa.Text(), nullable=True)
    )
    op.execute(_BACKFILL_SQL)
    op.alter_column("document_version", "content_sha256", nullable=False)
    op.drop_constraint("uq_document_version_sha256", "document_version", type_="unique")
    op.create_unique_constraint(
        "uq_document_version_content",
        "document_version",
        ["source_id", "sha256", "content_sha256"],
    )


def downgrade() -> None:
    """Restore one version per PDF and drop `content_sha256`."""
    op.drop_constraint(
        "uq_document_version_content", "document_version", type_="unique"
    )
    op.create_unique_constraint(
        "uq_document_version_sha256", "document_version", ["source_id", "sha256"]
    )
    op.drop_column("document_version", "content_sha256")
