#!/usr/bin/env bash
# Mac / Linux: 터미널에서 ./start.sh
set -e
cd "$(dirname "$0")"
if [ ! -d venv ]; then
  python3 -m venv venv
  ./venv/bin/pip install -q -r requirements.txt
fi
exec ./venv/bin/python bot.py
