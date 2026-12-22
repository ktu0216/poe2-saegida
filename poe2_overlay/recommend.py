"""🧩 빌드 추천 장비: 빌드 파일(.build)의 부위별 추천과 Ctrl+C 한 아이템을 맞춰 본다.

출처 두 가지를 같은 모양(Rec)으로 읽는다.
- .build 의 inventory_slots: additional_text 의 번호 붙은 옵션 줄("1. +140 to maximum Life"), 고유는 unique_name.
- 빌드 목록 정보(saegida_builds.json)의 "gear": {구간 이름 또는 "*": [{slot, lo, unique, kinds, other}]}
  (Maxroll 로 등록한 빌드, 직접 적은 빌드).
파일의 수치는 제작자의 예시 장비 값이라 합격선으로 쓰지 않고, 옵션이 있는지만 본다.
알아보지 못한 옵션과 딸려 온 옵션(FILLER)은 ✗ 로 하지 않고 '외 N개'로만 알린다."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .i18n import t
from .items import Item, _ROLL

ELEM = {"fire": ("화염", "Fire"), "cold": ("냉기", "Cold"), "lightning": ("번개", "Lightning")}
DMG = ELEM | {"phys": ("물리", "Physical"), "chaos": ("카오스", "Chaos")}
LEVELS = {"Melee": "근접", "Projectile": "투사체", "Minion": "소환수", "Spell": "주문", "Attack": "공격", "Trap": "덫",
          "Chaos Spell": "카오스 주문", "Fire Spell": "화염 주문", "Cold Spell": "냉기 주문",
          "Lightning Spell": "번개 주문", "Physical Spell": "물리 주문"}


@dataclass
class Rec:
    slot: str  # helm/body/gloves/boots/belt/amulet/ring/weapon/offhand
    lo: int = 1
    unique: str = ""
    kinds: list[str] = field(default_factory=list)
    other: int = 0  # 알아보지 못한 추천 옵션 수
    type: str = ""  # 손에 드는 장비 종류 (Wands, Shields …), 모르면 ""


@dataclass
class Kind:
    label: str
    rec: Optional[re.Pattern]  # 빌드 파일의 영어 추천 줄
    has: Callable[[Item, list[str]], bool]


def _line(pat: str) -> Callable[[Item, list[str]], bool]:
    rx = re.compile(pat)
    return lambda it, lines: any(rx.search(ln) for ln in lines)


def _kinds() -> dict[str, Kind]:
    n = r"[\d.]+"
    rec = lambda p: re.compile("^" + p.replace("#", n) + "$", re.I)
    k: dict[str, Kind] = {
        "life": Kind("생명력", rec(r"\+# to maximum Life"), lambda it, _: it.life > 0)}
    for e, (ko, en) in ELEM.items():
        k["res_" + e] = Kind(f"{ko} 저항", rec(rf"\+#% to {en} Resistance"),
                             lambda it, _, ko=ko: it.res.get(ko, 0) + it.res.get("모든 원소", 0) > 0)
    k["res_chaos"] = Kind("카오스 저항", rec(r"\+#% to Chaos Resistance"), lambda it, _: it.res.get("혼돈", 0) > 0)
    k["res_all"] = Kind("모든 원소 저항", rec(r"\+#% to all Elemental Resistances"),
                        lambda it, _: it.res.get("모든 원소", 0) > 0 or all(it.res.get(ko, 0) for ko, _e in ELEM.values()))
    k["res_any"] = Kind("저항", None, lambda it, _: it.res_total > 0)  # 직접 적은 조건용
    k["move"] = Kind("이동 속도", rec(r"#% increased Movement Speed"), lambda it, _: it.move_speed > 0)
    k["atkspd"] = Kind("공격 속도", rec(r"#% increased Attack Speed"), _line(rf"^공격 속도 {n}% 증가|^{n}% increased Attack Speed"))
    k["cast"] = Kind("시전 속도", rec(r"#% increased Cast Speed"), lambda it, _: it.cast_speed > 0)
    k["spirit"] = Kind("정신력", rec(r"(?:\+# to|#% increased) Spirit"), lambda it, _: it.spirit > 0)
    for key, ko, en in (("str", "힘", "Strength"), ("dex", "민첩", "Dexterity"), ("int", "지능", "Intelligence")):
        k[key] = Kind(ko, rec(rf"\+# to {en}"), _line(rf"^(?:{ko}|모든 능력치) \+\d|^\+\d+ to (?:{en}|all Attributes)"))
    k["attr"] = Kind("모든 능력치", rec(r"\+# to all Attributes"), _line(r"^모든 능력치 \+\d|^\+\d+ to all Attributes"))
    k["mana"] = Kind("마나", rec(r"\+# to maximum Mana"), _line(r"^마나 최대치 \+\d|^\+\d+ to maximum Mana"))
    for e, (ko, en) in DMG.items():
        k["add_" + e] = Kind(f"{ko} 피해 추가", rec(rf"Adds # to # {en} Damage(?: to Attacks)?"),
                             _line(rf"^(?:공격 시 )?{ko} 피해 \d+~\d+ 추가|^Adds \d+ to \d+ {en} [Dd]amage"))
        k["inc_" + e] = Kind(f"{ko} 피해 증가", rec(rf"#% increased {en} Damage"),
                             _line(rf"^{ko} 피해 {n}% 증가|^{n}% increased {en} Damage"))
    k["inc_spell"] = Kind("주문 피해 증가", rec(r"#% increased Spell Damage"), lambda it, _: it.inc_damage.get("주문", 0) > 0)
    k["fire_any"] = Kind("화염 피해", None,
                         lambda it, ls: k["add_fire"].has(it, ls) or k["inc_fire"].has(it, ls))
    for en, ko in LEVELS.items():
        k["lv_" + en] = Kind(f"{ko} 스킬 레벨", rec(rf"\+# to Level of all {en} Skills"),
                             lambda it, _, en=en, ko=ko: it.skill_levels.get(ko, 0) + it.skill_levels.get(en, 0) > 0)
    defence = r"(?:#% increased|\+# to) (?:maximum |Global )?(?:\w+(?: Rating)?(?:, | and ))*"
    k["armour"] = Kind("방어도", rec(defence + r"Armour(?:(?:, | and )[\w ]+)?"), lambda it, _: it.armour > 0)
    k["evasion"] = Kind("회피", rec(defence + r"Evasion(?: Rating)?(?:(?:, | and )[\w ]+)?"), lambda it, _: it.evasion > 0)
    es = _line(rf"에너지 보호막(?: 최대치)? {n}% 증가|increased maximum Energy Shield")
    k["es"] = Kind("에너지 보호막", rec(defence + r"Energy Shield"), lambda it, ls: it.energy_shield > 0 or es(it, ls))
    k["acc"] = Kind("정확도", rec(r"\+# to Accuracy Rating"), _line(r"^정확도 \+\d|^\+\d+ to Accuracy Rating"))
    k["crit"] = Kind("치명타 확률", rec(r"\+#% to Critical Hit Chance"), _line(r"^치명타 확률 \+|% to Critical Hit Chance"))
    k["critdmg"] = Kind("치명타 피해", rec(r"(?:\+#% to|#% increased) Critical Damage Bonus"),
                        _line(r"^치명타 피해 보너스|Critical Damage Bonus"))
    k["rarity"] = Kind("아이템 희귀도", rec(r"#% increased Rarity of Items found"),
                       _line(r"^발견하는 아이템 희귀도|increased Rarity of Items found"))
    return k


KINDS = _kinds()


def kinds_of(line: str) -> list[str]:
    """추천 옵션 한 줄 → 종류들 ('30% increased Evasion and Energy Shield' → 회피, 에너지 보호막)."""
    return [key for key, k in KINDS.items() if k.rec and k.rec.match(line.strip())]


_SLOTS = (("helm", "helm"), ("bodyarmour", "body"), ("gloves", "gloves"), ("boots", "boots"), ("belt", "belt"),
          ("amulet", "amulet"), ("ring", "ring"), ("weapon", "weapon"), ("offhand", "offhand"))


def slot_of(inventory_id: str) -> str:
    """'Ring2' → 'ring'. 플라스크·호신부 등은 ''."""
    i = inventory_id.lower()
    return next((v for k, v in _SLOTS if i.startswith(k)), "")


# 예시 장비에 딸려 온 옵션 (요구 능력치·마나 등): ✗ 로 보이면 꼭 챙겨야 하는 것처럼 읽혀서 '외 N개'로만 센다
FILLER = {"str", "dex", "int", "attr", "mana", "acc", "rarity"}


def _add(rec: Rec, kinds: list[str]) -> None:
    kinds = [k for k in kinds if k not in FILLER]
    if not kinds:
        rec.other += 1
    rec.kinds += [x for x in kinds if x not in rec.kinds]


def from_build(d: dict) -> list[Rec]:
    """.build 의 inventory_slots → 추천 목록. type 에는 베이스 이름을 그대로 둔다 (resolve 가 종류로 바꾼다)."""
    out = []
    for s in d.get("inventory_slots") or []:
        slot = slot_of(s.get("inventory_id", "")) if isinstance(s, dict) else ""
        if not slot:
            continue
        rec = Rec(slot, int((s.get("level_interval") or [1])[0]), s.get("unique_name") or "")
        lines = [ln.strip() for ln in (s.get("additional_text") or "").split("\n")]
        if lines and not re.match(r"\d+\. ", lines[0]):
            rec.type = lines[0]
        for ln in lines:
            if m := re.match(r"\d+\. (.+)", ln):
                _add(rec, kinds_of(m[1]))
        if rec.unique or rec.kinds:
            out.append(rec)
    return out


def from_meta(rows: list) -> list[Rec]:
    return [Rec(r["slot"], int(r.get("lo", 1)), r.get("unique", ""), [k for k in r.get("kinds", []) if k in KINDS],
                int(r.get("other", 0)), r.get("type", ""))
            for r in rows if isinstance(r, dict) and r.get("slot")]


# ---------------------------------------------------------------- Maxroll 장비 (옵션이 게임 내부 stat 이름)
_STAT = [(re.compile("^" + p + "$"), ks) for p, ks in (
    (r"base_maximum_life", ["life"]),
    (r"base_(fire|cold|lightning|chaos)_damage_resistance_%", ["res_{0}"]),
    (r"(fire|cold|lightning)_and_chaos_damage_resistance_%", ["res_{0}", "res_chaos"]),
    (r"base_resist_all_elements_%", ["res_all"]),
    (r"base_movement_velocity_\+%", ["move"]),
    (r"(?:local_)?attack_speed_\+%", ["atkspd"]),
    (r"base_cast_speed_\+%", ["cast"]),
    (r"base_spirit_from_equipment", ["spirit"]),
    (r"additional_strength", ["str"]), (r"additional_dexterity", ["dex"]), (r"additional_intelligence", ["int"]),
    (r"additional_strength_and_dexterity", ["str", "dex"]),
    (r"base_maximum_mana", ["mana"]),
    (r"(?:local|attack)_minimum_added_(fire|cold|lightning|chaos)_damage", ["add_{0}"]),
    (r"(?:local|attack)_minimum_added_physical_damage", ["add_phys"]),
    (r"local_physical_damage_\+%", ["inc_phys"]),
    (r"(fire|cold|lightning|chaos|spell)_damage_\+%", ["inc_{0}"]),
    (r"melee_skill_gem_level_\+", ["lv_Melee"]), (r"attack_skill_gem_level_\+", ["lv_Attack"]),
    (r"projectile_skill_gem_level_\+", ["lv_Projectile"]), (r"minion_skill_gem_level_\+", ["lv_Minion"]),
    (r"spell_skill_gem_level_\+", ["lv_Spell"]),
    (r"(?:local_)?(?:base_)?physical_damage_reduction_rating(?:_\+%)?", ["armour"]),
    (r"(?:local_)?(?:base_)?evasion_rating(?:_\+%)?", ["evasion"]),
    (r"(?:local_|base_)?(?:maximum_)?energy_shield(?:_\+%)?", ["es"]),
    (r"local_armour_and_evasion_\+%", ["armour", "evasion"]),
    (r"(?:local_)?accuracy_rating", ["acc"]),
    (r"local_critical_strike_chance(?:_\+%)?", ["crit"]), (r"local_critical_strike_multiplier_\+", ["critdmg"]),
    (r"base_item_found_rarity_\+%", ["rarity"]),
)]


def _stat_kinds(stat: str) -> list[str]:
    for rx, ks in _STAT:
        if m := rx.match(stat):
            return [k.format(*m.groups()) for k in ks]
    return []


def base_type(base_id: str) -> str:
    """게임 베이스 ID → 손 장비 종류: '…/TwoHandSwords/FourTwoHandSword16' → 'TwoHandSwords'."""
    p = base_id.split("/")
    if len(p) < 3:
        return ""
    if p[-2] == "Staves" and "Quarterstaff" in p[-1]:
        return "Quarterstaves"
    return {"OneHandSpears": "Spears", "Talisman": "Talismans"}.get(p[-2], p[-2])


def from_maxroll(profile: dict, items: dict) -> list[dict]:
    """Maxroll 프로필의 장비 → 빌드 목록 정보에 저장할 추천 줄 (from_meta 형식)."""
    eq = profile.get("equipment") or {}
    vs = eq.get("variants") or []
    if not vs:
        return []
    out = []
    for inv, ref in (vs[min(int(eq.get("active") or 0), len(vs) - 1)].get("items") or {}).items():
        slot, it = slot_of(inv), items.get(str(ref))
        if not slot or not isinstance(it, dict):
            continue
        rec = Rec(slot)
        if it.get("rarity") == "unique":
            rec.unique = it.get("name", "")
        else:
            for stat in (it.get("stats") or {}).get("explicit") or {}:
                if "_maximum_added_" not in stat:  # 최소·최대 한 쌍은 한 옵션
                    _add(rec, _stat_kinds(stat))
        row = {"slot": slot}
        if rec.unique:
            row["unique"] = rec.unique
        if rec.kinds:
            row["kinds"] = rec.kinds
        if rec.other:
            row["other"] = rec.other
        if slot in ("weapon", "offhand"):
            row["type"] = base_type(it.get("base", ""))
        if rec.unique or rec.kinds:
            out.append(row)
    return out


# ---------------------------------------------------------------- 아이템과 맞춰 보기
_ITEM_SLOT = {"투구": "helm", "갑옷": "body", "장갑": "gloves", "장화": "boots", "허리띠": "belt", "목걸이": "amulet",
              "반지": "ring"}
_CLASS_TYPE = {
    "클로": "Claws", "단검": "Daggers", "마법봉": "Wands", "한손 검": "OneHandSwords", "한손 도끼": "OneHandAxes",
    "한손 철퇴": "OneHandMaces", "셉터": "Sceptres", "창": "Spears", "도리깨": "Flails", "활": "Bows", "지팡이": "Staves",
    "양손 검": "TwoHandSwords", "양손 도끼": "TwoHandAxes", "양손 철퇴": "TwoHandMaces", "육척봉": "Quarterstaves",
    "쇠뇌": "Crossbows", "덫": "Traps", "부적": "Talismans", "화살통": "Quivers", "방패": "Shields",
    "거대 방패": "Shields", "타지": "Shields", "문양 방패": "Shields", "버클러": "Shields", "집중구": "Focii", "One Hand Swords": "OneHandSwords",
    "One Hand Axes": "OneHandAxes", "One Hand Maces": "OneHandMaces", "Two Hand Swords": "TwoHandSwords",
    "Two Hand Axes": "TwoHandAxes", "Two Hand Maces": "TwoHandMaces", "Foci": "Focii", "Bucklers": "Shields",
    "Tower Shields": "Shields", "Targes": "Shields", "Crest Shields": "Shields"}
# 영어로만 적힌 고유 이름 → 한국어 (거래소 베이스로 확인했거나 빌드 문서와 맞는 것만)
UNIQUE_KO = {"Greentusk": "초록엄니", "Arvil's Wheel": "아르빌의 바퀴", "Amor Mandragora": "아모르 만드라고라"}


def load_bases(path: Path) -> dict[str, str]:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("bases", {})
    except (OSError, ValueError):
        return {}


def _norm(name: str) -> str:
    return re.sub(r"[\s'’]", "", name).lower()


def _same_unique(want: str, item: Item) -> bool:
    if item.rarity not in ("고유", "Unique"):
        return False
    return _norm(item.name.split(" / ")[0]) in {_norm(want), _norm(UNIQUE_KO.get(want, want))}


def candidates(recs: list[Rec], item: Item, level: int, bases: dict[str, str]) -> list[Rec]:
    """이 아이템이 들어갈 부위의 추천. 손 장비는 종류까지 같아야 한다 (지팡이 추천에 철퇴를 대지 않는다)."""
    if item.hand:
        typ = _CLASS_TYPE.get(item.item_class, item.item_class.replace(" ", ""))
        pool = []
        for r in recs:
            if r.slot not in ("weapon", "offhand"):
                continue
            want = bases.get(r.type, r.type if r.type in _CLASS_TYPE.values() else "")
            if want == typ or (r.unique and not want):
                pool.append(r)
    else:
        pool = [r for r in recs if r.slot == _ITEM_SLOT.get(item.slot)]
    ready = [r for r in pool if r.lo <= level]
    if not ready:  # 아직 이른 추천뿐이면 가장 가까운 것
        lo = min((r.lo for r in pool), default=0)
        return [r for r in pool if r.lo == lo]
    if item.hand or item.slot == "반지":  # 칸이 둘 이상
        return ready
    lo = max(r.lo for r in ready)
    return [r for r in ready if r.lo == lo]


def line_html(recs: list[Rec], item: Item, text: str, level: int, bases: dict[str, str], lang: str = "ko") -> str:
    """비교 카드에 붙일 한 줄. 이 부위 추천이 없으면 ""."""
    import html
    cands = candidates(recs, item, level, bases)
    if not cands:
        return ""
    ok, no, dim = "#8fd18b", "#ff8a65", "#9a9284"
    head = f'<span style="color:{dim}">{t("🧩 빌드 추천")}</span> '
    if any(r.unique and _same_unique(r.unique, item) for r in cands):
        return head + f'<span style="color:{ok}">✓ {t("추천 고유 아이템")}</span>'
    names = list(dict.fromkeys(UNIQUE_KO.get(r.unique, r.unique) if lang == "ko" else r.unique for r in cands if r.unique))
    lines = [re.sub(r"\s*\((?:rune|implicit|enchant|crafted|fractured|desecrated|augmented)\)$", "", _ROLL.sub("", ln.strip()))
             for ln in text.splitlines() if not ln.strip().startswith("{")]
    best = None
    for r in (r for r in cands if r.kinds):  # 반지 두 칸·무기 세트처럼 여럿이면 가장 잘 맞는 추천
        hit = [k for k in r.kinds if KINDS[k].has(item, lines)]
        if best is None or len(hit) / len(r.kinds) > len(best[1]) / len(best[0].kinds):
            best = (r, hit)
    parts = []
    if best:
        r, hit = best
        miss = [k for k in r.kinds if k not in hit]
        if hit:
            parts.append(f'<span style="color:{ok}">✓ {" · ".join(t(KINDS[k].label) for k in hit)}</span>')
        if miss:
            parts.append(f'<span style="color:{no}">✗ {" · ".join(t(KINDS[k].label) for k in miss)}</span>')
        if r.other:
            parts.append(f'<span style="color:{dim}">{t("외 {n}개", n=r.other)}</span>')
    if names:
        parts.append(f'<span style="color:{dim}">{t("고유 {names}", names=html.escape(" / ".join(names)))}</span>')
    return head + " &nbsp;".join(parts)
