# 개인 텔레그램 비서 (유저봇)

내 텔레그램 계정으로 로그인해서 나 대신 읽고, 정리하고, 정해진 일을 하는 봇입니다.
명령은 **내 '저장된 메시지'(Saved Messages)** 에 입력합니다. 다른 사람은 조작할 수 없습니다.

## 할 수 있는 일
| 기능 | 방법 |
|---|---|
| 방 목록/ID 보기 | `!chats` , `!chats 회사` |
| 최근 메시지 보기 | `!read 가족 30` |
| 요약 | `!sum 회사 공지 24h` , `!sum 스터디 200` |
| 내 이름으로 보내기 | `!send 가족 \| 오늘 늦어요` |
| 버튼 누르기 | `!click @some_bot \| 출석` |
| 정기 요약 지금 실행 | `!digest` |
| 정기 작업 확인 | `!jobs` |
| 키워드·멘션 알림 | `config.yaml` 의 `watch` |
| 매일/매주 자동 작업 | `config.yaml` 의 `jobs` (요약·보내기·버튼 누르기) |

## 가장 쉬운 실행
1. Python 3.10 이상 설치 (Windows는 설치할 때 "Add Python to PATH" 체크)
2. 이 폴더를 받아서
   - Windows: `start.bat` 더블클릭
   - Mac/Linux: 터미널에서 `./start.sh`
3. 처음 한 번만: 키 3개 입력 → 전화번호 → 텔레그램으로 온 인증코드 입력
4. 텔레그램 '저장된 메시지'에 "🤖 비서 시작"이 오면 끝. `!help` 입력

## 직접 설치 (Python 3.10 이상)
```bash
cd telegram-bot
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # 키 입력
cp config.example.yaml config.yaml # 방, 키워드, 정기 작업 설정
python bot.py
```
처음 실행할 때 전화번호와 텔레그램 인증코드(2단계 비밀번호가 있으면 그것도)를 물어봅니다.
로그인 후 `userbot.session` 파일이 생기며 다음부터는 묻지 않습니다.

### 필요한 키
1. **TG_API_ID / TG_API_HASH**: https://my.telegram.org → API development tools → 앱 만들기
2. **ANTHROPIC_API_KEY**: https://console.anthropic.com → API Keys (요약 기능에만 필요)

## 계속 켜 두기
봇은 실행 중일 때만 동작합니다. 집 PC, 라즈베리파이, 작은 VPS 등에서 계속 실행하세요.
리눅스라면 systemd 서비스 예시:
```ini
# /etc/systemd/system/tg-assistant.service
[Unit]
Description=Telegram assistant
After=network-online.target

[Service]
WorkingDirectory=/home/USER/meeting-recorder/telegram-bot
ExecStart=/home/USER/meeting-recorder/telegram-bot/venv/bin/python bot.py
Restart=always

[Install]
WantedBy=multi-user.target
```
`sudo systemctl enable --now tg-assistant`

## ⚠️ 주의
- `userbot.session` 은 **내 계정 열쇠**입니다. 절대 공유하거나 깃에 올리지 마세요 (.gitignore 에 포함).
- 유저봇은 텔레그램 약관상 회색지대입니다. 대량 발송, 짧은 간격의 반복 전송, 모르는 사람에게 보내기는 피하세요. 계정이 제한될 수 있습니다.
- 요약할 때 해당 방의 메시지 내용이 Anthropic(Claude API)으로 전송됩니다.
- 혹시 세션이 유출된 것 같으면 텔레그램 설정 → 기기 → 해당 세션 종료.
