"""엑셀(.xlsx)의 시트를 표 그림(PNG)으로 바꾸기. 칸 색·굵기·병합을 최대한 살려요."""
from __future__ import annotations

import datetime as dt
import html
import os
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from PIL import Image
from playwright.async_api import async_playwright

CHUNK = 1800  # 텔레그램에서 글자가 작아지지 않게 긴 그림은 이 높이로 나눠요


def _color(c) -> str | None:
    try:
        if c is not None and c.type == "rgb" and isinstance(c.rgb, str) and c.rgb not in ("00000000",):
            return "#" + c.rgb[-6:]
    except Exception:
        pass
    return None


def _value(v) -> str:
    if v is None:
        return ""
    if isinstance(v, dt.datetime):
        return v.strftime("%m/%d %H:%M") if (v.hour or v.minute) else v.strftime("%m/%d")
    if isinstance(v, dt.date):
        return v.strftime("%m/%d")
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def _bounds(ws) -> tuple[int, int]:
    max_r = max_c = 0
    for row in ws.iter_rows():
        for c in row:
            if c.value not in (None, ""):
                max_r, max_c = max(max_r, c.row), max(max_c, c.column)
    for rng in ws.merged_cells.ranges:
        if rng.min_row <= max_r and rng.min_col <= max_c:
            max_r, max_c = max(max_r, rng.max_row), max(max_c, rng.max_col)
    return max_r, max_c


def sheet_html(ws) -> str | None:
    max_r, max_c = _bounds(ws)
    if not max_r:
        return None
    span, skip = {}, set()
    for rng in ws.merged_cells.ranges:
        span[(rng.min_row, rng.min_col)] = (rng.max_row - rng.min_row + 1, rng.max_col - rng.min_col + 1)
        for r in range(rng.min_row, rng.max_row + 1):
            for c in range(rng.min_col, rng.max_col + 1):
                if (r, c) != (rng.min_row, rng.min_col):
                    skip.add((r, c))
    cols = "".join(
        f'<col style="width:{max(40, int((ws.column_dimensions[get_column_letter(c)].width or 10) * 7.5))}px">'
        for c in range(1, max_c + 1)
    )
    rows = []
    for r in range(1, max_r + 1):
        tds = []
        for c in range(1, max_c + 1):
            if (r, c) in skip:
                continue
            cell = ws.cell(r, c)
            st = []
            if cell.fill is not None and cell.fill.fill_type == "solid":
                bg = _color(cell.fill.fgColor)
                if bg:
                    st.append(f"background:{bg}")
            if cell.font is not None:
                if cell.font.bold:
                    st.append("font-weight:700")
                fg = _color(cell.font.color)
                if fg and fg.lower() != "#000000":
                    st.append(f"color:{fg}")
            al = cell.alignment.horizontal if cell.alignment is not None else None
            st.append(f"text-align:{al if al in ('left', 'center', 'right') else ('right' if isinstance(cell.value, (int, float)) else 'left')}")
            rs, cs = span.get((r, c), (1, 1))
            attrs = (f' rowspan="{rs}"' if rs > 1 else "") + (f' colspan="{cs}"' if cs > 1 else "")
            tds.append(f'<td{attrs} style="{";".join(st)}">{html.escape(_value(cell.value)).replace(chr(10), "<br>")}</td>')
        rows.append("<tr>" + "".join(tds) + "</tr>")
    return (
        f'<h1>{html.escape(ws.title)}</h1><table><colgroup>{cols}</colgroup>{"".join(rows)}</table>'
    )


PAGE = """<!doctype html><meta charset="utf-8"><style>
body{margin:0;padding:16px;background:#fff;font:15px/1.35 "Noto Sans CJK KR","Noto Sans KR","Apple SD Gothic Neo",sans-serif;color:#111;width:max-content}
h1{font-size:20px;margin:0 0 10px}
table{border-collapse:collapse;table-layout:fixed}
td{border:1px solid #9a9a9a;padding:4px 6px;vertical-align:middle;overflow-wrap:anywhere}
</style><div id="wrap">%s</div>"""


def split(path: Path, chunk: int = CHUNK) -> list[Path]:
    img = Image.open(path)
    w, h = img.size
    if h <= chunk * 1.3:
        return [path]
    out = []
    for i, top in enumerate(range(0, h, chunk), 1):
        p = path.with_name(f"{path.stem}-{i}{path.suffix}")
        img.crop((0, top, w, min(h, top + chunk))).save(p)
        out.append(p)
    return out


async def render(xlsx: Path, out_dir: Path) -> list[tuple[str, Path]]:
    wb = load_workbook(xlsx, data_only=True)
    pages = [(ws.title, sheet_html(ws)) for ws in wb.worksheets if ws.sheet_state == "visible"]
    pages = [(t, h) for t, h in pages if h]
    out: list[tuple[str, Path]] = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        page = await browser.new_page(viewport={"width": 1200, "height": 900}, device_scale_factor=2)
        for i, (title, body) in enumerate(pages, 1):
            await page.set_content(PAGE % body)
            p = out_dir / f"sheet-{i}.png"
            await page.locator("#wrap").screenshot(path=p)
            out += [(title, x) for x in split(p, CHUNK * 2)]
        await browser.close()
    return out
