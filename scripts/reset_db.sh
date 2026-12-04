#!/usr/bin/env bash
# Reset the warehouse to the clean sample data: re-runs schema.sql then seed.sql
# inside the postgres container, all in one transaction (if anything fails,
# nothing changes). Uses the container's own POSTGRES_USER / POSTGRES_DB.
set -euo pipefail
cd "$(dirname "$0")/.."

docker compose exec -T postgres sh -c \
  'psql -q -v ON_ERROR_STOP=1 --single-transaction -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /db/schema.sql -f /db/seed.sql'

echo "Warehouse reset."
