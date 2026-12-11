"""처음 한 번만, 내 컴퓨터에서 실행해요. 텔레그램 로그인 세션 값을 만들어 줘요.

    pip install telethon
    python login_once.py

나온 긴 글자(세션 값)를 GitHub 저장소 → Settings → Secrets and variables → Actions
→ New repository secret 에 이름 TG_SESSION 으로 넣어요.
⚠️ 세션 값은 내 텔레그램 계정 열쇠예요. 채팅·메모·코드에 절대 붙여넣지 마세요.
"""
from telethon.sessions import StringSession
from telethon.sync import TelegramClient

api_id = int(input("api_id (my.telegram.org 에서 받은 숫자): ").strip())
api_hash = input("api_hash: ").strip()

with TelegramClient(StringSession(), api_id, api_hash) as client:
    me = client.get_me()
    session = client.session.save()
    client.send_message("me", "✅ 자동 알림용 로그인 완료 (세션 값은 터미널에만 나와요)")

print("\n로그인:", me.first_name)
print("\n아래 한 줄 전체가 TG_SESSION 값이에요:\n")
print(session)
