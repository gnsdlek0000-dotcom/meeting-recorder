#!/usr/bin/env bash
# 봇 프로그램만 새 버전으로 바꾸기 (키, 설정, 로그인 정보는 그대로)
set -e
URL=https://github.com/gnsdlek0000-dotcom/meeting-recorder/archive/refs/heads/claude/inspiring-pascal-hsrlxq.zip
DEST="$HOME/telegram-bot"
TMP="$(mktemp -d)"
curl -sSL -o "$TMP/tg.zip" "$URL"
unzip -q "$TMP/tg.zip" -d "$TMP"
SRC="$TMP/meeting-recorder-claude-inspiring-pascal-hsrlxq/telegram-bot"
mkdir -p "$DEST"
cp "$SRC"/*.py "$SRC"/*.sh "$SRC"/*.bat "$SRC"/requirements.txt "$SRC"/config.example.yaml "$SRC"/README.md "$DEST"/
rm -rf "$TMP"
if [ -x "$DEST/venv/bin/pip" ]; then "$DEST/venv/bin/pip" install -q -r "$DEST/requirements.txt"; fi
echo "✅ 업데이트 완료! 이제  bash ~/telegram-bot/start.sh  로 다시 켜세요."
