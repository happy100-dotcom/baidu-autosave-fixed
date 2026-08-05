#!/bin/sh
set -eu

mkdir -p /app/config /app/log

if [ ! -f /app/config/config.json ] || [ ! -s /app/config/config.json ]; then
    if [ -f /app/config/config.json ]; then
        cp /app/config/config.json "/app/config/config.json.empty.backup.$(date +%s)"
    fi
    cp /app/template/config.template.json /app/config/config.json
fi

chown -R appuser:appuser /app/config /app/log
chmod 750 /app/config /app/log
chmod 600 /app/config/config.json

exec gosu appuser python /app/web_app.py
