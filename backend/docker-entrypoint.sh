#!/bin/sh
# Back up the database if there are new migrations, apply them (and create the secret key on
# first start), then start the server.
set -e
python manage.py backup_db --label pre-migrate --if-pending-migrations --keep 5
python manage.py migrate --noinput
# Only what changed; without it the tables are worked out as they are asked for.
python manage.py refresh_inflections || echo "Inflection tables not refreshed" >&2
exec "$@"
