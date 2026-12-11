"""처음 한 번만, 내 컴퓨터에서 실행해요. 텔레그램 로그인 세션 값을 만들어 줘요.

    pip install telethon
    python login_once.py                 # 세션 값을 화면에 보여줘요
    python login_once.py --out 파일경로   # 화면에 안 보이고 파일로만 저장해요 (setup_mac.sh 가 씀)

api_id / api_hash 는 TG_API_ID / TG_API_HASH 환경변수가 있으면 그걸 쓰고, 없으면 물어봐요.
⚠️ 세션 값은 내 텔레그램 계정 열쇠예요. 채팅·메모·코드에 절대 붙여넣지 마세요.
"""
import os
import sys

from telethon.sessions import StringSession
from telethon.sync import TelegramClient

api_id = int(os.environ.get("TG_API_ID") or input("api_id (my.telegram.org 에서 받은 숫자): ").strip())
api_hash = os.environ.get("TG_API_HASH") or input("api_hash: ").strip()
out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None

print("\n전화번호는 +82 로 시작하게 넣어요 (예: +821012345678). 인증 코드는 텔레그램 앱으로 와요.\n")
with TelegramClient(StringSession(), api_id, api_hash) as client:
    me = client.get_me()
    session = client.session.save()
    client.send_message("me", "✅ 광산 자동 알림용 로그인 완료")

print("\n로그인 완료:", me.first_name)
if out:
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(session)
    print("세션 값을 파일에 저장했어요 (화면에는 안 보여요).")
else:
    print("\n아래 한 줄 전체가 TG_SESSION 값이에요:\n")
    print(session)
