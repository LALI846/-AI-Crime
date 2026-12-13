#!/bin/bash
# Runs once, on first start of the Postgres container. Creates the least-privilege
# runtime role; table-level grants are applied by `python -m app.db_init`.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE ROLE ${DB_APP_ROLE} LOGIN PASSWORD '${DB_APP_PASSWORD}';
    GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO ${DB_APP_ROLE};
EOSQL
