#!/bin/bash
set -euo pipefail
# Run from a reviewed, clean Git archive, not from the running container.
find backend/migrations backend/alembic.ini Dockerfile.backend .dockerignore docker-compose.yml -type f -print0 |
    LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1
