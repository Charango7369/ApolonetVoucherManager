#!/usr/bin/env bash
set -euo pipefail

# Backup diario automático de PostgreSQL con retención de 14 días.
# Programar en crontab (root):
# 0 3 * * * /opt/apolonet/deploy/backup_postgres.sh >> /var/log/apolonet_backup.log 2>&1

BACKUP_DIR="/opt/apolonet/backups"
RETENTION_DAYS=14
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
OUT_FILE="${BACKUP_DIR}/apolonet_${TIMESTAMP}.sql.gz"

mkdir -p "${BACKUP_DIR}"
docker exec apolonet_db pg_dump -U "${DB_USER:-apolonet}" -d "${DB_NAME:-apolonet_vouchers}" | gzip > "${OUT_FILE}"

find "${BACKUP_DIR}" -name "apolonet_*.sql.gz" -type f -mtime +"${RETENTION_DAYS}" -delete
echo "[$(date -Iseconds)] Backup completado: ${OUT_FILE}"
