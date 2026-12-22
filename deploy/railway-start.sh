#!/bin/sh
set -eu

case "${SERVICE_ROLE:-}" in
    api)
        python -m alembic -c backend/alembic.ini upgrade head
        exec python -m uvicorn backend.api.main:app --host 0.0.0.0 --port "${PORT:-8000}"
        ;;
    bot)
        exec python -m backend.bot.main
        ;;
    *)
        echo "SERVICE_ROLE must be either 'api' or 'bot'." >&2
        exit 64
        ;;
esac
