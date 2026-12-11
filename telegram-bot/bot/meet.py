"""만남 기록 목록: 읽기, 3일치 갱신, 결과 미입력 찾기 (텔레그램과 무관한 순수 계산)."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from .common import DAYS, day_char

SEP_DEFAULT = "➖" * 10
RESULT_START = ("❤", "♥", "🧡", "💛", "💚", "💙", "💜", "💗", "💖", "⭕", "○", "◯", "✅", "❌", "✖", "💔")
RESULT_LETTER = re.compile(r"^[OoXxＯＸ](\s*[(（].*)?$")
PENDING_WORDS = ("대기",)


@dataclass
class Block:
    day: str
    header: str
    lines: list[str] = field(default_factory=list)


@dataclass
class Section:
    header: str
    school: str
    extra: list[str] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)


@dataclass
class Board:
    preamble: list[str]
    sections: list[Section]
    postamble: list[str]
    sep: str = SEP_DEFAULT


def is_board(text: str | None) -> bool:
    return bool(text) and "🔸" in text and "🔺" in text


def _is_sep(line: str) -> bool:
    s = line.strip()
    return len(s) >= 3 and set(s) <= set("➖—-─━=~")


def _day_of(header: str) -> str | None:
    rest = header.strip().lstrip("🔺").strip()
    return rest[0] if rest and rest[0] in DAYS else None


def parse_board(text: str) -> Board:
    pre, post, sections = [], [], []
    sep = SEP_DEFAULT
    cur_sec: Section | None = None
    cur_blk: Block | None = None
    after_sep = False
    for raw in text.splitlines():
        line = raw.rstrip()
        s = line.strip()
        if not s:
            if not sections and not after_sep:
                pre.append("")  # 머리말의 빈 줄은 그대로 살려요
            continue
        if _is_sep(s):
            sep = s
            cur_sec, cur_blk, after_sep = None, None, True
            continue
        if s.startswith("🔸"):
            cur_sec = Section(header=s, school=s.lstrip("🔸").strip())
            sections.append(cur_sec)
            cur_blk, after_sep = None, False
            continue
        if s.startswith("🔺") and cur_sec is not None:
            day = _day_of(s)
            if day:
                cur_blk = Block(day=day, header=s)
                cur_sec.blocks.append(cur_blk)
                continue
        if cur_blk is not None:
            cur_blk.lines.append(s)
        elif cur_sec is not None:
            cur_sec.extra.append(s)
        elif sections and after_sep:
            post.append(s)
        else:
            pre.append(line)
    return Board(preamble=pre, sections=sections, postamble=post, sep=sep)


def render_board(b: Board) -> str:
    parts = []
    for sec in b.sections:
        body = [sec.header]
        if sec.extra:
            body.append("\n".join(sec.extra))
        for blk in sec.blocks:
            body.append("\n".join([blk.header, *blk.lines]))
        parts.append("\n\n".join(body))
    out = "\n".join(b.preamble).strip()
    joiner = f"\n\n{b.sep}\n\n"
    if parts:
        out = (out + joiner if out else "") + joiner.join(parts)
    if b.postamble:
        out += joiner + "\n".join(b.postamble)
    return out


def window(today: dt.date, n: int = 3) -> list[str]:
    return [day_char(today + dt.timedelta(days=i)) for i in range(n)]


def needs_refresh(b: Board, today: dt.date) -> bool:
    want = window(today)
    return any([blk.day for blk in sec.blocks] != want for sec in b.sections)


def refreshed(b: Board, today: dt.date) -> Board:
    want = window(today)
    new_secs = []
    for sec in b.sections:
        by_day: dict[str, Block] = {}
        for blk in sec.blocks:
            if blk.day in by_day:
                by_day[blk.day].lines.extend(blk.lines)
            else:
                by_day[blk.day] = Block(blk.day, blk.header, list(blk.lines))
        blocks = [by_day.get(d) or Block(d, f"🔺{d}") for d in want]
        new_secs.append(Section(sec.header, sec.school, list(sec.extra), blocks))
    return Board(list(b.preamble), new_secs, list(b.postamble), b.sep)


def has_result(line: str) -> bool:
    fields = [f.strip() for f in line.split("/")]
    tail = fields[4:] if len(fields) > 4 else fields[-1:]
    if any(f.startswith(PENDING_WORDS) for f in tail):
        return False
    for f in tail:
        if f.startswith(RESULT_START) or RESULT_LETTER.match(f):
            return True
    return False


def zones_of(line: str) -> list[int]:
    fields = line.split("/")
    if len(fields) < 2:
        return []
    return sorted({int(z) for z in re.findall(r"\d+", fields[1])})


@dataclass
class Pending:
    school: str
    zones: list[int]
    line: str


def pending(b: Board, today: dt.date) -> list[Pending]:
    d = day_char(today)
    out = []
    for sec in b.sections:
        for blk in sec.blocks:
            if blk.day != d:
                continue
            for line in blk.lines:
                if "/" in line and not has_result(line):
                    out.append(Pending(sec.school, zones_of(line), line))
    return out
