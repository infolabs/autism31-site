#!/usr/bin/env sh
set -eu

python manage.py migrate --noinput
python manage.py collectstatic --noinput --verbosity 0

exec gunicorn autism31_site.wsgi:application \
  --bind=unix:/app/socket/gunicorn.sock \
  --umask=0 \
  --user=appuser \
  --group=appuser \
  --workers="${GUNICORN_WORKERS:-2}" \
  --timeout=120 \
  --max-requests=1500 \
  --max-requests-jitter=150 \
  --access-logfile=- \
  --error-logfile=-
