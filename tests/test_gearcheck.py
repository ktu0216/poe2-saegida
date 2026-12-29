from poe2_overlay.gearcheck import SLOTS, check, res_penalty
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
    # 1.0 게임 데이터: 지역 레벨로 (액트 5 오리아스 항구 54 → −40, 고귀한 테라스 60 → −50, 액트 6 지구라트 피난처 65 → −60)
    assert res_penalty("액트 5", 54) == -40 and res_penalty("액트 5", 60) == -50 and res_penalty("액트 6", 65) == -60
    assert res_penalty("액트 2", 16) == -10 and res_penalty("액트 3", 44) == -20 and res_penalty("액트 4", 45) == -30
    assert res_penalty("액트 4", 1) == -30  # 은신처(레벨 1): 액트로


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


def test_act_boss_line():
    from pathlib import Path
    from poe2_overlay.gearcheck import ACT_BOSSES, act_boss_ahead, boss_line, compact_warn
    from poe2_overlay.guide import Guide, parse_csv
    for lang in ("ko", "en"):  # 두 가이드 모두 액트 보스 단계가 있다
        text = (Path(__file__).parents[1] / "guides" / f"default_{lang}.csv").read_text(encoding="utf-8-sig")
        steps = Guide(parse_csv(text), "t").steps
        at = {s.zone: s.index for s in steps if s.zone in ACT_BOSSES}
        assert set(at) == set(ACT_BOSSES)
        for zone, i in at.items():
            assert act_boss_ahead(steps, i, False) == zone and act_boss_ahead(steps, i - 1, False) == zone
            assert act_boss_ahead(steps, i + 1, True) != zone  # 지나가면 끝
        i = at["g3_17"]  # 마을에서는 세 단계 앞(지구라트 야영지)부터
        assert act_boss_ahead(steps, i - 3, True) == "g3_17" and act_boss_ahead(steps, i - 3, False) == ""
    assert "장비 미등록" in boss_line(None, "타바카이", 50, 53)
    part = boss_line(check({MAIN: BOW}, [], 50, "액트 4"), "타바카이", 50, 53)
    assert "칸 미등록" in part and "카오스" not in part  # 일부만 등록: 저항은 말하지 않는다
    g = check({k: RING for k, _ in SLOTS if k not in (MAIN, OFF)} | {MAIN: BOW}, [], 50, "액트 4")
    g.res.update({"화염": 75, "냉기": 80, "번개": 38, "혼돈": -20})
    line = boss_line(g, "타바카이", 50, 53)
    assert "번개 <b>38</b>" in line and "화염" not in line and "카오스 <b>-20</b>" in line
    assert "카오스 -20⚠" in compact_warn(g, True) and "카오스" not in compact_warn(g)
    g.res["번개"] = 75
    assert "원소 저항 ✓" in boss_line(g, "타바카이", 53, 53)


def test_penalty_guess_and_panel_line():
    from poe2_overlay.gearcheck import card, compact_warn, panel_line, penalty_guess
    assert penalty_guess("액트 5") and not penalty_guess("액트 4") and not penalty_guess("막간 2")
    assert res_penalty("액트 5") == -40  # 1.0 새 액트: 공식으로 추정 (카드에 '추정')
    g = check({MAIN: BOW}, [], 60, "액트 5")
    assert "(추정)" in card(g, "액트 5")[0]
    line = panel_line(g)  # 1/9 칸만 등록: 저항 합계가 일부라 등록 진행만 (칸이 많으면 이름은 생략)
    assert "1/9" in line and "저항 부족" not in line and "남은 칸" not in line
    assert compact_warn(g) == ""  # 미등록 칸이 있으면 보스 앞 경고도 하지 않는다
    full = {k: RING for k, _ in SLOTS if k not in (MAIN, OFF)} | {MAIN: BOW}
    g = check(full, [], 60, "액트 2")
    line = panel_line(g)
    assert "저항 부족" in line and "등록" not in line and "⚠" in compact_warn(g)
