#!/bin/bash
# Called by a root-owned systemd timer. No user identifiers, response bodies or tokens.
set -uo pipefail
cd /opt/planner || exit 1
failed=0
check() {
    local name=$1
    shift
    if ! "$@" >/dev/null 2>&1; then
        printf '{"service":"monitor","level":"ERROR","check":"%s"}\n' "$name"
        failed=1
    fi
}
check api curl --fail --max-time 5 http://127.0.0.1:8000/health
check proxy curl --fail --max-time 8 "https://${PLANNER_API_HOST:?}/health"
check postgres docker compose exec -T postgres psql -U planner -d planner -Atc "SELECT 1"
check redis docker compose exec -T redis sh -c 'test "$(redis-cli ping)" = PONG'
check bot_tick docker compose exec -T bot python -c 'import os,time; assert time.time()-os.stat("/tmp/planner-tick").st_mtime < 240'
check deadline_tick docker compose exec -T bot python -c 'import os,time; assert time.time()-os.stat("/tmp/planner-deadlines").st_mtime < 180'
check disk test "$(df --output=pcent /opt/planner | tail -1 | tr -dc 0-9)" -lt 90
check backup bash -c 'test -n "$(find /var/backups/planner -name "planner-*.dump" -size +0 -mmin -1560 -print -quit)"'
if (( failed == 0 )); then
    check heartbeat docker compose exec -T redis sh -c 'test "$(redis-cli SET planner:monitor:ready ok EX 210)" = OK'
else
    docker compose exec -T redis redis-cli DEL planner:monitor:ready >/dev/null 2>&1 || true
fi
if (( failed == 0 )); then
    echo '{"service":"monitor","level":"INFO","status":"ok"}'
fi
exit "$failed"
