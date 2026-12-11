"""상점 검색 정규식: 캐릭터의 빌드(없으면 직업)와 액트로 하나를 자동 선택한다."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class RegexRule:
    name: str
    build: str
    classes: tuple[str, ...]
    acts: tuple[str, ...]
    regex: str

    @property
    def search_text(self) -> str:
        """검색칸에 넣을 문자열. 게임은 띄어쓰기로 나뉜 조각을 모두 만족(AND)해야 표시하므로,
        띄어쓰기가 있는 식("d Spell D")은 따옴표로 감싸 하나의 식으로 만든다. 이미 따옴표가 있으면 그대로."""
        r = self.regex
        return f'"{r}"' if " " in r and '"' not in r else r


class RegexBook:
    def __init__(self, rules: list[RegexRule], vendors: set[str]):
        self.rules = rules
        self.vendors = vendors

    @classmethod
    def load(cls, path: Path) -> "RegexBook":
        d = json.loads(path.read_text(encoding="utf-8"))
        rules = [RegexRule(r["name"], r.get("build", ""), tuple(r.get("classes", [])),
                           tuple(r.get("acts", [])), r["regex"]) for r in d.get("rules", [])]
        return cls(rules, set(d.get("vendors", [])))

    def select(self, build_name: str, cls: str, act: str) -> Optional[RegexRule]:
        return self.for_build(build_name, act) or self.for_class(cls, act)

    def for_build(self, build_name: str, act: str) -> Optional[RegexRule]:
        """빌드 이름이 맞는 규칙만."""
        if build_name:
            for r in self.rules:
                if (not r.acts or act in r.acts) and r.build and re.search(r.build, build_name, re.IGNORECASE):
                    return r
        return None

    def for_class(self, cls: str, act: str) -> Optional[RegexRule]:
        """직업이 맞는 규칙 (빌드를 모를 때 대신)."""
        for r in self.rules:
            if (not r.acts or act in r.acts) and cls and cls in r.classes:
                return r
        return None

    def vendor_spoke(self, line: str) -> bool:
        """로그 한 줄이 마을 상인의 대사인지 (`[INFO Client 123] 렌리: 둘러보게나.`)."""
        return any(f"] {v}: " in line for v in self.vendors)


# ---------------------------------------------------------------- 자동 정규식
# 빌드에 맞는 규칙이 없을 때: 공통(이동 속도·생명력) + 빌드 스킬 종류·무기 + 지금 모자란 저항으로 만든다.
# 문구는 기존 규칙(게임에서 확인한 조각)에서 가져온다. 게임 검색칸은 250자까지.
MAX_LEN = 250
_PARTS = {
    "ko": {"move": "이동 속도", "life": "생명력", "attack": r"격 시.*\d 추", "spell": "주문 (스킬|피해)",
           "projectile": "투사체 스킬", "minion": "소환수|동료", "melee": "근접",
           "화염": "화염 저항", "냉기": "냉기 저항", "번개": "번개 저항", "all_res": "모든 원소 저항"},
    "en": {"move": "movem", "life": "um life", "attack": "to att", "spell": "spell",
           "projectile": "ile skills", "minion": "minion|allies", "melee": "melee",
           "화염": "fire res", "냉기": "cold res", "번개": "ning res", "all_res": "all ele"},
}
# 무기: 아이템 종류 줄 (영어 "Item Class: Bows" / 한국어 "아이템 종류: 활")
_WEAPONS = {
    "ko": {"Bow": "종류: 활", "Crossbow": "쇠뇌", "Spear": "종류: 창", "Quarterstaff": "육척봉", "Mace": "철퇴",
           "Talisman": "부적", "Wand": "마법봉", "Staff": "종류: 지팡이", "Sceptre": "셉터",
           # 1.0 새 무기 (듀얼리스트·쉐도우) — 상점 문구는 게임에서 확인 전
           "Sword": "손 검", "Dagger": "단검", "Trap": "종류: 덫"},
    "en": {"Bow": "s: bows", "Crossbow": "crossbow", "Spear": "s: spears", "Quarterstaff": "quarterst", "Mace": "mace",
           "Talisman": "talisman", "Wand": "s: wands", "Staff": "s: staves", "Sceptre": "sceptre",
           "Sword": "swords", "Dagger": "daggers", "Trap": "s: traps"},
}
AUTO_NAME = {"ko": "자동", "en": "Auto"}
_LABELS = {
    "ko": {"spell": "주문", "attack": "공격", "projectile": "투사체", "minion": "소환수", "melee": "근접", "res": "저항",
           "Bow": "활", "Crossbow": "쇠뇌", "Spear": "창", "Quarterstaff": "육척봉", "Mace": "철퇴", "Talisman": "부적",
           "Wand": "마법봉", "Staff": "지팡이", "Sceptre": "셉터", "Sword": "검", "Dagger": "단검", "Trap": "덫"},
    "en": {"spell": "spell", "attack": "attack", "projectile": "projectile", "minion": "minion", "melee": "melee",
           "res": "res", **{k: k.lower() for k in ("Bow", "Crossbow", "Spear", "Quarterstaff", "Mace", "Talisman", "Sword", "Dagger", "Trap",
                                                     "Wand", "Staff", "Sceptre")}},
}
# 등록한 주 손 무기의 아이템 종류 → 무기 키 (빌드 스킬로 무기를 모를 때)
CLASS_TO_WEAPON = {"활": "Bow", "Bows": "Bow", "쇠뇌": "Crossbow", "석궁": "Crossbow", "Crossbows": "Crossbow", "창": "Spear", "Spears": "Spear",
                   "육척봉": "Quarterstaff", "Quarterstaves": "Quarterstaff", "한손 철퇴": "Mace", "양손 철퇴": "Mace",
                   "One Hand Maces": "Mace", "Two Hand Maces": "Mace", "부적": "Talisman", "Talismans": "Talisman",
                   "마법봉": "Wand", "Wands": "Wand", "지팡이": "Staff", "Staves": "Staff", "셉터": "Sceptre", "Sceptres": "Sceptre",
                   "한손 검": "Sword", "양손 검": "Sword", "One Hand Swords": "Sword", "Two Hand Swords": "Sword",
                   "단검": "Dagger", "Daggers": "Dagger", "덫": "Trap", "Traps": "Trap"}


def build_profile(skills: list[dict]) -> tuple[set[str], list[str]]:
    """활성 스킬들의 POB 정보 → (스킬 종류 {attack|spell, projectile, minion, melee}, 무기 종류 [많이 쓰는 순])."""
    from collections import Counter
    tags = Counter(t for s in skills for t in s.get("tags", []))
    kinds = set()
    if tags["attack"] or tags["spell"]:
        kinds.add("attack" if tags["attack"] >= tags["spell"] else "spell")
    for k in ("projectile", "minion", "melee"):
        if tags[k] * 3 >= max(1, len(skills)):  # 스킬의 1/3 이상
            kinds.add(k)
    weapons = Counter()
    for s in skills:
        for req in s.get("weapon", "").split(", "):  # "Spear, Bow, Crossbow" / "One Hand Mace, Two Hand Mace"
            if (kind := req.split()[-1] if req else "") in _WEAPONS["en"] and "Any" not in req:
                weapons[kind] += 1
    return kinds, [w for w, _ in weapons.most_common(1)]  # 가장 많이 쓰는 무기 하나 (같으면 앞 스킬 = 주력)


def auto_rule(lang: str, kinds: set[str], weapons: list[str], low_res: list[str]) -> RegexRule:
    """kinds: build_profile 의 스킬 종류, weapons: 무기 종류(영어 키), low_res: 모자란 원소 ("화염"·"냉기"·"번개")."""
    lang = "ko" if lang == "ko" else "en"
    p, w = _PARTS[lang], _WEAPONS[lang]
    parts = [p["move"]]
    if low_res:  # 하드코어: 모자란 저항이 먼저
        parts += [p[e] for e in low_res] + ([p["all_res"]] if len(low_res) > 1 else [])
    parts.append(p["life"])
    for k in ("spell", "attack", "projectile", "minion", "melee"):
        if k in kinds:
            parts.append(p[k])
    parts += [w[x] for x in weapons if x in w]
    regex = ""
    for part in parts:  # 250자를 넘으면 뒤(무기 등)부터 뺀다
        cand = f"{regex}|{part}" if regex else part
        if len(cand) + 2 > MAX_LEN:
            break
        regex = cand
    lab = _LABELS[lang]
    bits = [lab[k] for k in ("spell", "attack", "projectile", "minion", "melee") if k in kinds] + [lab[x] for x in weapons]
    if low_res:
        bits.append(lab["res"])
    name = AUTO_NAME[lang] + (f" ({' · '.join(bits)})" if bits else "")
    return RegexRule(name, "", (), (), regex)
