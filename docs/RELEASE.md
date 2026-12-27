# Planner release procedure

The VPS fetches public main as planner-fetch without repository credentials. The root-owned updater requires a successful GitHub Actions backend run on the exact commit. API and bot run as UID 10001. Install reviewed scripts from deploy/pulsar-{update,policy,rehearse}.sh as root-owned /usr/local/sbin/planner-{update,policy,rehearse}. Never automatically install these scripts from a push.

For a new host create planner-fetch with a bare repository in /var/lib/planner-fetch/source.git, root-only /etc/planner and the planner-backup command. Set FORWARDED_ALLOW_IPS in the VPS .env to the actual Docker bridge gateway used by local Caddy. Keep the API bound to loopback. Never trust all addresses. Confirm Redis and PostgreSQL are healthy.

Review Dockerfile.backend, .dockerignore, docker-compose.yml, backend/alembic.ini and backend/migrations before approving a new policy. Run planner-policy in a clean LF git archive of the reviewed commit and store its single digest in /etc/planner/release-policy. An unexpected digest stops deployment. Existing installations with admins need the intended administrator Telegram ID in root-only /etc/planner/initial-owner for the first owner migration. Remove the file after verification. Clean installations use python -m backend.bot.bootstrap_admin.

For local startup start PostgreSQL and Redis first, run alembic -c backend/alembic.ini upgrade head from the repository root, then start the app. In Compose run docker compose --profile app run --rm --no-deps api python -m alembic -c backend/alembic.ini upgrade head before starting the API and bot. Startup never migrates.

## Failure recovery

1. Stop planner-update.timer. Inspect journalctl -u planner-update and verify the current image, .deployed and alembic_version separately. Preserve the latest dump outside the VPS.
2. On build, restore or rehearsal failure leave production untouched. The rehearsal compares full rows for users, tasks, habits, habit_checks and reflections. A planned transformation requires a separately reviewed validation plan.
3. Only approve backward-compatible expansions. Keep old columns until old containers are retired. A migration failure leaves the old containers running. Inspect the actual revision before retrying. Failed service activation restores the prior image and Compose configuration only. No automatic downgrade or database overwrite.
4. For an incompatible schema, stop writers, back up current state, restore into an isolated database, reconcile post-backup writes and verify before any switchover. Prefer a forward fix. Never restore over production. Verify API health, bot polling, owner and data before restarting the timer.

## Runtime monitoring

Install the reviewed deploy/planner-monitor.sh as /usr/local/sbin/planner-monitor and the matching
.service and .timer files under /etc/systemd/system. Set PLANNER_API_HOST in /etc/planner/monitor.env
to the public API hostname. Enable planner-monitor.timer. Inspect journalctl -u planner-monitor.service
for per-minute checks and docker compose logs api bot for JSON events. The watchdog checks local and
public health, PostgreSQL, Redis, a successful scheduler tick in the last four minutes, disk below
90 percent and a nonempty backup within 26 hours. It records failures locally and never resets data.

Broadcast progress commits together with the delivery result. A cancelled transaction keeps the
recipient eligible. A crash after Telegram accepts a message but before commit can cause a repeat.
A timeout with an ambiguous outcome is counted as a failure, without an automatic resend. Explicit
Telegram flood limits pause both jobs. Scheduled reminders have a ten-minute catch-up window.

## Task deadlines and external checks

Revision 6aec0dd51022 adds task_reminders only. A task is selected when active, due within
the last ten minutes and enabled by the recipient. The five-second worker uses deadline_at
for both single deadlines and interval starts. It rechecks eligibility and commits a unique
reservation before Telegram delivery. Explicit Telegram throttling releases the reservation.
An uncertain timeout or a crash after reservation can leave a failed or pending entry without a
resend. This favors avoiding duplicates. Delivery is best effort. Moving the deadline changes
the key. Deleting the task cascades to its own reminder history.

For an isolated load check set PLANNER_LOAD_TEST=1 and run pytest on
backend/tests/facades/test_deadline_load.py. Delivery latency is measured from dispatch start
with a simulated 50 ms Telegram response, excluding scheduler wait and actual network time.

Install the updated planner-monitor.sh after the bot upgrade. The host writes a 210-second
Redis heartbeat only after successful checks including both scheduler timestamps. The public
/health/ready returns 503 for stale or missing checks. The independent GitHub workflow probes
every ten minutes with retries and can be dispatched manually. GitHub scheduling can be delayed.
Check the account's Actions notification preferences and scheduled workflow status periodically.

The Windows task Planner-Owner-Watch runs an isolated local copy of backend/owner_watch.py
every two minutes under the logged-in operator. Arguments are the existing local dotenv path
and the infrastructure operator Telegram ID. No bot token goes to hosted CI. Three consecutive
failed probes trigger a single Telegram alert and recovery triggers a second message. The PC must
be online with a valid local bot token. Update the local operator destination separately on handoff.

## API diagnostics

For a failed request collect the X-Request-ID response header and approximate time. The server
generates this value. Look it up in docker compose logs api. The http_request event contains
the route template, response status and elapsed_ms for failures and responses taking at least
one second. Unexpected errors include a class name only. Never collect bearer tokens, raw
URLs, initData or user content. Check /health/ready and planner-monitor.service alongside 503s.

For the full local integration suite use PLANNER_LOAD_TEST=1 with pytest. Parallel quota tests
use separate connections to the isolated test database. Regenerate docs/openapi.json from
backend.api.export_openapi and run npm run api:types in the web repository after copying it
to src/shared/api/openapi.json.
