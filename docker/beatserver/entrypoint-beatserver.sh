#!/bin/sh -e

cd /app

# Czekaj na zaleznosci (Redis - beat tylko publikuje zadania). Demon Dockera po restarcie hosta podnosi
# kontenery naraz, bez kolejnosci z depends_on - wiec czekamy tutaj, po cichu,
# zamiast konczyc sie tracebackiem i restartowac w kolko. Dziala tez bez DNS.
# W tle + `wait`, zeby SIGTERM (docker stop) przerwal czekanie od razu: sh jako
# PID 1 obsluguje trap dopiero po zakonczeniu polecenia pierwszoplanowego.
# Patrz src/django_bpp/czekaj_na_zaleznosci.py (BPP_CZEKAJ_*).
trap 'exit 143' TERM INT
python src/django_bpp/czekaj_na_zaleznosci.py --redis &
wait $! || exit 1
trap - TERM INT

if [ "$ENABLE_AUTORELOAD_ON_CODE_CHANGE" = "1" ] || [ "$ENABLE_AUTORELOAD_ON_CODE_CHANGE" = "true" ]; then
    echo "Auto-reload ENABLED for beat"
    exec watchmedo auto-restart --directory=/app/src --pattern=*.py --recursive --ignore-patterns '__pycache__/*;*.pyc' -- celery -A django_bpp.celery_tasks beat -S django_bpp.beat_heartbeat:HeartbeatScheduler --pidfile=/celerybeat.pid -s /celerybeat-schedule
else
    exec celery -A django_bpp.celery_tasks beat -S django_bpp.beat_heartbeat:HeartbeatScheduler --pidfile=/celerybeat.pid -s /celerybeat-schedule
fi
