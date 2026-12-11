"""설정, 한국 시간, 이름 정리 같은 공통 도구."""
from __future__ import annotations

import datetime as dt
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

KST = ZoneInfo("Asia/Seoul")
DAYS = "월화수목금토일"
ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Dept:
    name: str
    aliases: list[str]
    check_room: str
    leader: str             # 그 부서 전도 구역장 (태그 대상)
    zones: list[int]        # 점검표가 한 번도 없을 때만 쓰는 구역 번호


@dataclass
class Config:
    site_url: str
    meet_room: str
    report_to: str
    departments: list[Dept]
    usernames: dict[str, str] = field(default_factory=dict)
    site: dict = field(default_factory=dict)

    def dept_for(self, school: str) -> Dept | None:
        s = norm(school)
        for d in self.departments:
            if any(norm(a) and norm(a) in s for a in [d.name, *d.aliases]):
                return d
        return None


def load_config(path: Path | None = None) -> Config:
    raw = yaml.safe_load((path or ROOT / "config.yaml").read_text(encoding="utf-8"))
    depts = [
        Dept(
            name=d["name"],
            aliases=d.get("aliases") or [d["name"]],
            check_room=(d.get("check_room") or "").strip(),
            leader=(d.get("leader") or "").strip(),
            zones=sorted(int(z) for z in (d.get("zones") or [])),
        )
        for d in raw["departments"]
    ]
    return Config(
        site_url=raw["site_url"],
        meet_room=raw["meet_room"],
        report_to=raw.get("report_to") or "me",
        departments=depts,
        usernames={k: str(v).lstrip("@") for k, v in (raw.get("usernames") or {}).items() if v},
        site=raw.get("site") or {},
    )


def now() -> dt.datetime:
    """지금 한국 시간. 시험할 때는 BOT_NOW="2026-12-12 23:00" 으로 바꿀 수 있어요."""
    override = os.environ.get("BOT_NOW")
    if override:
        return dt.datetime.fromisoformat(override).replace(tzinfo=KST)
    return dt.datetime.now(KST)


def service_date(night: bool = False, at: dt.datetime | None = None) -> dt.date:
    """오늘 날짜. 밤 작업은 예약 실행이 늦어져 자정을 넘겨도 전날로 봐요."""
    n = at or now()
    if night and n.hour < 5:
        n -= dt.timedelta(days=1)
    return n.date()


def day_char(d: dt.date) -> str:
    return DAYS[d.weekday()]


def norm(s: str) -> str:
    """띄어쓰기·특수문자를 빼고 비교용으로 정리."""
    return re.sub(r"[\s​️·.\-_()]+", "", s or "").lower()
