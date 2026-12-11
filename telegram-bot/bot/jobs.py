"""정해진 시간에 하는 일들."""
from __future__ import annotations

import html
import logging
from collections import defaultdict

from . import check, meet
from .common import Config, day_char, now, service_date
from .tg import Members, Rooms, Sender

log = logging.getLogger("bot")


class Ctx:
    def __init__(self, cfg: Config, client, dry: bool):
        self.cfg, self.client, self.dry = cfg, client, dry
        self.rooms = Rooms(client)
        self.send = Sender(client, dry)
        self.notes: list[str] = []  # 설정 문제 등 나에게 알려줄 것

    async def latest(self, room, pred, limit: int = 300, on_date=None):
        async for m in self.client.iter_messages(room, limit=limit):
            if on_date is not None and m.date.astimezone(now().tzinfo).date() < on_date:
                return None
            if m.message and pred(m.message):
                if on_date is None or m.date.astimezone(now().tzinfo).date() == on_date:
                    return m
        return None


def _label(d) -> str:
    return f"{d.month}/{d.day}({day_char(d)})"


# ── ① 10:00 만남 기록 3일치 갱신 ─────────────────────────
async def meet_refresh(c: Ctx):
    room, label = await c.rooms.find(c.cfg.meet_room)
    today = service_date()
    msg = await c.latest(room, meet.is_board)
    if msg is None:
        c.notes.append(f"'{label}' 에서 만남 기록 목록을 못 찾아 갱신하지 못했어요.")
        return
    board = meet.parse_board(msg.message)
    if not board.sections:
        c.notes.append("만남 기록 목록에서 학교(🔸)를 못 읽었어요.")
        return
    if not meet.needs_refresh(board, today):
        log.info("이미 %s 기준 3일치로 갱신돼 있어요. 넘어가요.", _label(today))
        return
    await c.send.text(room, label, meet.render_board(meet.refreshed(board, today)))


# ── ② 23:00 만남 결과 미입력 태그 ────────────────────────
async def meet_tag(c: Ctx):
    room, label = await c.rooms.find(c.cfg.meet_room)
    today = service_date(night=True)
    msg = await c.latest(room, meet.is_board)
    if msg is None:
        c.notes.append(f"'{label}' 에서 만남 기록 목록을 못 찾아 결과 확인을 못 했어요.")
        return
    items = meet.pending(meet.parse_board(msg.message), today)
    if not items:
        log.info("오늘 만남 결과가 모두 입력됐어요.")
        return
    members = await Members.load(c.client, room, c.cfg)
    by_school: dict[str, list[str]] = defaultdict(list)
    for p in items:
        by_school[p.school].append(p.line)

    out = [f"🔔 오늘 {_label(today)} 만남 결과가 아직 없어요.",
           "결과(❤️/⭕️ 또는 ❌/💔)를 적어서 목록을 다시 올려 주세요. (대기 = 미입력)", ""]
    for school, lines in by_school.items():
        dept = c.cfg.dept_for(school)
        tag, ok = members.mention(dept.leader if dept else "", c.dry)
        if not ok:
            c.notes.append(f"태그 못 함: {school} 전도 구역장 '{(dept and dept.leader) or '미등록'}'")
        out.append(f"🔸 {html.escape(school)} {tag} ({len(lines)}건)")
        out += [f"  - {html.escape(line)}" for line in lines]
        out.append("")
    await c.send.text(room, label, "\n".join(out).strip(), is_html=True)


async def _check_room(c: Ctx, d):
    try:
        return await c.rooms.find(d.check_room)
    except LookupError as e:
        c.notes.append(str(e))
        return None, None


async def _zones(c: Ctx, d, room) -> list[int]:
    """구역 수: 이 방에 마지막으로 올라온 점검표의 구역 번호들 (없으면 설정값)."""
    last = await c.latest(room, check.is_check_post)
    zones = sorted(check.circles(last.message)) if last else []
    if not zones:
        zones = list(d.zones)
    if not zones:
        c.notes.append(f"{d.name}: 지난 점검표가 없어서 구역 수를 모르겠어요. config.yaml 의 zones 를 채워 주세요.")
    return zones


# ── ⑤ 10:00 창출점검표 올리기 ───────────────────────────
async def check_post(c: Ctx):
    today = service_date()
    for d in c.cfg.departments:
        if not d.check_room:
            continue
        room, label = await _check_room(c, d)
        if room is None:
            continue
        if await c.latest(room, check.is_check_post, on_date=today):
            log.info("%s: 오늘 점검표가 이미 있어요. 넘어가요.", d.name)
            continue
        zones = await _zones(c, d, room)
        if zones:
            await c.send.text(room, label, check.template(c.cfg.site_url, zones))


# ── ⑥ 22:00 / 23:00 창출점검 태그 ───────────────────────
async def check_tag(c: Ctx, final: bool):
    today = service_date(night=True)
    for d in c.cfg.departments:
        if not d.check_room:
            continue
        room, label = await _check_room(c, d)
        if room is None:
            continue
        msg = await c.latest(room, check.is_check_post, on_date=today)
        zones = sorted(check.circles(msg.message)) if msg else []
        if not zones:
            zones = await _zones(c, d, room)
        todo = check.unfinished(msg.message if msg else None, zones)
        if not todo:
            log.info("%s: 모든 구역 점검 완료", d.name)
            continue
        members = await Members.load(c.client, room, c.cfg)
        tag, ok = members.mention(d.leader, c.dry)
        if not ok:
            c.notes.append(f"태그 못 함: {d.name} 전도 구역장 '{d.leader or '미등록'}'")
        head = "🚨 마지막 알림 (23:00)" if final else "⏰ 사이트 갱신 점검 (22:00)"
        out = [f"{head} {tag}"]
        if msg is None:
            out.append("오늘 올라온 점검표를 못 찾았어요.")
        out += ["⭕️ 4개(티앰점검·일일보고·섭외자리스트·만남예정)가 안 된 구역이에요.", ""]
        out += [f"{z}구역 — ⭕️ {n}/{check.NEEDED}" for z, n in todo.items()]
        await c.send.text(room, label, "\n".join(out), is_html=True)


# ── ③ 일요일 09:00 지역 화면 캡처 ───────────────────────
async def weekly_capture(c: Ctx):
    from .capture import OUT, Site
    from .excel import split

    room, label = await c.rooms.find(c.cfg.report_to)
    stamp = now().strftime("%m/%d")
    async with Site(c.cfg) as site:
        await site.login_and_open_region()
        for i, tab in enumerate(c.cfg.site.get("weekly_tabs", []), 1):
            try:
                path = await site.shot_tab(tab, OUT / f"week-{i}.png")
            except Exception as e:
                c.notes.append(f"'{tab}' 캡처 실패: {e}")
                continue
            parts = split(path)
            for j, p in enumerate(parts, 1):
                cap = f"📈 지역 주간 · {tab} ({stamp})" + (f" {j}/{len(parts)}" if len(parts) > 1 else "")
                await c.send.photo(room, label, p, cap)


# ── ④ 매일 02:00 만남분석 엑셀 ─────────────────────────
async def excel_capture(c: Ctx):
    from .capture import OUT, Site
    from .excel import render

    room, label = await c.rooms.find(c.cfg.report_to)
    async with Site(c.cfg) as site:
        await site.login_and_open_region()
        xlsx = await site.download_excel()
    shots = await render(xlsx, OUT)
    if not shots:
        c.notes.append("만남분석 엑셀에 내용이 없어요.")
    stamp = now().strftime("%m/%d %H:%M")
    for title, p in shots:
        await c.send.photo(room, label, p, f"📊 만남분석 · {title} ({stamp} 기준)")


# ── 설정 점검 (처음 한 번) ──────────────────────────────
async def setup_check(c: Ctx):
    lines = ["🛠 설정 점검 결과", ""]
    try:
        room, label = await c.rooms.find(c.cfg.meet_room)
        lines.append(f"✅ 만남 기록방: {label}")
        members = await Members.load(c.client, room, c.cfg)
        for d in c.cfg.departments:
            _, ok = members.mention(d.leader, True)
            lines.append(f"   {'✓' if ok else '✗ 못 찾음'} {d.name} 전도 구역장 {d.leader}")
    except LookupError:
        lines.append(f"❌ 만남 기록방 '{c.cfg.meet_room}' 을 못 찾음")
    for d in c.cfg.departments:
        if not d.check_room:
            lines.append(f"⚪ {d.name} 창출점검방: 설정 안 됨")
            continue
        room, label = await _check_room(c, d)
        if room is None:
            lines.append(f"❌ {d.name} 창출점검방 '{d.check_room}' 을 못 찾음")
            continue
        members = await Members.load(c.client, room, c.cfg)
        _, ok = members.mention(d.leader, True)
        zones = await _zones(c, d, room)
        lines.append(f"✅ {d.name} 창출점검방: {label} · 구역 {len(zones)}개 {zones}"
                     f" · 구역장 {d.leader} {'✓' if ok else '✗ 못 찾음'}")
    groups = [d.name for d in await c.rooms.all()]
    lines += ["", "내가 들어가 있는 단체방:", *[f" · {g}" for g in groups[:80]]]
    c.notes.clear()
    await c.send.text("me", "나의 저장한 메시지", "\n".join(lines))
