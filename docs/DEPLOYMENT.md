# Deployment layout

## Current production deployment

Cloudflare builds the Mini App from Dal1elPchel/planner-web main. Update its
`.env.production` if the VPS address changes. The bot uses the Cloudflare URL.

On Pulsar, `planner-update.timer` polls Dal1elPchel/planner main every minute.
The installed copy of `deploy/pulsar-update.sh` lives at `/usr/local/sbin/planner-update`.
It builds from the latest Git archive, backs up Postgres, then updates API and bot.
The server keeps its own `/opt/planner/.env`, Compose override and Caddyfile.
Review changes to the updater itself and install them over SSH separately.
Inspect `journalctl -u planner-update` and `/opt/planner/.deployed` for rollout status.
Image rollback does not revert database migrations.

`planner-backup.timer` runs daily at 03:15 UTC. Dumps in `/var/backups/planner`
are copied to the owner's Windows profile by the Planner-Pulsar-Backup task.

## Alternative single-origin setup

The web app, API, and bot can be deployed independently while staying in this repository. The web image
uses `web/` as its build input; the backend image uses `backend/`. Caddy serves the compiled Mini App
and forwards `/api/*` to FastAPI on the same HTTPS origin. This keeps the Mini App URL stable and avoids
browser CORS requests in production.

## Required settings

Set these in the server's ignored `.env` file:

- `APP_DOMAIN`: a domain whose DNS A/AAAA record points to the VPS.
- `WEBAPP_URL=https://<APP_DOMAIN>`: the public Mini App URL used by the bot's `/start` button.
- `DATABASE_URL_DOCKER`: PostgreSQL async URL using host `postgres` and port `5432`.
- `REDIS_URL_DOCKER=redis://redis:6379/0`.
- `CORS_ORIGINS=["https://<APP_DOMAIN>"]`.
- Existing `BOT_TOKEN`, `JWT_SECRET`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB` values.

Open inbound TCP ports 80 and 443 on the VPS, then run from the repository root:

```sh
docker compose --profile app up -d --build
```

The API container applies Alembic migrations before starting FastAPI. Caddy obtains and renews TLS
certificates after the domain resolves to the VPS. The bot starts after the API health check succeeds.

## Railway

The backend can run on Railway while the Mini App stays on Cloudflare. Use four Railway services in
one project: PostgreSQL, Redis, `planner-api`, and `planner-bot`. Keep PostgreSQL and Redis private.

For both application services, use the Dockerfile path `Dockerfile.backend` and set `SERVICE_ROLE` to
`api` or `bot`. The API role applies Alembic migrations and starts Uvicorn on Railway's injected `PORT`;
set its healthcheck path to `/health` and generate a public domain. The bot role starts long polling and
does not need a public domain. Deploy PostgreSQL and Redis first, deploy the API and wait for `/health`,
then deploy the bot.

The working tree can also be deployed without pushing it to GitHub using the Railway CLI. Install it
with `npm i -g @railway/cli`, then run `railway login` and `railway link` from the repository root.
After creating/configuring the Railway services, deploy the API and bot separately with
`railway up --service planner-api` and `railway up --service planner-bot`. The ignored `.env` file is
excluded from the source upload; enter production secrets only in Railway's service variables.

Set these variables on both API and bot services:

- `BOT_TOKEN`: Telegram bot token.
- `JWT_SECRET`: random secret of at least 32 characters.
- `DATABASE_URL`: `${{Postgres.DATABASE_URL}}`.
- `REDIS_URL`: `${{Redis.REDIS_URL}}`.
- `WEBAPP_URL`: current Cloudflare Worker URL, including `https://`.

Set `CORS_ORIGINS` on the API service to a JSON list containing the exact Worker origin, for example
`["https://planner-web.example.workers.dev"]`.

After Railway generates the API domain, update `VITE_API_BASE_URL` in the separate `planner-web`
repository to that HTTPS domain, rebuild the Worker, and reopen the Mini App. Do not put Railway
database URLs or credentials in the frontend repository.

Railway's free plan has a small monthly usage allowance and sleeps idle services. The trial credits are
temporary. For an always-on API, bot, and databases, Railway Hobby currently starts at $5/month and
includes $5 of resource usage; usage above that can cost extra. Configure a hard usage limit in Railway
Billing if you prefer the services to stop instead of exceeding your chosen cap. Review Railway's
[current plan limits](https://docs.railway.com/pricing/free-plan) and [cost controls](https://docs.railway.com/pricing/cost-control)
before creating services. Back up the existing local PostgreSQL database before switching the Mini App
to Railway, then restore that backup to Railway Postgres.

## PostgreSQL backups

The deployment includes `deploy/backup_postgres.sh`. Add a daily host cron entry, adjusting the checkout
path:

```cron
0 3 * * * cd /opt/planner && BACKUP_DIR=/var/backups/planner ./deploy/backup_postgres.sh
```

Backups are custom-format `pg_dump` files. Configure a separate retention policy for the backup directory
and periodically test restoring a dump; the backup script does not delete old backups.

## Local Mini App development

Run `npm --prefix web run dev` and the API on port 8000. Telegram's SDK is initialized when present and
the app remains usable in a normal browser without Telegram. `WEBAPP_URL` must use a public HTTPS URL to
open the site from a production Telegram bot; a local development server is not reachable from Telegram.

## Free static Mini App deployment (Cloudflare Pages)

For the current mock UI, deploy only the static frontend. Cloudflare Pages provides a stable HTTPS
`*.pages.dev` address, so this does not require buying a domain or moving the backend yet.

1. Push the repository to a Git provider supported by Cloudflare Pages and connect it in the Cloudflare
   dashboard (`Workers & Pages` -> `Create` -> `Pages` -> `Connect to Git`).
2. Set the project root directory to `web`.
3. Set the build command to `npm run build` and the build output directory to `dist`.
4. Deploy and copy the generated `https://<project>.pages.dev` address.
5. Put that URL in the bot host's `WEBAPP_URL` setting and restart the bot. For the current local bot,
   edit the ignored root `.env` and restart `python -m backend.bot.main`.

The repository can stay a monorepo: Pages supports setting the root directory for an app inside a
repository. Current screens use in-memory mock data, so they do not need an API URL. When connecting
the API later, set the frontend's `VITE_API_URL` at build time to the public API base URL and allow the
Pages origin in the API's `CORS_ORIGINS`.

For local API integration, `web/.env.development.local` sets `VITE_API_MODE=api` and points to `http://127.0.0.1:8000`. This ignored file is for local Vite development only. The separate Cloudflare Worker build has no API mode flag and therefore continues to use mock data. Telegram authentication is required before local API requests can run.

The site stays available independently, but the bot currently runs on the development computer. To
keep the bot available when that computer is off, deploy the bot and API to an always-on host. The
all-in-one Docker Compose + Caddy setup above is intended for a VPS; a free Oracle Always Free VM is
another option, but Oracle may reclaim idle Always Free instances, so it is not an uptime guarantee.
