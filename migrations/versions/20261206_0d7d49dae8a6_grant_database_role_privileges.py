"""Grant the query and ingestion roles their privileges (SEC-004, T-05).

The roles are created, with their passwords, by docker/initdb/10-create-roles.sh:
roles belong to the whole cluster, privileges to each database. The query role
only reads; the ingestion role reads and writes rows. Neither can change the
schema: migrations keep running as the database owner.

The default privileges apply to tables and sequences that the role running the
migrations creates later, so future migrations need no grants of their own.

Revision ID: 0d7d49dae8a6
Revises: 5b3f35d0c4c1
Create Date: 2026-12-06 11:47:31.204907
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0d7d49dae8a6"
down_revision: str | Sequence[str] | None = "5b3f35d0c4c1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REQUIRE_ROLES = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'easyoptics_query')
       OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'easyoptics_ingest')
    THEN
        RAISE EXCEPTION 'Roles easyoptics_query and easyoptics_ingest are missing.'
            USING HINT = 'docker/initdb/10-create-roles.sh creates them on the '
                         'first start of the container, with an empty volume.';
    END IF;
END
$$
"""

# Only the two roles may connect, and nobody but the owner gets temporary
# tables. PUBLIC has CONNECT and TEMPORARY on every database by default.
RESTRICT_DATABASE = """
DO $$
BEGIN
    EXECUTE format(
        'REVOKE CONNECT, TEMPORARY ON DATABASE %I FROM PUBLIC', current_database()
    );
    EXECUTE format(
        'GRANT CONNECT ON DATABASE %I TO easyoptics_query, easyoptics_ingest',
        current_database()
    );
END
$$
"""

RESTORE_DATABASE = """
DO $$
BEGIN
    EXECUTE format(
        'REVOKE CONNECT ON DATABASE %I FROM easyoptics_query, easyoptics_ingest',
        current_database()
    );
    EXECUTE format(
        'GRANT CONNECT, TEMPORARY ON DATABASE %I TO PUBLIC', current_database()
    );
END
$$
"""

GRANTS = [
    "GRANT USAGE ON SCHEMA public TO easyoptics_query, easyoptics_ingest",
    "GRANT SELECT ON ALL TABLES IN SCHEMA public TO easyoptics_query",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public"
    " TO easyoptics_ingest",
    "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO easyoptics_ingest",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA public"
    " GRANT SELECT ON TABLES TO easyoptics_query",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA public"
    " GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO easyoptics_ingest",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA public"
    " GRANT USAGE, SELECT ON SEQUENCES TO easyoptics_ingest",
]

REVOKES = [
    "ALTER DEFAULT PRIVILEGES IN SCHEMA public"
    " REVOKE ALL ON SEQUENCES FROM easyoptics_ingest",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA public"
    " REVOKE ALL ON TABLES FROM easyoptics_query, easyoptics_ingest",
    "REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM easyoptics_ingest",
    "REVOKE ALL ON ALL TABLES IN SCHEMA public"
    " FROM easyoptics_query, easyoptics_ingest",
    "REVOKE USAGE ON SCHEMA public FROM easyoptics_query, easyoptics_ingest",
]


def upgrade() -> None:
    """Grant the privileges; fail if the roles do not exist."""
    op.execute(REQUIRE_ROLES)
    op.execute(RESTRICT_DATABASE)
    for statement in GRANTS:
        op.execute(statement)


def downgrade() -> None:
    """Revoke the privileges; the roles stay, other databases may use them."""
    for statement in REVOKES:
        op.execute(statement)
    op.execute(RESTORE_DATABASE)
