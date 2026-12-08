"""개인 텔레그램 비서 (유저봇).

내 계정으로 로그인해서:
  - '저장된 메시지'에 입력한 명령(!help 등)을 수행
  - 정해진 시간에 정기 작업 수행 (메시지 보내기, 버튼 누르기, 요약)
  - 지정한 방의 키워드/멘션을 '저장된 메시지'로 알림
명령은 내가 '저장된 메시지'에 직접 쓴 것만 받으므로 다른 사람은 조작할 수 없다.
"""
import asyncio
import html
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from dotenv import load_dotenv
from telethon import TelegramClient, events, utils
from telethon.tl.types import Channel, Chat, User

from summarizer import Summarizer

BASE = Path(__file__).resolve().parent


def first_run_setup() -> None:
    """처음 실행이면 키를 물어보고 .env / config.yaml 을 만든다."""
    env = BASE / ".env"
    if not env.exists():
        from getpass import getpass
        print("=== 처음 실행: 키 입력 (my.telegram.org / console.anthropic.com) ===")
        api_id = input("TG_API_ID (숫자): ").strip()
        api_hash = getpass("TG_API_HASH (입력해도 화면에 안 보임): ").strip()
        claude = getpass("ANTHROPIC_API_KEY (요약 안 쓰면 그냥 Enter): ").strip()
        env.write_text(
            f"TG_API_ID={api_id}\nTG_API_HASH={api_hash}\nANTHROPIC_API_KEY={claude}\n",
            encoding="utf-8",
        )
        print(".env 저장 완료\n")
    cfg = BASE / "config.yaml"
    if not cfg.exists():
        cfg.write_text((BASE / "config.example.yaml").read_text(encoding="utf-8"), encoding="utf-8")
        print("config.yaml 을 기본값으로 만들었습니다. 정기 작업/알림은 이 파일에서 설정하세요.\n")


first_run_setup()
load_dotenv(BASE / ".env")

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO
)
log = logging.getLogger("bot")

CONFIG = yaml.safe_load((BASE / "config.yaml").read_text(encoding="utf-8")) or {}
TZ = ZoneInfo(CONFIG.get("timezone", "Asia/Seoul"))
PREFIX = CONFIG.get("command_prefix", "!")
SUMMARY_CFG = CONFIG.get("summary") or {}
MAX_MESSAGES = int(SUMMARY_CFG.get("max_messages", 500))
WATCH = CONFIG.get("watch") or {}
JOBS = CONFIG.get("jobs") or []
STATE_FILE = BASE / "state.json"
TG_LIMIT = 4000  # 텔레그램 메시지 길이 제한(4096)보다 약간 작게

client = TelegramClient(
    str(BASE / "userbot"), int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"]
)
summarizer = Summarizer(
    model=SUMMARY_CFG.get("model", "claude-opus-5-5"),
    effort=SUMMARY_CFG.get("effort", "medium"),
    instructions=SUMMARY_CFG.get("instructions", "한국어로 간결하게 요약해줘."),
)
scheduler = AsyncIOScheduler(timezone=TZ)
watch_ids: set[int] = set()
keywords = [k.casefold() for k in WATCH.get("keywords") or []]


# ---------------------------------------------------------------- 상태 저장
def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- 도우미
async def say(text: str) -> None:
    """'저장된 메시지'로 결과 보내기 (길면 나눠서)."""
    text = text.strip() or "(내용 없음)"
    while text:
        chunk, text = text[:TG_LIMIT], text[TG_LIMIT:]
        await client.send_message("me", chunk, link_preview=False)


async def resolve_chat(spec):
    """'me', @username, 숫자 ID, t.me 링크, 또는 방 이름 일부로 방 찾기."""
    spec = str(spec).strip()
    if spec.lower() in ("me", "self", "저장"):
        return await client.get_me()
    if re.fullmatch(r"-?\d+", spec):
        return await client.get_entity(int(spec))
    if spec.startswith("@") or "t.me/" in spec:
        return await client.get_entity(spec)
    needle = spec.casefold()
    async for d in client.iter_dialogs():
        if needle in (d.name or "").casefold():
            return d.entity
    raise ValueError(f"'{spec}' 방을 찾지 못했습니다. !chats 로 이름/ID를 확인하세요.")


def chat_name(entity) -> str:
    return utils.get_display_name(entity) or str(entity.id)


def chat_kind(entity) -> str:
    if isinstance(entity, User):
        return "봇" if entity.bot else "개인"
    if isinstance(entity, Channel):
        return "채널" if entity.broadcast else "그룹"
    if isinstance(entity, Chat):
        return "그룹"
    return "?"


def message_link(entity, msg_id: int) -> str:
    if getattr(entity, "username", None):
        return f"https://t.me/{entity.username}/{msg_id}"
    if isinstance(entity, Channel):
        return f"https://t.me/c/{entity.id}/{msg_id}"
    return ""


def media_label(m) -> str:
    if m.photo:
        return "[사진]"
    if m.video:
        return "[동영상]"
    if m.voice:
        return "[음성]"
    if m.sticker:
        return "[스티커]"
    if m.poll:
        q = m.poll.poll.question
        return f"[투표: {getattr(q, 'text', q)}]"
    if m.document:
        return f"[파일: {m.file.name or '이름없음'}]"
    return ""


async def fetch_messages(entity, limit=None, since=None, min_id=0):
    """오래된 순으로 메시지 목록 반환."""
    limit = min(limit or MAX_MESSAGES, MAX_MESSAGES)
    out = []
    async for m in client.iter_messages(entity, limit=limit, min_id=min_id):
        if since and m.date < since:
            break
        if m.action:  # 입장/퇴장 같은 서비스 메시지 제외
            continue
        out.append(m)
    out.reverse()
    return out


async def to_transcript(messages) -> str:
    lines = []
    names: dict[int, str] = {}
    for m in messages:
        sid = m.sender_id or 0
        if sid not in names:
            sender = await m.get_sender()
            names[sid] = chat_name(sender) if sender else "알수없음"
        when = m.date.astimezone(TZ).strftime("%m-%d %H:%M")
        body = " ".join(filter(None, [media_label(m), (m.message or "").replace("\n", " / ")]))
        reply = f"(↪{m.reply_to_msg_id}) " if m.reply_to_msg_id else ""
        lines.append(f"#{m.id} [{when}] {names[sid]}: {reply}{body}")
    return "\n".join(lines)


def parse_room_and_range(arg: str, default_count: int):
    """'방 이름 50' / '방 이름 12h' / '방 이름 3d' / '방 이름' 해석."""
    parts = arg.rsplit(maxsplit=1)
    if len(parts) == 2:
        last = parts[1].lower()
        if re.fullmatch(r"\d+", last):
            return parts[0], int(last), None
        mt = re.fullmatch(r"(\d+)([hd])", last)
        if mt:
            n, unit = int(mt.group(1)), mt.group(2)
            delta = timedelta(hours=n) if unit == "h" else timedelta(days=n)
            return parts[0], None, datetime.now(timezone.utc) - delta
    return arg, default_count, None


def split_pipe(arg: str):
    if "|" not in arg:
        raise ValueError("형식: 방 | 내용   (방과 내용 사이에 | 를 넣으세요)")
    a, b = arg.split("|", 1)
    return a.strip(), b.strip()


# ---------------------------------------------------------------- 동작
async def do_summarize(spec, count=None, since=None) -> str:
    entity = await resolve_chat(spec)
    msgs = await fetch_messages(entity, limit=count, since=since)
    if not msgs:
        return f"📭 {chat_name(entity)}: 메시지가 없습니다."
    transcript = await to_transcript(msgs)
    summary = await summarizer.summarize(chat_name(entity), transcript)
    return f"📝 {chat_name(entity)} (메시지 {len(msgs)}개)\n\n{summary}"


async def do_digest(specs) -> None:
    """지난번 이후 새 메시지만 모아서 방별로 요약."""
    state = load_state()
    last_ids = state.setdefault("digest_last", {})
    for spec in specs:
        try:
            entity = await resolve_chat(spec)
            key = str(entity.id)
            if key in last_ids:
                msgs = await fetch_messages(entity, min_id=last_ids[key])
            else:  # 처음이면 최근 24시간
                msgs = await fetch_messages(
                    entity, since=datetime.now(timezone.utc) - timedelta(days=1)
                )
            if not msgs:
                await say(f"📭 {chat_name(entity)}: 새 메시지 없음")
                continue
            summary = await summarizer.summarize(chat_name(entity), await to_transcript(msgs))
            await say(f"🗞 {chat_name(entity)} — 새 메시지 {len(msgs)}개\n\n{summary}")
            last_ids[key] = msgs[-1].id
            save_state(state)
        except Exception as e:
            log.exception("digest 실패: %s", spec)
            await say(f"⚠️ {spec} 요약 실패: {e}")
        await asyncio.sleep(1)  # 텔레그램 요청 간격


async def do_send(spec, text) -> str:
    entity = await resolve_chat(spec)
    await client.send_message(entity, text)
    return f"✅ {chat_name(entity)} 에 보냈습니다: {text[:100]}"


async def do_click(spec, button_text) -> str:
    entity = await resolve_chat(spec)
    async for m in client.iter_messages(entity, limit=20):
        if not m.buttons:
            continue
        for row in m.buttons:
            for b in row:
                if button_text in (b.text or ""):
                    result = await b.click()
                    answer = getattr(result, "message", None) or ""
                    return f"✅ {chat_name(entity)} 에서 '{b.text}' 버튼을 눌렀습니다. {answer}".strip()
    return f"⚠️ {chat_name(entity)} 의 최근 메시지에서 '{button_text}' 버튼을 찾지 못했습니다."


def _match_users(people, specs):
    """@username / 숫자 ID / 이름 일부 로 참여자 고르기."""
    chosen, unknown = {}, []
    for spec in specs:
        s = str(spec).strip().lstrip("@").casefold()
        hits = [
            u for u in people
            if (u.username or "").casefold() == s or str(u.id) == s or s in chat_name(u).casefold()
        ]
        if not hits:
            unknown.append(str(spec))
        for u in hits:
            chosen[u.id] = u
    return list(chosen.values()), unknown


async def find_missing(job):
    """remind 작업: 정해진 시간 이후로 글을 안 올린 사람 찾기."""
    entity = await resolve_chat(job["chat"])
    now = datetime.now(TZ)
    hh, mm = (int(x) for x in str(job.get("since", "00:00")).split(":"))
    start = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if start > now:
        start -= timedelta(days=1)

    me = await client.get_me()
    people = [
        u for u in await client.get_participants(entity)
        if not u.bot and not u.deleted and u.id != me.id
    ]
    unknown = []
    members = job.get("members") or "all"
    if members != "all":
        people, unknown = _match_users(people, members)
    if job.get("exclude"):
        excluded, _ = _match_users(people, job["exclude"])
        ex_ids = {u.id for u in excluded}
        people = [u for u in people if u.id not in ex_ids]

    keyword = (job.get("keyword") or "").casefold()
    need_photo = job.get("need_photo", False)
    posted = set()
    async for m in client.iter_messages(entity):
        if m.date < start:
            break
        if m.action:
            continue
        if keyword and keyword not in (m.message or "").casefold():
            continue
        if need_photo and not (m.photo or m.video or m.document):
            continue
        posted.add(m.sender_id)

    missing = [u for u in people if u.id not in posted]
    return entity, start, people, missing, unknown


def mention_html(u) -> str:
    return f'<a href="tg://user?id={u.id}">{html.escape(chat_name(u))}</a>'


async def do_remind(job, preview=False) -> str:
    entity, start, people, missing, unknown = await find_missing(job)
    room = chat_name(entity)
    head = f"[{job.get('name')}] {room} · {start.strftime('%m-%d %H:%M')} 이후"
    note = f"\n⚠️ 방에서 못 찾은 사람: {', '.join(unknown)}" if unknown else ""
    if not missing:
        return f"✅ {head}: {len(people)}명 모두 올렸어요.{note}"
    names = ", ".join(chat_name(u) for u in missing)
    if preview:
        return f"👀 {head}\n안 올린 사람 {len(missing)}/{len(people)}명: {names}\n(아직 태그 안 함){note}"
    template = job.get("text") or "{tags}\n아직 글을 안 올리셨어요! 🙏"
    tags = " ".join(mention_html(u) for u in missing)
    await client.send_message(
        entity, html.escape(template).replace("{tags}", tags), parse_mode="html"
    )
    return f"📣 {head}\n{len(missing)}명 태그했어요: {names}{note}"


def find_job(name: str) -> dict:
    needle = name.strip().casefold()
    for j in JOBS:
        if needle and needle in str(j.get("name", "")).casefold():
            return j
    raise ValueError(f"'{name}' 작업이 없습니다. {PREFIX}jobs 로 이름을 확인하세요.")


# ---------------------------------------------------------------- 명령어
HELP = f"""🤖 사용 가능한 명령 ('저장된 메시지'에 입력)

{PREFIX}chats [검색어] — 내 대화방 목록과 ID
{PREFIX}read 방 [개수] — 최근 메시지 보기 (기본 20)
{PREFIX}sum 방 [개수|12h|3d] — 요약 (기본 최근 100개)
{PREFIX}send 방 | 메시지 — 내 이름으로 보내기
{PREFIX}click 방 | 버튼글자 — 최근 메시지의 버튼 누르기
{PREFIX}digest — 정기 요약(digest) 작업 지금 실행
{PREFIX}jobs — 정기 작업 목록과 다음 실행 시각
{PREFIX}check 작업이름 — 안 올린 사람 미리 보기 (태그 안 함)
{PREFIX}run 작업이름 — 정기 작업 지금 바로 실행
{PREFIX}ping — 살아있는지 확인

방: 이름 일부, @username, 숫자 ID, me
예) {PREFIX}sum 회사 공지 24h
예) {PREFIX}send 가족 | 오늘 좀 늦어요"""


async def cmd_chats(arg):
    needle = arg.casefold()
    lines = []
    async for d in client.iter_dialogs(limit=None if needle else 40):
        if needle and needle not in (d.name or "").casefold():
            continue
        unread = f" · 안읽음 {d.unread_count}" if d.unread_count else ""
        lines.append(f"• {d.name} [{chat_kind(d.entity)}] {d.id}{unread}")
        if len(lines) >= 60:
            break
    return "💬 대화방\n" + ("\n".join(lines) or "(없음)")


async def cmd_read(arg):
    spec, count, since = parse_room_and_range(arg, 20)
    entity = await resolve_chat(spec)
    msgs = await fetch_messages(entity, limit=count, since=since)
    return f"📖 {chat_name(entity)}\n\n" + (await to_transcript(msgs) or "(메시지 없음)")


async def cmd_sum(arg):
    spec, count, since = parse_room_and_range(arg, 100)
    await say("⏳ 요약 중...")
    return await do_summarize(spec, count, since)


async def cmd_send(arg):
    return await do_send(*split_pipe(arg))


async def cmd_click(arg):
    return await do_click(*split_pipe(arg))


async def cmd_digest(arg):
    specs = [c for j in JOBS if j.get("action") == "digest" for c in j.get("chats", [])]
    if arg:
        specs = [arg]
    if not specs:
        return "config.yaml 에 digest 작업이 없습니다. (또는 !digest 방이름)"
    await say("⏳ 요약 중...")
    await do_digest(specs)
    return ""


async def cmd_jobs(arg):
    lines = []
    for job in scheduler.get_jobs():
        nxt = job.next_run_time.strftime("%m-%d %H:%M") if job.next_run_time else "-"
        lines.append(f"• {job.name} — 다음: {nxt}")
    return "⏰ 정기 작업\n" + ("\n".join(lines) or "(없음)")


async def cmd_check(arg):
    job = find_job(arg)
    if job.get("action") != "remind":
        return "check 는 remind(안 올린 사람 태그) 작업에만 쓸 수 있어요."
    return await do_remind(job, preview=True)


async def cmd_run(arg):
    job = find_job(arg)
    await make_job(job)()
    return ""


async def cmd_ping(arg):
    return "🏓 동작 중"


async def cmd_help(arg):
    return HELP


COMMANDS = {
    "help": cmd_help, "도움": cmd_help,
    "chats": cmd_chats, "read": cmd_read, "sum": cmd_sum,
    "send": cmd_send, "click": cmd_click, "digest": cmd_digest,
    "jobs": cmd_jobs, "ping": cmd_ping,
    "check": cmd_check, "확인": cmd_check, "run": cmd_run, "실행": cmd_run,
}


@client.on(events.NewMessage(chats="me", outgoing=True))
async def on_command(event):
    text = (event.raw_text or "").strip()
    if not text.startswith(PREFIX):
        return
    name, _, arg = text[len(PREFIX):].partition(" ")
    handler = COMMANDS.get(name.lower())
    if not handler:
        return
    log.info("명령: %s", text)
    try:
        result = await handler(arg.strip())
        if result:
            await say(result)
    except Exception as e:
        log.exception("명령 실패")
        await say(f"⚠️ {e}")


# ---------------------------------------------------------------- 키워드/멘션 알림
@client.on(events.NewMessage(incoming=True))
async def on_incoming(event):
    reason = None
    if event.chat_id in watch_ids and keywords:
        lowered = (event.raw_text or "").casefold()
        hit = [k for k in keywords if k in lowered]
        if hit:
            reason = f"키워드: {', '.join(hit)}"
    if not reason and WATCH.get("mentions", True) and event.mentioned and not event.is_private:
        reason = "나를 언급/답장"
    if not reason:
        return
    chat = await event.get_chat()
    sender = await event.get_sender()
    link = message_link(chat, event.id)
    await say(
        f"🔔 {chat_name(chat)} — {reason}\n"
        f"{chat_name(sender) if sender else ''}: {(event.raw_text or media_label(event.message))[:1500]}"
        + (f"\n{link}" if link else "")
    )


# ---------------------------------------------------------------- 정기 작업
def make_job(job: dict):
    action = job.get("action")

    async def run():
        log.info("정기 작업 실행: %s", job.get("name"))
        try:
            if action == "digest":
                await do_digest(job["chats"])
            elif action == "send":
                await do_send(job["chat"], job["text"])
            elif action == "click":
                result = await do_click(job["chat"], job["button"])
                if result.startswith("⚠️"):
                    await say(f"[{job.get('name')}] {result}")
            elif action == "summarize":
                await say(await do_summarize(job["chat"], job.get("count", 100)))
            elif action == "remind":
                await say(await do_remind(job))
        except Exception as e:
            log.exception("정기 작업 실패")
            await say(f"⚠️ 정기 작업 '{job.get('name')}' 실패: {e}")

    return run


def setup_jobs():
    for i, job in enumerate(JOBS):
        if job.get("action") not in ("digest", "send", "click", "summarize", "remind"):
            raise SystemExit(f"jobs[{i}] action 이 올바르지 않습니다: {job.get('action')}")
        scheduler.add_job(
            make_job(job),
            CronTrigger.from_crontab(job["cron"], timezone=TZ),
            name=job.get("name", f"job{i}"),
            misfire_grace_time=600,
            coalesce=True,
        )


async def main():
    await client.start()  # 처음 한 번은 전화번호와 인증코드를 물어봄
    me = await client.get_me()
    log.info("로그인: %s (id=%s)", chat_name(me), me.id)

    for spec in WATCH.get("chats") or []:
        try:
            watch_ids.add(utils.get_peer_id(await resolve_chat(spec)))
        except Exception as e:
            log.warning("감시 방 '%s' 찾기 실패: %s", spec, e)

    setup_jobs()
    scheduler.start()
    await say(f"🤖 비서 시작. 정기 작업 {len(JOBS)}개, 감시 방 {len(watch_ids)}개. {PREFIX}help 로 명령 보기")
    await client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
