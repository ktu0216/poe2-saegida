from poe2_overlay.gearcheck import check, res_penalty
from poe2_overlay.items import MAIN, OFF
from test_items import BOOTS_EQUIPPED_KO, RING

BOW = """아이템 종류: 활
아이템 희귀도: 고유
슬리버텅
맹신자 활
--------
물리 피해: 78-113
초당 공격 횟수: 1.20
--------
요구 사항: 레벨 39, 70 민첩
--------
"""


def test_penalty_by_act_and_interlude_level():
    assert res_penalty("액트 1") == 0 and res_penalty("액트 4") == -30
    assert res_penalty("막간 1", 55) == -40 and res_penalty("막간 3", 62) == -50 and res_penalty("막간 2", 66) == -60
    assert res_penalty("엔드게임") == -60


def test_check_sums_gear_rewards_and_penalty():
    gear = {MAIN: BOW, "장화": BOOTS_EQUIPPED_KO, "반지": RING}
    g = check(gear, ["화염 저항 +10%", "생명력 최대치 +20"], 52, "액트 4")
    assert g.res["화염"] == 7 + 10 - 30 and g.res["냉기"] == -30 and g.res["혼돈"] == 0
    assert g.life == 20 and g.move_speed == 20
    states = {k: st for k, _, st, _ in g.states}
    assert states[MAIN] == "ok" and states[OFF] == "none"  # 활(양손)만 들면 보조 손은 필요 없음
    assert states["투구"] == "miss" and "투구" in g.missing
    assert g.weapon == (39, 52, g.weapon[2])  # 요구 39, Lv 52 → 13레벨 차이 = 교체 시기
    assert any("화염" in els for _, els, _ in g.tips) and len(g.tips) <= 3


def test_card_renders_icons_and_tips():
    from poe2_overlay.gearcheck import card
    g = check({MAIN: BOW}, [], 41, "액트 4")
    head, body, color, tools = card(g, "액트 4")
    assert "🛡" in head and "-30" in head and 'href="tip:' in body and tools[0][1] == "x:gear"


def test_silhouette_icons_render(tmp_path):
    from PySide6.QtGui import QGuiApplication
    from poe2_overlay.gearcheck import ICON_FILE, card, icon_png
    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841
    for key in ICON_FILE:
        assert icon_png(tmp_path, key, False) and icon_png(tmp_path, key, True)
    g = check({MAIN: BOW}, [], 41, "액트 4")
    _, body, _, _ = card(g, "액트 4", icons=lambda k, m: icon_png(tmp_path, k, m))
    assert body.count("<img ") == 9  # 보조 손은 양손 활이라 필요 없음(–)
