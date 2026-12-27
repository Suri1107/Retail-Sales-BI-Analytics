#!/usr/bin/env bash
set -euo pipefail

MYSQL_HOST="${MYSQL_HOST:-localhost}"
MYSQL_PORT="${MYSQL_PORT:-3306}"
MYSQL_USER="${MYSQL_USER:-root}"

read -rsp "Enter MySQL password for ${MYSQL_USER}: " MYSQL_PASS
echo

FILES=(
  "sql/migrations/011_admin_user_360_telemetry.sql"
  "sql/provisioning/06_grant_admin_user_360_telemetry.sql"
  "sql/migrations/012_admin_access_grants.sql"
  "sql/provisioning/07_grant_admin_access_grants.sql"
  "sql/migrations/013_enterprise_admin_operations.sql"
  "sql/provisioning/08_grant_enterprise_admin_operations.sql"
  "sql/migrations/014_scheduled_digests.sql"
  "sql/provisioning/09_grant_scheduled_digests.sql"
  "scripts/activate_m12_ml_models.sql"
)

for f in "${FILES[@]}"; do
  echo "Applying ${f} ..."
  mysql -h "${MYSQL_HOST}" -P "${MYSQL_PORT}" -u "${MYSQL_USER}" -p"${MYSQL_PASS}" retail_sales_db < "${f}"
done

echo "All Milestone 20-22 SQL scripts applied successfully."
