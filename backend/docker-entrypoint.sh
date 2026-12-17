#!/bin/sh
# Back up the database if there are new migrations, apply them (and create the secret key on
# first start), then start the server.
set -e
python manage.py backup_db --label pre-migrate --if-pending-migrations --keep 5
python manage.py migrate --noinput
exec "$@"
