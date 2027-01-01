"""무기 세트 2~3개, 장비 점검 카드의 아이템 보기·등록 해제."""
import re
import types
from unittest import mock

import pytest

from poe2_overlay import app as A
from poe2_overlay import weaponsets as ws
from poe2_overlay.gearcheck import card, check, detail_html, item_lines, short_name
from poe2_overlay.items import MAIN, OFF, normalize_gear, parse_item
from poe2_overlay.tracker import Character

NODE = "AscendancyDuelist1ThreeWeaponSetsNode_"


def item(cls, name, *mods, weapon=True, rarity="희귀"):
    dmg = "물리 피해: 10-20\n초당 공격 횟수: 1.50\n--------\n" if weapon else ""
    return (f"아이템 종류: {cls}\n아이템 희귀도: {rarity}\n{name}\n베이스 {name}\n--------\n{dmg}"
            "아이템 레벨: 60\n--------\n" + "\n".join(mods or ("정확도 +10",)) + "\n")


GREAT = item("양손 검", "공포 장검")
TUSK = item("한손 검", "초록엄니")
SICKLE = item("한손 도끼", "극락 낫검")
TALISMAN = item("부적", "아모르")
TOWER = item("거대 방패", "멸망문", "카오스 저항 +17(13-17)%", weapon=False, rarity="고유")
HELM = item("투구", "투구", "화염 저항 +30%", weapon=False)


class Ctl:
    """Controller 의 장비 등록 부분만 떼어 실제 코드로 돌린다."""

    def __init__(self, gear=None, nodes=(), zone="G1_1"):
        self.c = Character("시험", level=70, gear=dict(gear or {}), ascendancy=list(nodes), zone=zone)
        s = self.s = mock.MagicMock()
        s.tracker.snapshot.return_value = types.SimpleNamespace(character=self.c, step=types.SimpleNamespace(act="엔드게임"),
                                                                new_act="")
        s.last_item_text, s._last_copy_at, s.prev_copied, s.compare_target = "", 0.0, {}, ""
        s._equip_undo, s._equip_seen, s._gear_pick, s._gear_undo, s._compare_set = ("", ""), ("", 0.0), "", ("", "", "", 1), 0
        s._gear_cache, s.lang, s.gear_card = (None, None), "ko", None
        s._rec_line.return_value = ""
        for n in ("set_equipped", "on_gear_link", "gear_check_card", "_gear_state"):
            setattr(s, n, types.MethodType(getattr(A.Controller, n), s))
        for n in ("_worn", "_weapon", "_gear_act"):
            setattr(s, n, getattr(A.Controller, n))
        s._show_item = lambda h, col: setattr(self, "msg", re.sub("<[^>]+>", " ", h))

    def copy(self, text, times=1):
        s = self.s
        s.app.clipboard().text.return_value = text
        with mock.patch.object(A, "foreground_pid", return_value=1), mock.patch.object(A, "game_pids", return_value={1}):
            s._last_copy_at = 0.0
            for i in range(times):
                if i:
                    s._last_copy_at = A.time.monotonic() - 0.5
                A.Controller.on_clipboard(s)
        return self.msg

    def hands(self):
        return {k: short(v) for k, v in self.c.gear.items() if ws.split_key(k)[1]}


def short(text):
    return parse_item(text).name.split(" / ")[0]


def test_three_sets_like_the_user():
    """공포 장검 / 초록엄니 + 극락 낫검 / 아모르 — 두 번 복사만으로 세트 세 개에 들어간다."""
    k = Ctl(nodes=[NODE])
    for it in (GREAT, TUSK, SICKLE, TALISMAN):
        k.copy(it, 2)
    assert k.hands() == {MAIN: "공포 장검", MAIN + "@2": "초록엄니", OFF + "@2": "극락 낫검", MAIN + "@3": "아모르"}
    assert "3세트 주 손" in k.msg


def test_two_sets_without_node_replaces_active():
    k = Ctl({MAIN: GREAT, MAIN + "@2": TUSK, OFF + "@2": SICKLE})
    k.copy(TALISMAN, 2)
    assert k.hands() == {MAIN: "아모르", MAIN + "@2": "초록엄니", OFF + "@2": "극락 낫검"}
    assert ws.set_count([], {}) == 2 and ws.set_count([NODE], {}) == 3 and ws.set_count([], {MAIN + "@3": GREAT}) == 3


def test_same_class_replaces_in_its_set():
    k = Ctl({MAIN: GREAT, MAIN + "@2": TUSK, OFF + "@2": SICKLE})
    new = TUSK.replace("초록엄니", "새 검").replace("10-20", "30-40")
    assert "2세트 주 손 대비" in k.copy(new)
    k.copy(new, 2)
    assert k.hands() == {MAIN: "공포 장검", MAIN + "@2": "새 검", OFF + "@2": "극락 낫검"}


def test_empty_first_set_is_filled_before_same_class_elsewhere():
    """1세트 곤봉 → 양손 철퇴가 2세트로 → 곤봉을 해제한 뒤에도 양손 철퇴가 계속 2세트로만 갔다 (2027-01-01)."""
    maul = item("양손 철퇴", "벌채목")
    k = Ctl({MAIN + "@2": maul})
    assert "2세트 주 손" in (msg := k.copy(maul, 2)) and "장비 점검에서 옮기기" in msg  # 같은 아이템은 옮기는 방법을 알린다
    k.copy(maul.replace("벌채목", "대형 망치"), 2)
    assert k.hands() == {MAIN: "대형 망치", MAIN + "@2": "벌채목"}
    k = Ctl({MAIN + "@2": TUSK})
    k.copy(TOWER, 2)  # 방패는 짝이 되는 한 손 무기 옆으로
    assert k.hands() == {MAIN + "@2": "초록엄니", OFF + "@2": "멸망문"}


def test_single_copy_never_saves_hands():
    """멸망문 사례: 사냥터에서 구경만 한 방패가 장착으로 저장되면 안 된다. 방어구는 예전처럼 저장."""
    k = Ctl({MAIN: GREAT})
    k.copy(TOWER)
    k.copy(HELM)
    assert k.c.gear == {MAIN: GREAT, "투구": HELM}


def test_recopying_two_hander_does_not_move_it():
    k = Ctl({MAIN: GREAT})
    assert "이미 등록됨" in k.copy(GREAT, 2) and k.c.gear == {MAIN: GREAT}
    k.copy(GREAT, 2)  # 곧바로 한 번 더 = 거인의 피: 다른 손으로
    assert k.c.gear == {OFF: GREAT}


def test_card_remove_undo_and_set_select():
    k = Ctl({MAIN: GREAT, OFF: TOWER, MAIN + "@2": TUSK, "투구": HELM})
    s = k.s
    s.gear_card = s.gear_check_card()
    assert "카오스 <b>17</b>" in s.gear_card[1]
    A.Controller.on_price_link(s, f"tip:g:item:{OFF}|<b>x</b>")  # 누르면 펼침
    assert s._gear_pick == OFF and f"g:del:{OFF}" in s.gear_card[1]
    s.on_gear_link(f"g:del:{OFF}")
    assert OFF not in k.c.gear and "g:undo" in s.gear_card[1] and "카오스 <b>0</b>" in s.gear_card[1]
    s.on_gear_link("g:undo")
    assert k.c.gear[OFF] == TOWER and "g:undo" not in s.gear_card[1]
    s.on_gear_link("g:set:2")
    assert k.c.gear_set == 2 and "카오스 <b>0</b>" in s.gear_card[1]
    s.on_gear_link(f"g:del:{MAIN}@2")  # 고른 세트가 비면 1세트로
    assert k.c.gear_set == 1


def test_undo_does_not_overwrite_new_item():
    k = Ctl({MAIN: GREAT, "투구": HELM})
    k.s.gear_card = k.s.gear_check_card()
    k.s.on_gear_link("g:del:투구")
    new = HELM.replace("+30%", "+40%")
    k.copy(new, 2)
    k.s.on_gear_link("g:undo")
    assert k.c.gear["투구"] == new


@pytest.mark.parametrize("gear,key,n,want", [
    ({MAIN: GREAT, MAIN + "@2": TUSK, MAIN + "@3": SICKLE}, MAIN + "@3", 2, {MAIN: GREAT, MAIN + "@2": TUSK, OFF + "@2": SICKLE}),
    ({MAIN: GREAT}, MAIN, 2, {MAIN + "@2": GREAT}),
    ({MAIN: GREAT, MAIN + "@2": TUSK, OFF + "@2": SICKLE}, MAIN, 2, {MAIN + "@2": GREAT, MAIN: TUSK, OFF: SICKLE}),  # 통째로 바꿈
    ({MAIN: TUSK, OFF: SICKLE}, MAIN, 2, {MAIN + "@2": TUSK, MAIN: SICKLE}),
    ({MAIN: TUSK, OFF: TOWER}, OFF, 2, {MAIN: TUSK, OFF + "@2": TOWER}),
])
def test_move(gear, key, n, want):
    g = dict(gear)
    new = ws.move(g, key, n)
    assert g == want and g[new] == gear[key]


def test_sets_survive_save_and_load():
    g = {MAIN: GREAT, MAIN + "@2": TUSK, OFF + "@2": SICKLE, MAIN + "@3": TALISMAN, "투구": HELM}
    assert normalize_gear(g) == g
    assert Character.from_dict(Character("a", gear=g, gear_set=3).to_dict()).gear_set == 3


def test_card_sets_rows():
    strip = lambda h: re.sub("<[^>]+>", "", h).replace("&nbsp;", " ")
    body = strip(card(check({MAIN: GREAT}, [], 60, "액트 2"), "액트 2", count=3)[1])
    assert "[1세트]" in body and "2세트" in body and "3세트" not in body  # 빈 3세트는 보이지 않고
    assert "보조 손 미등록" not in body and "주 손 미등록" not in body
    g = check({MAIN: GREAT}, [], 60, "액트 2", active=1)
    assert MAIN not in g.missing and OFF not in g.missing  # 빈 2세트도 미등록이 아니다


def test_item_view_drops_noise():
    text = ("아이템 종류: 거대 방패\n아이템 희귀도: 고유\n멸망문\n죔쇠 거대 방패\n--------\n막기 확률: 50% (augmented)\n"
            "방어도: 107 (augmented)\n--------\n요구 사항: 레벨 12, 19 힘\n--------\n홈: S S\n--------\n아이템 레벨: 67\n--------\n"
            "스킬 부여: 방패 올리기\n--------\n{ 고유 속성 부여 — 카오스, 저항 }\n카오스 저항 +17(13-17)%\n{ 고유 속성 부여 }\n"
            "막아낼 시 적 마무리 타격 — 변경이 불가능한 값\n--------\n레이클라스트로 어서 오십시오.\n")
    assert item_lines(text) == (["막기 확률: 50%", "방어도: 107"],
                                ["스킬 부여: 방패 올리기", "카오스 저항 +17%", "막아낼 시 적 마무리 타격"])
    assert "멸망문" in detail_html(text) and "레이클라스트" not in detail_html(text) and short_name(text) == "멸망문"
