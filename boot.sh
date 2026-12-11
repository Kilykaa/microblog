#!/bin/sh
set -e

flask --app microblog db upgrade
flask --app microblog translate compile

exec gunicorn -w 2 -b 0.0.0.0:5000 \
    --access-logfile - \
    --error-logfile - \
    microblog:app