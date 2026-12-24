#!/bin/bash
# Nightly copy of the database, seven days kept, on the same disk. Runs from cron on the server; see docs/DEPLOYMENT.md.
# Protects against mistakes in the data, not against losing the server.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
mkdir -p backups
out="backups/starr-$(date +%a).sql.gz"
docker compose exec -T db pg_dump -U starr starr | gzip > "$out.new"
gzip -t "$out.new" && mv "$out.new" "$out"
