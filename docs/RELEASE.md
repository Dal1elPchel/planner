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
