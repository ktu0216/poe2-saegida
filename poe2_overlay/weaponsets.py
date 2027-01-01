"""무기 세트: 등록한 손 장비를 세트별로 나눈다.

- 게임의 무기 세트는 기본 2개. 마스터 앳 암즈 전직 노드 「다재다능한 대가」를 찍으면 3개 (로그에 노드 ID 가 남는다).
- 저장 키: 1세트는 예전 그대로 "주 손"/"보조 손", 2·3세트는 "주 손@2"처럼 번호를 붙인다.
- 비교·점검 함수는 손 칸 두 개짜리 장비 표를 받는다 → view() 로 한 세트만 골라 넘기고 put_back() 으로 되돌린다.
- 지금 들고 있는 세트는 로그에 없다 → 사용자가 장비 점검 카드에서 고른 세트(Character.gear_set)를 쓴다.
"""
from __future__ import annotations

from .items import MAIN, OFF, Item, hand_plan, parse_item

THREE_SETS_NODE = "ThreeWeaponSets"  # AscendancyDuelist1ThreeWeaponSetsNode_
QUIVERS, BOWS = ("화살통", "Quivers"), ("활", "Bows")


def hand_key(key: str, n: int) -> str:
    return key if n == 1 else f"{key}@{n}"


def split_key(key: str) -> tuple[str, int]:
    """"주 손@2" → ("주 손", 2). 손 칸이 아니면 세트 0."""
    base, _, n = key.partition("@")
    if base not in (MAIN, OFF):
        return key, 0
    return base, int(n) if n.isdigit() else 1


def used_sets(gear: dict[str, str]) -> list[int]:
    return sorted({n for k in gear if (n := split_key(k)[1])})


def set_count(ascendancy: list[str], gear: dict[str, str]) -> int:
    """쓸 수 있는 세트 수: 기본 2, 노드를 찍었거나 이미 3세트에 등록했으면 3."""
    three = any(THREE_SETS_NODE in a for a in ascendancy)
    return max(3 if three else 2, *used_sets(gear), 0)


def view(gear: dict[str, str], n: int) -> dict[str, str]:
    """n세트를 든 상태의 장비 (손 칸은 "주 손"/"보조 손", 다른 세트는 뺀다)."""
    out = {}
    for k, v in gear.items():
        base, s = split_key(k)
        if s in (0, n):
            out[base] = v
    return out


def put_back(gear: dict[str, str], n: int, viewed: dict[str, str]) -> None:
    """view() 로 꺼내 고친 손 칸을 gear 의 n세트에 되돌려 넣는다."""
    for k in (MAIN, OFF):
        gear.pop(hand_key(k, n), None)
        if k in viewed:
            gear[hand_key(k, n)] = viewed[k]


def find(gear: dict[str, str], text: str) -> str:
    """이 아이템이 등록된 손 칸 키 (없으면 "")."""
    return next((k for k, v in gear.items() if v == text and split_key(k)[1]), "")


def _hands(gear: dict[str, str], n: int) -> tuple:
    return tuple(parse_item(gear[k]) if (k := hand_key(base, n)) in gear else None for base in (MAIN, OFF))


def _order(active: int, count: int) -> list[int]:
    return [active] + [n for n in range(1, count + 1) if n != active]


def pick_set(item: Item, gear: dict[str, str], active: int, count: int) -> int:
    """새로 등록할 세트: 사용자가 고른 빈 세트 → 같은 종류가 있는 세트 → 짝이 비어 있는 세트 → 빈 세트 → 지금 세트(바꿔 끼움)."""
    sets = {n: _hands(gear, n) for n in _order(active, count)}
    # 1세트도 비었으면 먼저: 2세트에 같은 종류가 있다고 계속 2세트로만 갔다 (2027-01-01).
    # 방패·화살통은 고르지 않아도 1세트인 상태라면 짝이 되는 무기가 있는 세트를 먼저 찾는다
    if sets[active] == (None, None) and (active != 1 or item.hand != "off"):
        return active
    for n, pair in sets.items():
        if any(it is not None and it.item_class == item.item_class for it in pair):
            return n
    for n, (main, off) in sets.items():
        if item.hand == "one" and ((main is None) != (off is None)) and (main or off).hand != "two":
            return n
        if item.hand == "off" and main is not None and (off is None or off.hand == "off"):
            if main.hand == "one" or (item.item_class in QUIVERS and main.item_class in BOWS):
                return n
    return next((n for n, pair in sets.items() if pair == (None, None)), active)


def compare_set(item: Item, gear: dict[str, str], active: int, count: int) -> int:
    """비교할 세트: 같은 종류가 있는 세트 → 비교할 것이 있는 세트 (둘 다 지금 세트 먼저) → 지금 세트."""
    order = _order(active, count)
    for n in order:
        if any(it is not None and it.item_class == item.item_class for it in _hands(gear, n)):
            return n
    return next((n for n in order if hand_plan(item, view(gear, n))[0]), active)


def move(gear: dict[str, str], key: str, n: int) -> str:
    """손 장비를 n세트로 옮기고 새 칸 키를 돌려준다. 들어갈 자리가 없으면 두 세트를 통째로 맞바꾼다."""
    base, src = split_key(key)
    if not src or src == n or key not in gear:
        return key
    item = parse_item(gear[key])
    main, off = _hands(gear, n)
    to = ""
    if item.hand == "off":
        to = OFF if off is None and (main is None or main.hand == "one" or main.item_class in BOWS) else ""
    elif main is None and off is None:
        to = MAIN
    elif item.hand == "one":
        if main is None and off.hand != "two":
            to = MAIN
        elif off is None and main.hand == "one":
            to = OFF
    if to:
        gear[hand_key(to, n)] = gear.pop(key)
        left = hand_key(OFF, src)  # 주 손만 빠져 보조 손에 무기가 남으면 주 손으로 당긴다
        if base == MAIN and left in gear and parse_item(gear[left]).hand != "off":
            gear[hand_key(MAIN, src)] = gear.pop(left)
        return hand_key(to, n)
    a, b = view(gear, src), view(gear, n)
    put_back(gear, n, a)
    put_back(gear, src, b)
    return hand_key(base, n)


