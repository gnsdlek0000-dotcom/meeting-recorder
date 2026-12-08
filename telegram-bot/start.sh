#!/usr/bin/env bash
# Mac / Linux: 터미널에서  bash start.sh
set -e
cd "$(dirname "$0")"

# Python 3.10 이상 찾기
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3,10))' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10 이상이 필요합니다."
  echo "Mac: https://www.python.org/downloads/ 에서 받아 설치한 뒤 다시 실행하세요."
  exit 1
fi

if [ ! -x venv/bin/python ]; then
  echo "처음 실행: 필요한 프로그램 설치 중 (1~2분)..."
  "$PY" -m venv venv
  ./venv/bin/pip install -q --upgrade pip
  ./venv/bin/pip install -q -r requirements.txt
fi
exec ./venv/bin/python bot.py
