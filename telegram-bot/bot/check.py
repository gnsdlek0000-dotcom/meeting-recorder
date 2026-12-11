"""창출점검표: 양식 만들기, ⭕️ 4개 안 된 구역 찾기 (순수 계산)."""
from __future__ import annotations

import re

from .common import norm

CHECK_COLUMNS = "구역/티앰점검/일일보고/섭외자리스트/만남예정"
NEEDED = 4
_LINE = re.compile(r"^\s*(\d+)\s*(?:구역)?\s*(.*)$")


def template(site_url: str, zones: list[int]) -> str:
    rows = "\n".join(str(z) for z in sorted(zones))
    return f"💜사이트 갱신 ⭕️\n\n{site_url}\n\n{CHECK_COLUMNS}\n\n{rows}"


def is_check_post(text: str | None) -> bool:
    """점검표인지: '구역/티앰점검/...' 머리줄이 있어야 해요 (봇의 태그 메시지는 제외돼요)."""
    t = norm(text or "")
    return "구역/티앰점검" in t and "섭외자리스트" in t


def circles(text: str) -> dict[int, int]:
    """구역 번호 -> ⭕ 개수."""
    out: dict[int, int] = {}
    for line in (text or "").splitlines():
        m = _LINE.match(line)
        if m:
            z = int(m.group(1))
            out[z] = max(out.get(z, 0), line.count("⭕"))
    return out


def unfinished(text: str | None, zones: list[int]) -> dict[int, int]:
    """⭕ 가 4개 미만인 구역 -> 현재 개수. 점검표가 없으면 모든 구역."""
    got = circles(text or "")
    return {z: got.get(z, 0) for z in sorted(zones) if got.get(z, 0) < NEEDED}
