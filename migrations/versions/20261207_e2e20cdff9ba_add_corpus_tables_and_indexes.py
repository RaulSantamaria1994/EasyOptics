"""Add corpus tables (`source`, `document_version`, `chunk`) and indexes.

Revision ID: e2e20cdff9ba
Revises: 0d7d49dae8a6
Create Date: 2026-12-07 10:24:11.187081
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e2e20cdff9ba"
down_revision: str | Sequence[str] | None = "0d7d49dae8a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_REVIEW_STATUSES = "('staging', 'validated', 'reviewed', 'published', 'retired')"


def upgrade() -> None:
    """Create the corpus tables, constraints, and indexes."""
    op.create_table(
        "source",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("holder", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("doi", sa.Text(), nullable=True),
        sa.Column("license", sa.Text(), nullable=False),
        sa.Column("license_url", sa.Text(), nullable=False),
        sa.Column("license_checked_at", sa.Date(), nullable=False),
        sa.Column("tdm_reservation", sa.Text(), nullable=False),
        sa.Column("tdm_checked_at", sa.Date(), nullable=False),
        sa.Column("permission_ref", sa.Text(), nullable=True),
        sa.Column("non_commercial", sa.Boolean(), nullable=False),
        sa.Column("language", sa.Text(), nullable=False),
        sa.Column("market", sa.Text(), nullable=True),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("downloaded_at", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('guideline', 'datasheet', 'catalog')",
            name="ck_source_kind",
        ),
        sa.CheckConstraint(
            "tdm_reservation IN ('none', 'reserved', 'unknown')",
            name="ck_source_tdm_reservation",
        ),
        sa.CheckConstraint(
            "kind NOT IN ('datasheet', 'catalog') OR market IS NOT NULL",
            name="ck_source_market_required",
        ),
        sa.CheckConstraint(
            "kind <> 'catalog' OR valid_from IS NOT NULL",
            name="ck_source_valid_from_required",
        ),
    )

    op.create_table(
        "document_version",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column(
            "source_id",
            sa.Text(),
            sa.ForeignKey("source.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=False),
        sa.Column("market", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Text(),
            server_default=sa.text("'staging'"),
            nullable=False,
        ),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("source_id", "sha256", name="uq_document_version_sha256"),
        sa.CheckConstraint(
            f"status IN {_REVIEW_STATUSES}",
            name="ck_document_version_status",
        ),
    )
    op.create_index(
        "ix_document_version_source_id",
        "document_version",
        ["source_id"],
    )
    op.create_index(
        "ix_document_version_market",
        "document_version",
        ["market"],
    )
    op.create_index(
        "ix_document_version_status",
        "document_version",
        ["status"],
    )

    op.create_table(
        "chunk",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column(
            "document_version_id",
            sa.BigInteger(),
            sa.ForeignKey("document_version.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            sa.Text(),
            sa.ForeignKey("source.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("market", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Text(),
            server_default=sa.text("'staging'"),
            nullable=False,
        ),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("stable_id", sa.Text(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("section_path", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("page_start", sa.Integer(), nullable=False),
        sa.Column("page_end", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("search_vector", postgresql.TSVECTOR(), nullable=False),
        sa.UniqueConstraint(
            "document_version_id", "stable_id", name="uq_chunk_version_stable_id"
        ),
        sa.UniqueConstraint(
            "document_version_id", "chunk_index", name="uq_chunk_version_index"
        ),
        sa.CheckConstraint(
            f"status IN {_REVIEW_STATUSES}",
            name="ck_chunk_status",
        ),
        sa.CheckConstraint("chunk_index >= 0", name="ck_chunk_index_non_negative"),
        sa.CheckConstraint("page_start >= 1", name="ck_chunk_page_start_positive"),
        sa.CheckConstraint(
            "page_end >= page_start", name="ck_chunk_page_end_gte_start"
        ),
    )
    op.create_index("ix_chunk_source_id", "chunk", ["source_id"])
    op.create_index("ix_chunk_market", "chunk", ["market"])
    op.create_index("ix_chunk_status", "chunk", ["status"])
    op.create_index("ix_chunk_document_version_id", "chunk", ["document_version_id"])
    op.create_index(
        "ix_chunk_search_vector",
        "chunk",
        ["search_vector"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    """Drop the corpus indexes and tables in reverse dependency order."""
    op.drop_index("ix_chunk_search_vector", table_name="chunk")
    op.drop_index("ix_chunk_document_version_id", table_name="chunk")
    op.drop_index("ix_chunk_status", table_name="chunk")
    op.drop_index("ix_chunk_market", table_name="chunk")
    op.drop_index("ix_chunk_source_id", table_name="chunk")
    op.drop_table("chunk")

    op.drop_index("ix_document_version_status", table_name="document_version")
    op.drop_index("ix_document_version_market", table_name="document_version")
    op.drop_index("ix_document_version_source_id", table_name="document_version")
    op.drop_table("document_version")

    op.drop_table("source")
