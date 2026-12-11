#!/usr/bin/env bash
# Creates the two application database roles (SEC-004, T-05) on the first start
# of the container, when the data directory is empty. Roles belong to the whole
# cluster; their privileges in each database are granted by the migration
# "grant database role privileges".
#
# The entrypoint of the postgres image runs this file from
# /docker-entrypoint-initdb.d/. It may source it instead of executing it, so the
# script does not change shell options.

: "${EASYOPTICS_QUERY_DB_PASSWORD:?set EASYOPTICS_QUERY_DB_PASSWORD in .env}"
: "${EASYOPTICS_INGEST_DB_PASSWORD:?set EASYOPTICS_INGEST_DB_PASSWORD in .env}"

# Passwords go in as psql variables (:'name' quotes them as literals), never
# pasted into the SQL text.
psql --no-psqlrc -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v query_password="$EASYOPTICS_QUERY_DB_PASSWORD" \
  -v ingest_password="$EASYOPTICS_INGEST_DB_PASSWORD" <<'EOSQL'
-- Query role: read-only, used by the assistant (features 004 and 005).
CREATE ROLE easyoptics_query
  LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
  PASSWORD :'query_password';

-- Ingestion role: writes rows, never the schema (features 002 and 005).
CREATE ROLE easyoptics_ingest
  LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
  PASSWORD :'ingest_password';
EOSQL
