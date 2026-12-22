#!/bin/bash
set -euo pipefail
umask 077
cd /opt/planner
repo=/opt/planner-source.git
if [[ ! -d "$repo" ]]; then
    git init --bare "$repo"
fi
git --git-dir="$repo" fetch --quiet --depth=1 https://github.com/Dal1elPchel/planner.git refs/heads/main
rev=$(git --git-dir="$repo" rev-parse FETCH_HEAD)
if [[ -f .deployed && $(cat .deployed) == "$rev" ]]; then
    exit 0
fi
stage=$(mktemp -d /opt/planner-release.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
git --git-dir="$repo" archive "$rev" backend docs deploy Dockerfile.backend .dockerignore docker-compose.yml | tar -x -C "$stage"
docker build -q -f "$stage/Dockerfile.backend" -t planner-api:candidate "$stage"
cp "$stage/docker-compose.yml" docker-compose.next.yml
docker compose -f docker-compose.next.yml -f docker-compose.override.yml config --quiet
/usr/local/sbin/planner-backup </dev/null
docker tag planner-api:latest planner-api:previous
cp docker-compose.yml docker-compose.previous.yml
mv docker-compose.next.yml docker-compose.yml
docker tag planner-api:candidate planner-api:latest
if ! docker compose up --wait --wait-timeout 90 --no-deps --no-build api ||
   ! docker compose up --wait --wait-timeout 45 --no-deps --no-build bot; then
    cp docker-compose.previous.yml docker-compose.yml
    docker tag planner-api:previous planner-api:latest
    docker compose up -d --no-deps --no-build api bot
    exit 1
fi
echo "$rev" > .deployed
echo "Deployed $rev"
