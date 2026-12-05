#!/bin/sh
# Runs before the API starts in Docker: bring the schema up to date, then create the admin if configured.
# Both steps are idempotent, so restarting the container is always safe.
set -e
alembic upgrade head
python -m app.cli seed
exec "$@"
