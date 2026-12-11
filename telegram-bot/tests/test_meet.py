import datetime as dt

from bot import check, meet
from bot.common import load_config

SAT = dt.date(2026, 12, 12)  # 토요일

BOARD = """⚠️반드시 이룬다 광산 대학지역

[만남 기록 양식]
단계/구역/명단(상담사)/확정시간/만남목표/결과 (취소사유 및 차후 약속날짜)

➖➖➖➖➖➖➖➖➖➖

🔸 호남대

🔺목
S0/1/가나다(라마)/19시/행사인도/❤️(12.14 월)
S0/2/가나라(-)/18시반/첫만남/❌

🔺금
S1/4/나다라(마바)/17시/뇌파검사/❌(병결)

🔺토
S0/3/다라마(-)/18시/AI 챗봇 첫만남/
S0/1/라마바(사아)/18시,시내/버츄얼 좌판 첫만남/X
S0/4/마바사(-)/17시/버츄얼/대기
S1/1+3/바사아(-)/17시/행사인도/O(상담따기)
S2/2+5/사아자(-)/16시/풀이/⭕️

➖➖➖➖➖➖➖➖➖➖

🔸 연합대

🔺토
S0/1/아자차(카)/14시/첫만남/

🔺일
S0/1/자차카(타)/12시/첫만남 정보파악/"""


def test_parse_and_render_roundtrip():
    b = meet.parse_board(BOARD)
    assert [s.school for s in b.sections] == ["호남대", "연합대"]
    assert [blk.day for blk in b.sections[0].blocks] == ["목", "금", "토"]
    assert meet.render_board(b) == BOARD


def test_window_and_refresh():
    assert meet.window(SAT) == ["토", "일", "월"]
    b = meet.parse_board(BOARD)
    assert meet.needs_refresh(b, SAT)
    nb = meet.refreshed(b, SAT)
    assert not meet.needs_refresh(nb, SAT)
    text = meet.render_board(nb)
    assert "🔺목" not in text and "🔺금" not in text
    assert "S0/3/다라마(-)/18시/AI 챗봇 첫만남/" in text      # 토 내용은 그대로
    assert "S0/1/자차카(타)/12시/첫만남 정보파악/" in text      # 일 내용도 그대로
    assert text.count("🔺월") == 2                              # 새 칸
    assert text.startswith("⚠️반드시 이룬다")
    # 이미 갱신된 목록은 다시 갱신하지 않아요
    assert not meet.needs_refresh(meet.parse_board(text), SAT)


def test_results():
    yes = ["a/1/b/c/행사/❤️(12.14 월)", "a/1/b/c/d/❌", "a/1/b/c/d/X", "a/1/b/c/d/x",
           "a/1/b/c/d/O(상담따기)", "a/1/b/c/d/⭕️", "a/1/b/c/d/💔(단시비)",
           "S3/1/조(신)/17시/성경따기/O/성경따기", "a/1/b/c/d/X(미룸 → 섭외자 일정)"]
    no = ["a/1/b/c/d/", "a/1/b/c/d/대기", "S0/2/김(-)/정/시내 16시/치킨 행사인도", "a/1/b/c/d"]
    assert all(meet.has_result(x) for x in yes)
    assert not any(meet.has_result(x) for x in no)


def test_pending_today():
    items = meet.pending(meet.parse_board(BOARD), SAT)
    got = [(p.school, p.zones) for p in items]
    assert got == [("호남대", [3]), ("호남대", [4]), ("연합대", [1])]
    assert meet.zones_of("S1/1+3/x") == [1, 3] and meet.zones_of("S3/4,6/x") == [4, 6]


def test_check_template_and_circles():
    t = check.template("https://gwangsan-univ.github.io", [1, 2, 3])
    assert check.is_check_post(t)
    assert t.endswith("만남예정\n\n1\n2\n3")
    filled = t.replace("\n1\n", "\n1/⭕️⭕️⭕️⭕️\n").replace("\n2\n", "\n2/⭕️⭕️\n")
    assert check.unfinished(filled, [1, 2, 3]) == {2: 2, 3: 0}
    assert check.unfinished(None, [1, 2]) == {1: 0, 2: 0}
    assert not check.is_check_post("⭕️ 4개(티앰점검·일일보고·섭외자리스트·만남예정)가 안 된 구역")


def test_config_aliases():
    cfg = load_config()
    assert cfg.dept_for("연합대").name == "광산연합대"
    assert cfg.dept_for("광산연합대").name == "광산연합대"
    assert cfg.dept_for(" 호남대 ").name == "호남대"
