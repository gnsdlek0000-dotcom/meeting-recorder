"""실행: python run.py <작업> [--dry-run]

작업
  morning   10:00  만남 기록 3일치 갱신 + 창출점검표 올리기
  check22   22:00  창출점검 태그
  night23   23:00  만남 결과 미입력 태그 + 창출점검 마지막 태그
  excel     02:00  만남분석 엑셀 캡처 → 나의 저장한 메시지
  weekly    일 09:00  지역 화면 캡처 → 나의 저장한 메시지
  setup     설정 점검 결과를 나의 저장한 메시지로 보내요
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
import traceback

from bot import jobs
from bot.common import load_config
from bot.tg import connect

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("bot")

PLAN = {
    "morning": [jobs.meet_refresh, jobs.check_post],
    "check22": [lambda c: jobs.check_tag(c, final=False)],
    "night23": [jobs.meet_tag, lambda c: jobs.check_tag(c, final=True)],
    "excel": [jobs.excel_capture],
    "weekly": [jobs.weekly_capture],
    "setup": [jobs.setup_check],
}


def run_url() -> str:
    e = os.environ
    if e.get("GITHUB_RUN_ID"):
        return f"{e['GITHUB_SERVER_URL']}/{e['GITHUB_REPOSITORY']}/actions/runs/{e['GITHUB_RUN_ID']}"
    return ""


async def main(job: str, dry: bool) -> int:
    cfg = load_config()
    client = await connect()
    ctx = jobs.Ctx(cfg, client, dry)
    failed = []
    try:
        for step in PLAN[job]:
            try:
                await step(ctx)
            except Exception as e:  # 한 단계가 실패해도 다음 단계는 해요
                log.error("실패: %s", traceback.format_exc())
                failed.append(f"{type(e).__name__}: {e}")
        if failed or ctx.notes:
            msg = [f"⚠️ 자동 알림 [{job}]" + (" 실패" if failed else " 확인 필요")]
            msg += [f"• {f}" for f in failed] + [f"• {n}" for n in dict.fromkeys(ctx.notes)]
            if run_url():
                msg.append(f"\n기록: {run_url()}")
            await client.send_message("me", "\n".join(msg), link_preview=False)
            if os.path.exists("debug/error.png"):
                await client.send_file("me", "debug/error.png", caption=f"[{job}] 실패할 때 화면")
    finally:
        await client.disconnect()
    return 1 if failed else 0


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1 or args[0] not in PLAN:
        print(__doc__)
        sys.exit(2)
    dry = "--dry-run" in sys.argv or os.environ.get("DRY_RUN", "").lower() in ("1", "true")
    sys.exit(asyncio.run(main(args[0], dry)))
