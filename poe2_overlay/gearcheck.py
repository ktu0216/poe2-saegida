"""장비 점검 카드: 등록한 장착 장비 + 받은 영구 보상 − 캠페인 저항 감소로 저항·생명력·방어를 계산한다.

- 게임 메모리를 읽지 않으므로 등록한 칸만 안다 → 칸마다 등록 / 미등록 / 필요 없음(양손 무기만 든 보조 손)을 아이콘으로.
- 저항 감소는 로그에 없어서 지금 지역 레벨로 계산한다: 게임 데이터 ResistancePenaltyPerAreaLevel (1.0, Content.ggpk 2026-12-12)
  — 16 −10, 33 −20, 45 −30, 54 −40, 60 −50, 65 −60 (카오스 제외). 지역 레벨을 모르면(은신처 등) 액트로 추정.
- 저항을 직접 입력받지 않는다 (2026-10-21 사용자 결정).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from . import weaponsets as ws
from .items import MAIN, OFF, Item, giant_grip, parse_item, strip_rolls

RES_CAP = 75
ELEMENTS = ("화염", "냉기", "번개")
# 칸 순서와 아이콘 (손 칸은 무기 종류와 상관없이 손 — 활·지팡이·양손 두 개 등 조합이 다양하다)
SLOTS = ((MAIN, "✋"), (OFF, "🤚"), ("투구", "👑"), ("갑옷", "👕"), ("장갑", "🧤"), ("장화", "👢"),
         ("허리띠", "🪢"), ("목걸이", "📿"), ("반지", "💍"), ("반지#2", "💍"))
SLOT_NAME = {MAIN: "주 손", OFF: "보조 손", "반지": "반지 1", "반지#2": "반지 2"}
WEAPON_GAP = 10  # 주 손 무기 요구 레벨이 캐릭터 레벨보다 이만큼 낮으면 교체 시기
_REQ = re.compile(r"(?:요구 사항|Requires)[^\n]*?(?:레벨|Level)[: ]+(\d+)")


PENALTY_BY_AREA_LEVEL = ((65, -60), (60, -50), (54, -40), (45, -30), (33, -20), (16, -10))  # 게임 데이터 (1.0)


def penalty_for_level(area_level: int) -> int:
    return next((p for lv, p in PENALTY_BY_AREA_LEVEL if area_level >= lv), 0)


def res_penalty(act: str, area_level: int = 0) -> int:
    """캠페인 저항 감소 (음수). 지역 레벨을 알면 게임 표 그대로. 모르면(은신처는 레벨 1) 액트로: 액트 N −(N−1)×10, 엔드게임 −60."""
    if area_level > 1:
        return penalty_for_level(area_level)
    if act.startswith("엔드게임"):
        return -60
    if act.startswith("막간"):
        if area_level >= 65:
            return -60
        if area_level >= 60:
            return -50
        return -40
    m = re.search(r"\d+", act)
    return -10 * (int(m[0]) - 1) if m else 0


KNOWN_ACTS = 4  # 지역 레벨 없이 액트만으로 계산할 때 확인된 액트. 그 뒤(1.0 의 5·6)는 추정


def penalty_guess(act: str) -> bool:
    """이 액트의 저항 감소가 추정값인지 (아직 캐릭터 창으로 확인하지 못한 새 액트)."""
    m = re.match(r"액트 (\d+)", act)
    return bool(m) and int(m[1]) > KNOWN_ACTS


@dataclass
class GearCheck:
    states: list[tuple[str, str, str, str]] = field(default_factory=list)  # (칸, 아이콘, ok/miss/none, 아이템 이름)
    res: dict[str, int] = field(default_factory=dict)  # 감소 반영 후
    penalty: int = 0
    guess: bool = False  # 저항 감소가 추정값 (지역 레벨 모름 + 확인 안 된 액트)
    life: int = 0
    armour: int = 0
    evasion: int = 0
    energy_shield: int = 0
    move_speed: int = 0
    tips: list[tuple[str, list[str], bool]] = field(default_factory=list)  # (칸, 넣을 원소들, 생명력도) — 칸별로 묶음
    gear: dict[str, str] = field(default_factory=dict)  # 등록한 장비 전체 (모든 무기 세트)
    active: int = 1  # 합계에 넣은 무기 세트
    weapon: Optional[tuple[int, int, Optional[float]]] = None  # 교체 시기: (요구 레벨, 캐릭터 레벨, DPS)

    @property
    def missing(self) -> list[str]:
        return [SLOT_NAME.get(k, k) for k, _, st, _ in self.states if st == "miss"]

    @property
    def ok(self) -> bool:
        return not self.missing and all(self.res.get(e, 0) >= RES_CAP for e in ELEMENTS)


def _summary(it: Item) -> str:
    """칸 아이콘에 마우스를 올렸을 때: 이름 + 이 칸이 주는 저항·생명력·방어 (어느 칸을 바꿀지 고를 때)."""
    from .i18n import t
    parts = []
    for kind, v in it.res.items():
        parts.append(f"{t('카오스' if kind == '혼돈' else kind)} {v}%")
    if it.life:
        parts.append(t("생명력 +{n}", n=it.life))
    for label, v in (("방어 {n}", it.armour), ("회피 {n}", it.evasion), ("보호막 {n}", it.energy_shield)):
        if v:
            parts.append(t(label, n=v))
    if it.move_speed:
        parts.append(t("이속 {n}%", n=it.move_speed))
    if it.is_weapon:
        parts.append(f"DPS {it.dps:.0f}")
    name = it.name.split(" / ")[-1] if it.rarity in ("희귀", "Rare") else it.name.split(" / ")[0]
    head = f"{it.name.split(' / ')[0]} ({name})" if name != it.name.split(" / ")[0] else name
    return head + ("<br>" + " · ".join(parts) if parts else "")


_TAG = re.compile(r"\s*\((?:augmented|rune|implicit|enchant|crafted|fractured|desecrated)\)")
_FIXED = re.compile(r"\s*—\s*(?:변경이 불가능한 값|Unscalable Value)$")
_SKIP = ("요구 사항", "Requires", "Requirements", "홈:", "Sockets:", "아이템 레벨", "Item Level")
_STATE = ("타락", "Corrupted", "스킬 부여", "Grants Skill")
_RARITY_COLOR = {"고유": "#d98a4a", "Unique": "#d98a4a", "희귀": "#f0e27a", "Rare": "#f0e27a",
                 "마법": "#9aa0ff", "Magic": "#9aa0ff"}


def item_lines(text: str) -> tuple[list[str], list[str]]:
    """복사한 아이템 글 → (속성 줄: 방어도·피해 등, 옵션 줄). 요구 사항·홈·등급 설명·이야기 글은 뺀다."""
    parts = [[ln.strip() for ln in p.splitlines() if ln.strip()] for p in re.split(r"^-{8}\s*$", text.strip(), flags=re.M)]
    parts = [p for p in parts if p]
    clean = lambda ln: _FIXED.sub("", _TAG.sub("", strip_rolls(ln))).strip()
    at = next((i for i, p in enumerate(parts) if p[0].startswith(("아이템 레벨", "Item Level"))), 0)
    props = [clean(ln) for p in parts[1:at] for ln in p if ":" in ln and not ln.startswith(_SKIP)]
    rest = parts[at + 1:] if at else parts[1:]
    detailed = any(ln.startswith("{") for p in rest for ln in p)  # 자세한 복사: 옵션 줄 앞에 { … }
    if not detailed and len(rest) > 1 and not any(c.isdigit() for c in "".join(rest[-1])) and not rest[-1][0].startswith(_STATE):
        rest = rest[:-1]  # 고유 아이템의 이야기 글
    mods = []
    for p in rest:
        if detailed and not (any(ln.startswith("{") for ln in p) or any(_TAG.search(ln) for ln in p)
                             or p and p[0].startswith(_STATE)):
            continue
        mods += [clean(ln) for ln in p if not ln.startswith(("{", "(")) and not ln.startswith(_SKIP)]
    return props, mods


def detail_html(text: str) -> str:
    """등록한 아이템 보기: 이름(등급 색) · 베이스 / 속성 / 옵션 줄."""
    import html
    it = parse_item(text)
    if it is None:
        return ""
    esc = html.escape
    name, _, base = it.name.partition(" / ")
    props, mods = item_lines(text)
    if it.is_weapon:
        props.insert(0, f"DPS {it.dps:.0f}")
    out = [f'<b style="color:{_RARITY_COLOR.get(it.rarity, "#ece6da")}">{esc(name)}</b>'
           f' <span style="color:#9a9284">{esc(" · ".join(x for x in (base, it.item_class) if x))}</span>']
    if props:
        out.append(f'<span style="color:#9a9284">{esc(" · ".join(props))}</span>')
    return "<br>".join(out + [esc(m) for m in mods])


def short_name(text: str) -> str:
    """세트 줄에 쓰는 이름: 희귀는 베이스, 나머지는 아이템 이름."""
    it = parse_item(text)
    if it is None:
        return ""
    parts = it.name.split(" / ")
    return parts[-1] if it.rarity in ("희귀", "Rare") else parts[0]


def _reward_item(rewards: list[str]) -> Optional[Item]:
    """받은 영구 보상 문구를 아이템 옵션처럼 읽는다 (저항·생명력)."""
    if not rewards:
        return None
    return parse_item("아이템 종류: 반지\n아이템 희귀도: 희귀\n보상\n--------\n" + "\n".join(rewards) + "\n")


def check(gear: dict[str, str], rewards: list[str], char_level: int, act: str, area_level: int = 0,
          active: int = 1) -> GearCheck:
    """active: 저항·방어 합계에 넣을 무기 세트 (다른 세트의 무기·방패는 세지 않는다)."""
    g = GearCheck(penalty=res_penalty(act, area_level), guess=area_level <= 1 and penalty_guess(act), gear=gear, active=active)
    gear = ws.view(gear, active)
    items = {k: parse_item(v) for k, v in gear.items()}
    main = items.get(MAIN)
    for key, icon in SLOTS:
        it = items.get(key)
        if it is not None:
            st = "ok"
        elif key == OFF and main is not None and main.hand == "two" and not giant_grip(gear):
            st = "none"  # 양손 무기만 든 경우 보조 손은 비어 있는 게 정상
        else:
            st = "miss"
        g.states.append((key, icon, st, _summary(it) if it else ""))
    total: dict[str, int] = {}
    parts = [it for it in items.values() if it is not None]
    if (bonus := _reward_item(rewards)) is not None:
        parts.append(bonus)
    for it in parts:
        for kind, v in it.res.items():
            if kind == "모든 원소":
                for e in ELEMENTS:
                    total[e] = total.get(e, 0) + v
            else:
                total[kind] = total.get(kind, 0) + v
        g.life += it.life
        g.armour += it.armour
        g.evasion += it.evasion
        g.energy_shield += it.energy_shield
        g.move_speed += it.move_speed
    for e in ELEMENTS:
        g.res[e] = total.get(e, 0) + g.penalty
    g.res["혼돈"] = total.get("혼돈", 0)  # 카오스는 감소 없음
    # 부족한 원소 저항 → 바꿀 칸: 그 저항이 없고 생명력도 없는 칸부터. 칸별로 묶어 한 줄씩 (최대 3줄)
    plan: dict[str, list[str]] = {}
    for e in ELEMENTS:
        if g.res[e] >= RES_CAP:
            continue
        cands = [(k, it) for k, it in items.items() if it is not None and k not in (MAIN, OFF)]
        cands.sort(key=lambda kv: (kv[1].res.get(e, 0) > 0, kv[1].life > 0, len(plan.get(kv[0], [])),
                                   kv[1].res.get(e, 0)))
        if cands:
            plan.setdefault(cands[0][0], []).append(e)
    for k, els in list(plan.items())[:3]:
        g.tips.append((SLOT_NAME.get(k, k), els, items[k].life == 0))
    if main is not None and (m := _REQ.search(gear[MAIN])):
        req = int(m[1])
        if char_level - req >= WEAPON_GAP:
            g.weapon = (req, char_level, main.dps if main.is_weapon else None)
    return g


# 칸 → 실루엣 아이콘 (guides/icons, game-icons.net CC BY 3.0) · 보조 손은 손을 좌우 반전
ICON_FILE = {MAIN: ("hand", False), OFF: ("hand", True), "투구": ("helmet", False), "갑옷": ("body", False),
             "장갑": ("gloves", False), "장화": ("boots", False), "허리띠": ("belt", False),
             "목걸이": ("amulet", False), "반지": ("ring", False), "반지#2": ("ring", False)}
ICON_OK, ICON_MISS = "#d8d0c0", "#ff8a65"


def icon_png(folder, key: str, missing: bool) -> Optional[str]:
    """실루엣 SVG 를 색을 입혀 PNG 로 (한 번 만들어 두고 재사용). 실패하면 None (이모지로 대신)."""
    from pathlib import Path
    from .config import resource_dir
    name, mirror = ICON_FILE[key]
    color = ICON_MISS if missing else ICON_OK
    out = Path(folder) / f"{name}{'_m' if mirror else ''}_{color.strip('#')}.png"
    if out.exists():
        return out.as_posix()
    try:
        from PySide6.QtCore import QByteArray, QRectF, Qt
        from PySide6.QtGui import QImage, QPainter, QTransform
        from PySide6.QtSvg import QSvgRenderer
        svg = (resource_dir() / "guides" / "icons" / f"{name}.svg").read_text(encoding="utf-8")
        r = QSvgRenderer(QByteArray(svg.replace('fill="#fff"', f'fill="{color}"').encode()))
        img = QImage(66, 66, QImage.Format_ARGB32)  # 22px 로 보이니 3배로 그려 선명하게
        img.fill(Qt.transparent)
        painter = QPainter(img)
        r.render(painter, QRectF(0, 0, 66, 66))
        painter.end()
        if mirror:
            img = img.transformed(QTransform().scale(-1, 1))
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(out))
        return out.as_posix()
    except Exception:
        return None


def _set_rows(g: GearCheck, count: int, icons) -> list[str]:
    """무기 세트 줄: 합계에 넣은 세트는 [1세트]. 세트 이름 = 고르기 (g:set:), 무기 이름 = 아이템 보기 (g:item:)."""
    import html
    from .i18n import t
    states = {k: st for k, _, st, _ in g.states}
    rows = []
    for n in range(1, max(count, g.active) + 1):
        on = n == g.active
        names = []
        for base in (MAIN, OFF):
            key = ws.hand_key(base, n)
            if key in g.gear:
                tip = html.escape(detail_html(g.gear[key]), quote=True)
                names.append(f'<a href="tip:g:item:{key}|{tip}" style="color:#ece6da;text-decoration:none">'
                             f'{html.escape(short_name(g.gear[key]))}</a>')
            elif on and states.get(base) == "miss":
                names.append(f'<span style="background-color:#6b2a22">&nbsp;{t(base)} {t("미등록")}&nbsp;</span>')
        if n > 2 and not names and not on:
            continue  # 3세트는 등록했을 때만
        label = t("{n}세트", n=n)
        label = f'<b style="color:#e8b04a">[{label}]</b>' if on else f'<span style="color:#9a9284">&nbsp;{label}&nbsp;</span>'
        img = ""
        if on and icons and (png := icons(MAIN, states.get(MAIN) == "miss")):
            img = f'<img src="{png}" width="18" height="18"> '
        rows.append(f'{img}<a href="g:set:{n}" style="text-decoration:none">{label}</a> '
                    + (" + ".join(names) or '<span style="color:#6f685c">–</span>'))
    return rows


def _pick_rows(g: GearCheck, key: str, count: int) -> list[str]:
    """고른 칸의 아이템 보기 + [등록 해제] [N세트로] [접기]."""
    from .i18n import t
    base, n = ws.split_key(key)
    where = (t("{n}세트", n=n) + " " if n else "") + t(SLOT_NAME.get(base, base))
    btn = lambda href, label, color="#e8b04a": f'<a href="{href}" style="color:{color};text-decoration:none">[{label}]</a>'
    tools = [btn(f"g:del:{key}", t("등록 해제"), "#ff8a65")]
    tools += [btn(f"g:move:{s}:{key}", t("{n}세트로", n=s)) for s in range(1, count + 1) if n and s != n]
    tools.append(btn("g:item:", t("접기"), "#9a9284"))
    return [f'<span style="color:#e8b04a">▾ {where}</span>', detail_html(g.gear[key]), "&nbsp; ".join(tools)]


def card(g: GearCheck, act: str, lang: str = "ko", icons=None, count: int = 2, pick: str = "", undo: str = ""):
    """→ (머리글 html, 본문 html, 테두리 색, 아이콘들). 칸 아이콘·무기 이름: 마우스를 올리면 아이템 보기, 누르면 카드 안에 고정.
    링크 "tip:<누를 때 링크>|<올렸을 때 html>". icons: (칸, 미등록?) → PNG 경로 (없으면 이모지).
    count: 무기 세트 수, pick: 펼쳐 볼 칸, undo: 방금 등록 해제한 아이템 이름."""
    import html
    from .i18n import act as tact, t
    esc = html.escape
    dim = lambda s: f'<span style="color:#9a9284">{s}</span>'
    pen = t("저항 {n}%", n=g.penalty) if g.penalty else t("저항 감소 없음")
    if g.guess:
        pen += " " + t("(추정)")
    head = (f'{t("🛡 장비 점검")} <span style="color:#9a9284;font-weight:normal">'
            f'· {esc(tact(act))} · {pen}</span>')
    cells = []
    for key, icon, st, name in g.states:
        if key in (MAIN, OFF):
            continue  # 손은 아래 무기 세트 줄에
        tip = esc(t(SLOT_NAME.get(key, key)) + (f": {name}" if name else ""), quote=True)
        if icons and st != "none" and (png := icons(key, st == "miss")):
            icon = f'<img src="{png}" width="22" height="22">'
        if st == "ok":
            tip = esc(t(SLOT_NAME.get(key, key)) + "<br>" + detail_html(g.gear[key]), quote=True)
            cells.append(f'<a href="tip:g:item:{key}|{tip}" style="text-decoration:none">{icon}</a>')
        else:  # 미등록: 빨간 바탕
            cells.append(f'<a href="tip:{tip} — {esc(t("미등록"))}" style="text-decoration:none">'
                         f'<span style="background-color:#6b2a22">{icon}</span></a>')
    lines = ['<span style="font-size:large">' + "&nbsp;".join(cells) + "</span>"]
    lines += _set_rows(g, count, icons)
    if g.missing:
        lines.append(dim(t("{slots} 미등록 — 끼고 있는 장비에 Ctrl+C 두 번 (합계는 일부만)",
                           slots=" · ".join(t(m) for m in g.missing))))
    res = []
    for e in ELEMENTS:
        v = g.res[e]
        color = "#8fd18b" if v >= RES_CAP else "#ff8a65"
        res.append(f'{t(e)} <b style="color:{color}">{v}</b>' + ("" if v >= RES_CAP else "⚠"))
    res.append(f'{t("카오스")} <b>{g.res["혼돈"]}</b>')
    lines.append(" · ".join(res))
    defs = [t("생명력 +{n}", n=g.life)] + [t(label, n=v) for label, v in (
        ("방어 {n}", g.armour), ("회피 {n}", g.evasion), ("보호막 {n}", g.energy_shield)) if v]
    defs.append(t("이속 {n}%", n=g.move_speed))
    lines.append(dim(" · ".join(defs)))  # 0 인 방어는 빼서 한 줄에
    for slot, els, life in g.tips:
        lines.append('<span style="color:#e8b04a">→ ' + t("{slot}: {els} 저항", slot=t(slot),
                                                         els="·".join(t(e) for e in els))
                     + (t(" + 생명력") if life else "") + "</span>")
    if g.weapon:
        req, lv, dps = g.weapon
        lines.append('<span style="color:#e8b04a">→ ' + t("무기 교체 시기 (요구 {req} · Lv {lv})", req=req, lv=lv)
                     + (f" · DPS {dps:.0f}" if dps else "") + "</span>")
    if pick in g.gear:
        lines += _pick_rows(g, pick, count)
    elif undo:
        lines.append(t("{name} 등록을 해제했습니다", name=esc(undo))
                     + ' <a href="g:undo" style="color:#e8b04a;text-decoration:none">[' + t("되돌리기") + "]</a>")
    else:
        lines.append(dim(t("아이콘·무기를 누르면 등록한 아이템 보기 · 해제")))
    color = "#8fd18b" if g.ok and not g.weapon else ("#9a9284" if g.missing else "#e8b04a")
    return head, "<br>".join(lines), color, (("✕", "x:gear", t("닫기")),)


def panel_line(g: GearCheck, soon: bool = False) -> str:
    """패널에 항상 보이는 한 줄 (html). 다 등록했으면 모자란 원소 저항, 아직이면 남은 등록 칸 (합계가 일부라 저항은 빼고).
    다 괜찮으면 "". soon: 곧 보스 — 더 눈에 띄게."""
    from .i18n import t
    if g.missing:
        need = sum(1 for _, _, st, _ in g.states if st != "none")
        names = " · ".join(t(m) for m in g.missing)
        return ('<span style="color:#9a9284">' + t("🛡 장비 등록 {done}/{need}", done=need - len(g.missing), need=need)
                + (" · " + t("남은 칸: {slots}", slots=names) if len(g.missing) <= 4 else "") + "</span>")
    low = [(e, g.res[e]) for e in ELEMENTS if g.res.get(e, 0) < RES_CAP]
    if not low:
        return ""
    color = "#ff5a3c" if soon else "#ff8a65"
    return (f'<span style="color:{color}">' + t("🛡 저항 부족") + " "
            + " · ".join(f"{t(e)} <b>{v}</b>" for e, v in low) + "</span>")


# 액트 마지막 보스 지역 (가이드 단계 코드) → 지역 레벨 (1.0 로그 Generating level 로 확인)
ACT_BOSSES = {"g1_15": 15, "g2_12": 31, "g3_17": 45, "g4_11_2": 53, "g5_16": 60, "g6_6_2": 64}


def act_boss_ahead(steps: list, i: int, in_town: bool) -> str:
    """보스 전 점검을 보일 액트 보스 지역. 보스 단계와 바로 앞 단계에서는 늘, 마을에서는 세 단계 앞부터
    (장비를 바꿀 수 있을 때 미리). 없으면 ""."""
    for step in steps[i:i + (4 if in_town else 2)]:
        if step.zone in ACT_BOSSES:
            return step.zone
        if step.act != steps[i].act:
            break
    return ""


def boss_line(g: Optional[GearCheck], boss: str, level: int, area: int) -> str:
    """액트 보스 전 점검 한 줄: 레벨 차이 · 모자란 원소 저항 · 카오스 (html). g 가 None = 등록한 장비 없음."""
    import html
    from .i18n import t
    ok, bad, dim = "#8fd18b", "#ff8a65", "#9a9284"
    span = lambda color, s: f'<span style="color:{color}">{s}</span>'
    parts = [span("#e8b04a", t("⚔ 보스 전 점검: {boss}", boss=html.escape(boss))),
             span(bad if area - level >= 3 else (ok if level >= area else dim),
                  t("Lv {lv} (지역 {area})", lv=level, area=area))]
    if g is None:
        return " · ".join(parts + [span(dim, t("장비 미등록"))])
    if g.missing:  # 합계가 일부라 저항은 믿을 수 없다
        return " · ".join(parts + [span(bad, t("장비 {n}칸 미등록", n=len(g.missing)))])
    low = [f"{t(e)} <b>{g.res[e]}</b>" for e in ELEMENTS if g.res.get(e, 0) < RES_CAP]
    parts.append(span(bad, " · ".join(low)) if low else span(ok, t("원소 저항 ✓")))
    chaos = g.res.get("혼돈", 0)
    parts.append(span(bad if chaos < 0 else dim, f'{t("카오스")} <b>{chaos}</b>'))
    return " · ".join(parts)


def compact_warn(g: GearCheck, chaos: bool = False) -> str:
    """보스전 한 줄 패널에 붙이는 짧은 경고: 모자란 원소 저항만 (예: " · 번개 38⚠"). chaos: 0 아래인 카오스도."""
    from .i18n import t
    low = [f"{t(e)} {g.res[e]}⚠" for e in ELEMENTS if g.res.get(e, 0) < RES_CAP]
    if chaos and g.res.get("혼돈", 0) < 0:
        low.append(f'{t("카오스")} {g.res["혼돈"]}⚠')
    return f' <span style="color:#ff5a3c">· {" ".join(low)}</span>' if low and not g.missing else ""
