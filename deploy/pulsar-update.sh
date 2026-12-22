#!/bin/bash
set -euo pipefail
umask 077
cd /opt/planner
exec 9>/run/planner-update.lock
flock -n 9 || exit 0
repo=/var/lib/planner-fetch/source.git
source_git() { runuser -u planner-fetch -- git --git-dir="$repo" "$@"; }
source_git fetch --quiet --depth=1 https://github.com/Dal1elPchel/planner.git refs/heads/main
rev=$(source_git rev-parse FETCH_HEAD)
if [[ -f .deployed && $(cat .deployed) == "$rev" ]]; then
    exit 0
fi
# Only a successful main push run for this exact commit permits promotion.
curl --fail --silent --show-error --max-time 15 \
  "https://api.github.com/repos/Dal1elPchel/planner/actions/workflows/backend.yml/runs?event=push&branch=main&head_sha=$rev&per_page=1" |
  python3 -c 'import json,sys
runs=json.load(sys.stdin)["workflow_runs"]
if not runs or runs[0]["head_sha"]!=sys.argv[1] or runs[0]["conclusion"]!="success":
    sys.exit("Waiting for successful backend CI")' "$rev"

stage=$(mktemp -d /opt/planner-release.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
source_git archive "$rev" backend docs deploy Dockerfile.backend .dockerignore docker-compose.yml | tar -x -C "$stage" --no-same-owner
cd "$stage"
chmod -R a+rX backend docs deploy
# Compose, builds and migrations require explicit operator review.
digest=$(/usr/local/sbin/planner-policy)
if [[ "$digest" != "$(cat /etc/planner/release-policy)" ]]; then
    echo "Release policy review required: $digest" >&2
    exit 1
fi
docker build -q -f Dockerfile.backend -t planner-api:candidate .
cd /opt/planner
cp "$stage/docker-compose.yml" docker-compose.next.yml
docker compose -f docker-compose.next.yml -f docker-compose.override.yml config --quiet
/usr/local/sbin/planner-backup </dev/null
dump=$(ls -t /var/backups/planner/planner-*.dump | head -1)
if [[ -f /etc/planner/initial-owner ]]; then
    export PLANNER_INITIAL_OWNER
    PLANNER_INITIAL_OWNER=$(cat /etc/planner/initial-owner)
fi
/usr/local/sbin/planner-rehearse "$dump"
docker tag planner-api:latest planner-api:previous
cp docker-compose.yml docker-compose.previous.yml
mv docker-compose.next.yml docker-compose.yml
docker tag planner-api:candidate planner-api:latest
rollback() {
    cp docker-compose.previous.yml docker-compose.yml
    docker tag planner-api:previous planner-api:latest
}
if ! docker compose run --rm --no-deps -T -e PLANNER_INITIAL_OWNER api \
    python -m alembic -c backend/alembic.ini upgrade head </dev/null; then
    rollback
    exit 1
fi
if ! docker compose up --wait --wait-timeout 90 --no-deps --no-build api ||
   ! docker compose up --wait --wait-timeout 45 --no-deps --no-build bot; then
    rollback
    docker compose up -d --no-deps --no-build api bot
    exit 1
fi
echo "$rev" > .deployed
echo "Deployed $rev"
