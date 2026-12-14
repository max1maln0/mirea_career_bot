#!/bin/bash
# Invoked by the restricted production deployment account; SHA arrives on stdin.
set -euo pipefail
IFS= read -r sha
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || { echo 'Invalid commit SHA' >&2; exit 1; }
exec 9>/run/lock/mirea-career-deploy.lock
flock -x 9
cd /opt/mirea-career
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
current=$(git rev-parse refs/remotes/origin/main)
if [[ "$sha" != "$current" ]]; then
  echo 'Skipping stale deployment; main has moved on.'
  exit 0
fi
git checkout --detach "$sha"
export COMPOSE_PROJECT_NAME=mirea-career
docker compose build api web
docker compose up -d --wait --wait-timeout 180
curl --fail --silent --show-error --max-time 15 http://127.0.0.1:3210/ -o /dev/null
echo "Deployment complete: $sha"
