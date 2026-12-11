#!/bin/bash
# 광산 자동 알림 — 맥에서 한 번에 설정하기
# 하는 일: 도구 설치 → 비공개 저장소 만들기 → 텔레그램 로그인 → 비밀값 넣기 → 시험 실행
# 중간에 물어보는 것만 입력하면 돼요. 비밀번호는 화면에 안 보여요.
set -euo pipefail

OWNER_REPO_SRC="gnsdlek0000-dotcom/meeting-recorder"
SRC_BRANCH="claude/bold-faraday-9isczt"
REPO="gwangsan-telegram-bot"
DIR="$HOME/$REPO"

say() { printf "\n\033[1;35m▶ %s\033[0m\n" "$1"; }

say "1/6 필요한 도구 확인 (Homebrew, gh, python)"
if ! command -v brew >/dev/null; then
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  eval "$(/opt/homebrew/bin/brew shellenv 2>/dev/null || /usr/local/bin/brew shellenv)"
fi
command -v gh >/dev/null || brew install gh
command -v python3 >/dev/null || brew install python

say "2/6 GitHub 로그인 (브라우저가 열리면 승인해 주세요)"
gh auth status >/dev/null 2>&1 || gh auth login --hostname github.com --git-protocol https --web
gh auth setup-git

say "3/6 코드 가져와서 비공개 저장소 만들기"
TMP="$(mktemp -d)"
gh repo clone "$OWNER_REPO_SRC" "$TMP/src" -- -q -b "$SRC_BRANCH"
if [ ! -d "$DIR/.git" ]; then
  mkdir -p "$DIR"
  cp -R "$TMP/src/telegram-bot/." "$DIR/"
  cd "$DIR"
  git init -q -b main
  git add -A
  git -c user.name="$(gh api user -q .login)" -c user.email="noreply@github.com" commit -q -m "광산대학지역 텔레그램 자동 알림"
else
  cd "$DIR"
fi
ME="$(gh api user -q .login)"
if ! gh repo view "$ME/$REPO" >/dev/null 2>&1; then
  gh repo create "$REPO" --private --source=. --remote=origin --push
else
  git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/$ME/$REPO.git"
  git push -u origin main
fi
rm -rf "$TMP"

say "4/6 텔레그램 API 키 (https://my.telegram.org → API development tools)"
open "https://my.telegram.org/apps" 2>/dev/null || true
read -r -p "api_id (숫자): " TG_API_ID
read -r -s -p "api_hash (안 보여요): " TG_API_HASH; echo
export TG_API_ID TG_API_HASH

say "5/6 텔레그램 로그인 (전화번호 +82..., 텔레그램 앱으로 온 코드 입력)"
python3 -m venv .venv
.venv/bin/pip install -q "telethon>=1.36,<2"
SESSION_FILE="$(mktemp)"
.venv/bin/python login_once.py --out "$SESSION_FILE"

say "6/6 GitHub 비밀값 넣기"
printf "%s" "$TG_API_ID"   | gh secret set TG_API_ID
printf "%s" "$TG_API_HASH" | gh secret set TG_API_HASH
gh secret set TG_SESSION < "$SESSION_FILE"
rm -f "$SESSION_FILE"
read -r -p "광산대학 사이트 아이디 (전도구역장 이상): " SITE_ID
read -r -s -p "사이트 비밀번호 (안 보여요): " SITE_PW; echo
printf "%s" "$SITE_ID" | gh secret set SITE_ID
printf "%s" "$SITE_PW" | gh secret set SITE_PW
unset TG_API_HASH SITE_PW

say "시험 실행: 설정 점검 결과가 텔레그램 '나의 저장한 메시지'로 와요"
sleep 3
gh workflow run bot.yml -f job=setup -f dry_run=true
echo "1~2분 뒤 텔레그램 '나의 저장한 메시지'를 확인하세요."
echo "진행 상황: https://github.com/$ME/$REPO/actions"
echo
echo "✅ 끝! 이제 정해진 시간(10:00 / 22:00 / 23:00 / 02:00 / 일 09:00)에 자동으로 돌아가요."
