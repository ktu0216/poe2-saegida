"""🧩 빌드 추천 장비 한 줄과 1.0 거대 방패."""
import re
from pathlib import Path

from poe2_overlay import recommend as R
from poe2_overlay.items import MAIN, OFF, hand_keys, normalize_gear, parse_item

BASES = R.load_bases(Path(__file__).parent.parent / "guides" / "weapon_bases.json")


def ko(cls, *mods, rarity="희귀", name="이름\n베이스"):
    return f"아이템 종류: {cls}\n아이템 희귀도: {rarity}\n{name}\n--------\n" + "\n".join(mods) + "\n"


def line(recs, text, level=70):
    return re.sub("<[^>]+>", "", R.line_html(recs, parse_item(text), text, level, BASES)).replace("&nbsp;", "")


TOWER = ko("거대 방패", "막기 확률: 50% (augmented)", "방어도: 107 (augmented)", "카오스 저항 +17(13-17)%", rarity="고유",
           name="멸망문\n죔쇠 거대 방패")
SWORD = ko("양손 검", "물리 피해: 80-120", "초당 공격 횟수: 1.30", name="야수의 갈증\n공포 장검")


def test_tower_shield_is_off_hand():
    it = parse_item(TOWER)
    assert it.hand == "off" and it.slot == "손" and hand_keys(it, {}) == [OFF]


def test_misfiled_tower_shield_moves_to_off_hand():
    """0.2.4 까지는 '거대 방패' 칸에 따로 저장됐다. 주 손이 양손 무기면 구경만 한 방패일 수 있어 버린다."""
    mace = ko("한손 철퇴", "물리 피해: 10-20", "초당 공격 횟수: 1.30")
    assert normalize_gear({"거대 방패": TOWER, MAIN: mace}) == {MAIN: mace, OFF: TOWER}
    assert normalize_gear({"거대 방패": TOWER, MAIN: SWORD}) == {MAIN: SWORD}
    bow_off = {OFF: TOWER, MAIN: SWORD}
    assert normalize_gear(dict(bow_off)) == bow_off


def build(*slots):
    return R.from_build({"inventory_slots": list(slots)})


def slot(inv, text="", lo=1, **kw):
    return {"inventory_id": inv, "additional_text": text, "level_interval": [lo, 100], **kw}


def test_rec_line_have_and_missing():
    recs = build(slot("Boots1", "Vaal Greaves\n1. +10 to maximum Life\n2. 30% increased Movement Speed\n"
                      "3. +41% to Fire Resistance\n4. +20 to Strength\n5. +5 to Stun Threshold\n\n+ Max Life"))
    got = line(recs, ko("장화", "이동 속도 20% 증가", "모든 원소 저항 +7(6-8)%"))
    assert got == "🧩 빌드 추천 ✓ 이동 속도 · 화염 저항 ✗ 생명력 외 2개"
    assert line(recs, ko("투구", "이동 속도 20% 증가")) == ""  # 추천이 없는 부위


def test_rec_picks_stage_for_level_and_best_ring():
    recs = build(slot("Helm1", "Hood\n1. +10 to maximum Life"), slot("Helm1", "Mask\n1. +9% to Cold Resistance", lo=60),
                 slot("Ring1", "Iron Ring\n1. +10 to maximum Life"), slot("Ring2", "Ruby Ring\n1. +9% to Fire Resistance"))
    helm = ko("투구", "생명력 최대치 +12(11-19)")
    assert "✓ 생명력" in line(recs, helm, 30) and "✗ 냉기 저항" in line(recs, helm, 70)
    assert line(recs, ko("반지", "화염 저항 +20%")) == "🧩 빌드 추천 ✓ 화염 저항"


def test_rec_weapon_needs_same_type():
    recs = build(slot("Weapon1", "Withered Wand\n1. 21% increased Cast Speed"))
    assert line(recs, ko("마법봉", "시전 속도 10% 증가")) == "🧩 빌드 추천 ✓ 시전 속도"
    assert line(recs, SWORD) == ""


def test_rec_unique_name_never_marked_missing():
    """사이트 번역 이름은 게임 이름과 다를 수 있어, 안 맞아도 ✗ 로 하지 않는다."""
    recs = build(slot("Helm1", unique_name="목 죄이는 명령"))
    assert line(recs, ko("투구", rarity="고유", name="목죄이는 명령\n독사 모자")) == "🧩 빌드 추천 ✓ 추천 고유 아이템"
    assert line(recs, ko("투구", "생명력 최대치 +12")) == "🧩 빌드 추천 고유 목 죄이는 명령"


def test_maxroll_gear_rows():
    items = {"1": {"base": "Metadata/Items/Weapons/TwoHandWeapons/TwoHandSwords/FourTwoHandSword16", "rarity": "rare",
                   "stats": {"explicit": {"local_minimum_added_fire_damage": 2, "local_maximum_added_fire_damage": 9,
                                          "local_attack_speed_+%": 25, "additional_dexterity": 30}}},
             "2": {"base": "Metadata/Items/Flasks/FourFlaskLife9", "rarity": "magic"},
             "3": {"base": "Metadata/Items/Weapons/OneHandWeapons/OneHandSwords/FourOneHandSword3", "rarity": "unique",
                   "name": "Greentusk"}}
    prof = {"equipment": {"active": 0, "variants": [{"items": {"Weapon": 1, "Flask1": 2, "Weapon2": 3}}]}}
    rows = R.from_maxroll(prof, items)
    assert rows == [{"slot": "weapon", "kinds": ["add_fire", "atkspd"], "other": 1, "type": "TwoHandSwords"},
                    {"slot": "weapon", "unique": "Greentusk", "type": "OneHandSwords"}]
    assert line(R.from_meta(rows), ko("한손 검", rarity="고유", name="초록엄니\n성역 칼날")).endswith("추천 고유 아이템")


def test_labels_have_english():
    from poe2_overlay import i18n
    src = Path(i18n.__file__).read_text(encoding="utf-8")
    assert [k.label for k in R.KINDS.values() if f'"{k.label}":' not in src] == []
