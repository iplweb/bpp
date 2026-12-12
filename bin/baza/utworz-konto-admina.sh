#!/bin/sh
set -euo pipefail

uv run python src/manage.py createsuperuser --username admin --noinput --email admin@admin.pl;
./bin/baza/ustaw-domyslne-haslo-admina.sh
