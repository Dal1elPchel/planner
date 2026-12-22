#!/bin/bash
set -euo pipefail
name=planner-verify-$$
network=$name-net
docker network create --internal "$network" >/dev/null
cleanup() {
    docker rm -fv "$name" >/dev/null || true
    docker network rm "$network" >/dev/null || true
}
trap cleanup EXIT
docker run --rm -d --name "$name" --network "$network" --network-alias database \
    -e POSTGRES_USER=planner -e POSTGRES_PASSWORD=temporary postgres:16 >/dev/null
for i in {1..45}; do
    if docker exec "$name" pg_isready -h 127.0.0.1 -U planner >/dev/null; then break; fi
    sleep 1
done
docker exec -i "$name" pg_restore --exit-on-error --no-owner --no-acl -U planner -d planner < "$1"
fingerprint() {
    for table in users tasks habits habit_checks reflections; do
        docker exec "$name" psql -X -qAt -v ON_ERROR_STOP=1 -U planner \
            -c "SELECT to_jsonb(t) FROM $table t ORDER BY to_jsonb(t)::text" | sha256sum
    done
}
before=$(fingerprint)
for action in 'upgrade head' check; do
    docker run --rm --network "$network" --cap-drop=ALL --security-opt=no-new-privileges \
        -e PLANNER_INITIAL_OWNER -e BOT_TOKEN=offline -e JWT_SECRET=isolated-verification-no-production-access \
        -e REDIS_URL=redis://localhost -e DATABASE_URL=postgresql+asyncpg://planner:temporary@database/planner \
        planner-api:candidate python -m alembic -c backend/alembic.ini $action
done
after=$(fingerprint)
if [[ "$before" != "$after" ]]; then
    echo "User data changed during rehearsal. Review migration manually." >&2
    exit 1
fi
echo "Restore and migration verified, user data unchanged"
