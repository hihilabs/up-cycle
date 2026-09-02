#!/bin/bash
set -e
APP_DIR=/var/www/vhosts/seedlingsociety.com/app
SOCKET=$APP_DIR/ss.sock

cd $APP_DIR
source $APP_DIR/venv/bin/activate

# Clean up stale socket
rm -f $SOCKET

gunicorn \
    --workers 3 \
    --bind unix:$SOCKET \
    --log-level info \
    --error-logfile $APP_DIR/logs/gunicorn-error.log \
    --access-logfile $APP_DIR/logs/gunicorn-access.log \
    seedlingsociety.wsgi:application &

PID=$!

# Wait for socket to be created, then fix ACL for Apache (www-data)
for i in $(seq 1 60); do
    if [ -S "$SOCKET" ]; then
        chgrp www-data "$SOCKET" 2>/dev/null || true
        setfacl -m g:www-data:rwx "$SOCKET" 2>/dev/null || setfacl -m u:www-data:rwx "$SOCKET" 2>/dev/null || true
        break
    fi
    sleep 0.5
done

# Re-check permissions if socket still exists
if [ -S "$SOCKET" ]; then
    chgrp www-data "$SOCKET" 2>/dev/null || true
    setfacl -m g:www-data:rwx "$SOCKET" 2>/dev/null || setfacl -m u:www-data:rwx "$SOCKET" 2>/dev/null || true
fi

wait $PID
