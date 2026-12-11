#!/bin/bash
# 내일 맥미니에서 한 번에: (1) 광산대학 사이트 v120 배포  (2) 텔레그램 자동 알림 설정
# 실행: 터미널에 아래 한 줄
#   curl -fsSL https://raw.githubusercontent.com/gnsdlek0000-dotcom/meeting-recorder/claude/pensive-goldberg-zk1teg/mac-tomorrow/run_all.sh -o ~/run_all.sh && bash ~/run_all.sh
# 하나가 실패해도 다음 것은 계속해요. 끝에 결과를 모아서 보여 줘요.

say() { printf "\n\033[1;35m▶ %s\033[0m\n" "$1"; }
R1="안 함"; R2="안 함"

# ---------------- (1) 광산대학 사이트 v120 배포 ----------------
site() {
  set -e
  local BRANCH="claude/pensive-goldberg-zk1teg"
  local DEPLOY_ID="AKfycbzm2I6O4n7aQZm_YZk7hlSErYmdhwh5fQ4cnh_KP_JcoYDpekeaWplAtbZpgsqUpDB4"
  local CLASP="npx -y @google/clasp@2.4.2"
  cd "$HOME/Library/Mobile Documents/com~apple~CloudDocs/광산대학폴더"
  command -v gh >/dev/null && gh auth status >/dev/null 2>&1 && gh auth setup-git || true
  say "1-1 깃허브에서 v120 받기"
  if [ -d .git ]; then
    git fetch origin "$BRANCH" && git merge --no-edit FETCH_HEAD
  else
    local TMP; TMP=$(mktemp -d)
    git clone -q --depth 1 -b "$BRANCH" https://github.com/gnsdlek0000-dotcom/gs-univ "$TMP"
    cp "$TMP"/src/* src/; cp "$TMP"/배포.sh "$TMP"/변경이력.md "$TMP"/README.md . 2>/dev/null || true; rm -rf "$TMP"
  fi
  grep -q "첵포" src/dj.html || { echo "❌ 새 코드(첵포)가 안 들어왔어요"; return 1; }
  say "1-2 구글 로그인 확인"
  [ -f "$HOME/.clasprc.json" ] || $CLASP login
  say "1-3 구글에 코드 올리기"
  $CLASP push -f
  say "1-4 공개 주소에 새 버전 배포"
  $CLASP deploy -i "$DEPLOY_ID" -d "v120 첵포·좌판→개척(좌판)·엑셀모드 뺌·봇 보고·태그 알림"
}

# ---------------- (2) 텔레그램 자동 알림 (ㅋ 세션) ----------------
bot() {
  set -e
  curl -fsSL https://raw.githubusercontent.com/gnsdlek0000-dotcom/meeting-recorder/claude/bold-faraday-9isczt/telegram-bot/setup_mac.sh -o "$HOME/setup_mac.sh"
  bash "$HOME/setup_mac.sh"
}

say "(1) 광산대학 사이트 v120 배포"
if (site); then R1="✅ 성공"; else R1="❌ 실패 (위 오류 문구를 Claude에게 보여 주세요)"; fi

printf "\n(2) 텔레그램 자동 알림 설정을 이어서 할까요? 입력할 게 5가지(맥 비번·GitHub 승인·api_id/hash·전화번호/인증코드·사이트 아이디/비번) 있어요. [Y/n] "
read -r a </dev/tty || a=y
if [ "${a:-y}" != "n" ] && [ "${a:-y}" != "N" ]; then
  say "(2) 텔레그램 자동 알림 설정"
  if (bot); then R2="✅ 성공"; else R2="❌ 실패 (위 오류 문구를 Claude에게 보여 주세요)"; fi
fi

say "결과"
echo "(1) 사이트 v120 배포: $R1"
echo "    → https://gwangsan-univ.github.io 새로고침 → 부서 티앰 입력 → 티엠결과 오른쪽 주황 '첵포' 칸"
echo "(2) 텔레그램 자동 알림: $R2"
echo "    → 텔레그램 '나의 저장한 메시지'에 🛠 설정 점검 결과 (방 6개 ✅, 전도구역장 5명 ✓)"
echo "(잊지 말기) @BotFather → /setprivacy → 도전 봇 → Disable → 봇을 단체방에서 내보냈다 다시 초대"
