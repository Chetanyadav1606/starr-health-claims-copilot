#!/bin/bash
# Put a branch or tag live, keeping the running version for an instant way back. Run on the server.
#   scripts/vm_release.sh main        build and start that version
#   scripts/vm_release.sh --back      return to the version that ran before (about half a minute, no build)
# Versions before commit "Public demo login" must not be started again: they would let the public demo account change claims.
# The database is not touched. A release with a database migration needs its backup restored as well.
set -euo pipefail
cd "$(dirname "$0")/.."
healthy() { for _ in $(seq 40); do [ "$(docker inspect -f '{{.State.Health.Status}}' starr-app-1)" = healthy ] && return 0; sleep 3; done; return 1; }
running=$(docker inspect -f '{{.Image}}' starr-app-1)
if [ "${1:?Give a branch, or --back}" = --back ]; then
  target=$(docker image inspect -f '{{.Id}}' starr-app:previous)
  docker tag "$running" starr-app:previous          # so --back twice returns to where you started
  docker tag "$target" starr-app:latest
  docker compose up -d --no-build app
  healthy && echo "Back on the previous version"
  exit
fi
scripts/vm_backup.sh
git fetch -q origin && git checkout -q "$1" && git pull -q --ff-only origin "$1"
docker tag "$running" starr-app:previous
docker compose build app
docker compose up -d app
healthy || { echo "The new version is not healthy: going back"; docker tag starr-app:previous starr-app:latest; docker compose up -d --no-build app; exit 1; }
echo "Live: $(git log -1 --format='%h %s')"
