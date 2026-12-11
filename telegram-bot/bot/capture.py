"""광산대학 사이트에 로그인해서 지역 화면 캡처 / 만남분석 엑셀 받기."""
from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path

from playwright.async_api import Frame, Page, async_playwright

from .common import Config

log = logging.getLogger("bot")
OUT = Path("debug")
MAX_HEIGHT = 6000


class SiteError(RuntimeError):
    pass


async def _frames_with(page: Page, selector: str, timeout: float = 60):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        for f in page.frames:
            try:
                if await f.locator(selector).first.is_visible():
                    return f
            except Exception:
                pass
        await asyncio.sleep(1)
    raise SiteError(f"화면에서 '{selector}' 를 못 찾았어요")


async def click_text(page: Page, text: str, timeout: float = 45, exact: bool = False) -> Frame:
    """모든 화면 칸(iframe 포함)에서 글자가 보이는 첫 요소를 눌러요."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        for f in page.frames:
            try:
                loc = f.get_by_text(text, exact=exact)
                for i in range(await loc.count()):
                    item = loc.nth(i)
                    if await item.is_visible():
                        await item.click()
                        return f
            except Exception:
                pass
        await asyncio.sleep(1)
    raise SiteError(f"'{text}' 버튼을 못 찾았어요")


async def _settle(frame: Frame, seconds: float):
    await asyncio.sleep(seconds)
    for _ in range(20):  # '불러오는 중' 글자가 사라질 때까지 최대 20초 더
        try:
            if not await frame.get_by_text("불러오는").first.is_visible():
                return
        except Exception:
            return
        await asyncio.sleep(1)


class Site:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.s = cfg.site
        OUT.mkdir(exist_ok=True)

    async def __aenter__(self):
        self._pw = await async_playwright().start()
        self.browser = await self._pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        self.ctx = await self.browser.new_context(
            viewport={"width": 1280, "height": 1000}, accept_downloads=True, locale="ko-KR",
            timezone_id="Asia/Seoul",
        )
        self.page = await self.ctx.new_page()
        return self

    async def __aexit__(self, *exc):
        if exc[0] is not None:
            try:
                await self.page.screenshot(path=OUT / "error.png", full_page=True)
            except Exception:
                pass
        await self.browser.close()
        await self._pw.stop()

    async def login_and_open_region(self) -> Frame:
        uid, pw = os.environ.get("SITE_ID"), os.environ.get("SITE_PW")
        if not uid or not pw:
            raise SiteError("SITE_ID / SITE_PW 비밀값이 없어요")
        await self.page.goto(self.cfg.site_url, wait_until="domcontentloaded")
        f = await _frames_with(self.page, "input[type=password]")
        await f.locator(
            "input:not([type=password]):not([type=hidden]):not([type=checkbox]):not([type=radio])"
        ).first.fill(uid)
        await f.locator("input[type=password]").first.fill(pw)
        btn = f.get_by_role("button", name="로그인")
        if await btn.count():
            await btn.first.click()
        else:
            await f.locator("input[type=password]").first.press("Enter")
        await asyncio.sleep(4)
        await self.page.screenshot(path=OUT / "after-login.png")
        region = await click_text(self.page, self.s.get("region_button", "지역"), exact=True)
        await _settle(region, self.s.get("wait_seconds", 6))
        return region

    async def _frame_of(self, text: str) -> Frame:
        return await click_text(self.page, text, exact=True)

    async def shot_tab(self, tab: str, path: Path) -> Path:
        frame = await self._frame_of(tab)
        await _settle(frame, self.s.get("wait_seconds", 6))
        h = await frame.evaluate("document.documentElement.scrollHeight")
        await self.page.set_viewport_size({"width": 1280, "height": min(MAX_HEIGHT, max(1000, int(h) + 120))})
        await asyncio.sleep(1.5)
        await frame.locator("body").screenshot(path=path)
        await self.page.set_viewport_size({"width": 1280, "height": 1000})
        return path

    async def download_excel(self) -> Path:
        await self._frame_of(self.s.get("excel_tab", "만남 예정"))
        await asyncio.sleep(self.s.get("wait_seconds", 6))
        async with self.page.expect_download(timeout=90_000) as info:
            await click_text(self.page, self.s.get("excel_button", "만남분석"))
        dl = await info.value
        path = OUT / (dl.suggested_filename or "만남분석.xlsx")
        await dl.save_as(path)
        return path
