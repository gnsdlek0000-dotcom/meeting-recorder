"""텔레그램(내 계정) 연결, 방 찾기, 태그 만들기, 보내기."""
from __future__ import annotations

import html
import logging
import os

from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.types import Channel, Chat, User

from .common import Config, norm

log = logging.getLogger("bot")


async def connect() -> TelegramClient:
    client = TelegramClient(
        StringSession(os.environ["TG_SESSION"]),
        int(os.environ["TG_API_ID"]),
        os.environ["TG_API_HASH"],
    )
    await client.connect()
    if not await client.is_user_authorized():
        raise RuntimeError("텔레그램 로그인이 풀렸어요. login_once.py 로 세션 값을 다시 만들어 주세요.")
    return client


class Rooms:
    """방 이름(일부)으로 대화방 찾기."""

    def __init__(self, client: TelegramClient):
        self.client = client
        self._dialogs = None

    async def all(self):
        if self._dialogs is None:
            self._dialogs = [
                d async for d in self.client.iter_dialogs()
                if isinstance(d.entity, (Chat, Channel))
            ]
        return self._dialogs

    async def find(self, name: str):
        if name == "me":
            return "me", "나의 저장한 메시지"
        want = norm(name)
        hits = [d for d in await self.all() if want and want in norm(d.name)]
        if not hits:
            raise LookupError(f"방을 못 찾았어요: '{name}'")
        exact = [d for d in hits if norm(d.name) == want]
        d = (exact or hits)[0]
        if len(hits) > 1 and not exact:
            log.warning("'%s' 와 비슷한 방이 여러 개라 '%s' 을 골랐어요", name, d.name)
        return d.entity, d.name


class Members:
    """방 참가자 중에서 구역장 이름으로 사람 찾기."""

    def __init__(self, users: list[User], usernames: dict[str, str]):
        self.users = [u for u in users if not u.bot and not u.deleted]
        self.usernames = usernames

    @classmethod
    async def load(cls, client: TelegramClient, room, cfg: Config) -> "Members":
        return cls(await client.get_participants(room), cfg.usernames)

    @staticmethod
    def display(u: User) -> str:
        return " ".join(p for p in [u.first_name, u.last_name] if p)

    def find(self, name: str) -> User | None:
        n = norm(name)
        if not n:
            return None
        exact = [u for u in self.users if norm(self.display(u)) == n]
        part = [u for u in self.users if n in norm(self.display(u))]
        hits = exact or part
        return hits[0] if len(hits) == 1 else None

    def mention(self, name: str, dry: bool) -> tuple[str, bool]:
        """HTML 태그 글자와 찾았는지 여부."""
        if not name:
            return "<b>(구역장 미등록)</b>", False
        if name in self.usernames:
            un = self.usernames[name]
            return (f"<b>@{html.escape(un)}</b>" if dry else f"@{html.escape(un)}"), True
        u = self.find(name)
        if u is None:
            return f"<b>{html.escape(name)}</b>", False
        if dry:
            return f"<b>@{html.escape(name)}</b>✓", True
        return f'<a href="tg://user?id={u.id}">@{html.escape(name)}</a>', True


class Sender:
    """보내기. 시험 모드(dry)면 모두 '나의 저장한 메시지'로 보내요."""

    def __init__(self, client: TelegramClient, dry: bool):
        self.client = client
        self.dry = dry

    def _target(self, room, label: str, text: str, is_html: bool):
        if not self.dry or room == "me":
            return room, text
        note = f"[시험 · 원래 보낼 곳: {label}]\n\n"
        return "me", (html.escape(note) if is_html else note) + text

    async def text(self, room, label: str, text: str, is_html: bool = False):
        target, body = self._target(room, label, text, is_html)
        log.info("보내기 → %s (%d자)", "나의 저장한 메시지" if target == "me" else label, len(body))
        await self.client.send_message(
            target, body, parse_mode="html" if is_html else None, link_preview=False
        )

    async def photo(self, room, label: str, path, caption: str = ""):
        target, cap = self._target(room, label, caption, False)
        log.info("사진 보내기 → %s : %s", label, path)
        await self.client.send_file(target, str(path), caption=cap, parse_mode=None)
