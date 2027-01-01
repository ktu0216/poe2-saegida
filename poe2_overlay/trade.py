"""거래소 시세 검색 (카카오 poe.kakaogames.com / 국제 www.pathofexile.com 의 trade2 API).

흐름: 게임에서 Ctrl+C 한 아이템 문구 → 검색 조건(build_query) → search 1번 + fetch 1번(매물 10개) → 요약.
화폐·룬·영혼 핵처럼 쌓이는 아이템은 교환소(exchange) 매물 수와 poe.ninja 시세(엑잘 기준)를 본다.
- 엑잘 환산은 poe.ninja (카카오 거래소도 같은 poe2 시장 — 귓속말이 여러 나라 말, 2026-10-17 확인).
  하드코어 교환소는 매물이 적고 미끼가 많아 교환소 중간값은 크게 틀렸다 (1 신성 = 11 엑잘). ninja 가 없을 때만 교환소.
- 요청은 사용자가 시세 키를 누르거나 조건을 바꿀 때만 (자동 반복 없음). 요청 제한은 응답 헤더(X-Rate-Limit-*)를 따르고,
  기다려야 하면 보내지 않고 "N초 후" 를 돌려준다 (Awakened PoE Trade 방식). 같은 검색은 5분, 환율은 30분 캐시.
- 옵션 문구 → 거래소 stat id 는 거래소 /data/stats 에서 만든다 (하드코딩 없음, 하루 캐시).
- 조건은 자동으로 완화하지 않는다: 사용자가 카드에서 켜고 끈다 (2026-10-17 사용자 결정).
계획·벤치마킹: notes/price-check-plan.md (저장소 밖)
"""
from __future__ import annotations

import json
import math
import re
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from . import __version__
from .items import Item, parse_item

REALMS = {"kakao": "https://poe.kakaogames.com", "ggg": "https://www.pathofexile.com"}
UA = f"POE2-Saegida/{__version__} (github.com/ktu0216/poe2-saegida)"
DATA_KINDS = ("stats", "static", "filters", "items", "leagues")
DATA_TTL = 24 * 3600
CACHE_TTL = 300  # 같은 검색 다시 보내지 않음 (APT 와 같은 5분)
RATE_TTL = 1800  # 화폐 → 엑잘 환율 (poe2tradesearch 와 같은 30분)
MAX_WAIT = 1.5  # 이보다 오래 기다려야 하면 보내지 않고 "N초 후" (요청이 쌓이지 않게)
MIN_RATIO = 1.0  # 옵션 최소값 = 지금 값 그대로 (90% 로 찾았더니 "끼고 있는 수치보다 낮게" 보여 헷갈림 — 낮추는 건 휠로)
BASE_CURRENCY = "exalted"
NINJA = "https://poe.ninja/poe2/api/economy/exchange/current/overview"
NINJA_TYPE = {"Vaal": "SoulCores"}  # 거래소 묶음 이름과 poe.ninja type 이 다른 것 (영혼 핵·바알 주입기)

# 아이템 종류(게임 문구) → 거래소 카테고리
CATEGORY = {
    "클로": "weapon.claw", "단검": "weapon.dagger", "한손 검": "weapon.onesword", "한손검": "weapon.onesword",
    "한손 도끼": "weapon.oneaxe", "한손 철퇴": "weapon.onemace", "창": "weapon.spear", "도리깨": "weapon.flail",
    "양손 검": "weapon.twosword", "양손검": "weapon.twosword", "양손 도끼": "weapon.twoaxe", "양손 철퇴": "weapon.twomace",
    "육척봉": "weapon.warstaff", "부적": "weapon.talisman", "활": "weapon.bow", "쇠뇌": "weapon.crossbow",
    "석궁": "weapon.crossbow", "마법봉": "weapon.wand", "셉터": "weapon.sceptre", "지팡이": "weapon.staff",
    "덫": "weapon.trap",  # 1.0 (카카오 거래소 분류로 확인)
    "투구": "armour.helmet", "갑옷": "armour.chest", "장갑": "armour.gloves", "장화": "armour.boots", "신발": "armour.boots",
    "화살통": "armour.quiver", "방패": "armour.shield", "거대 방패": "armour.towershield", "타지": "armour.targe", "문양 방패": "armour.crestshield", "집중구": "armour.focus", "버클러": "armour.buckler",
    "목걸이": "accessory.amulet", "허리띠": "accessory.belt", "반지": "accessory.ring",
    "주얼": "jewel", "호신부": "flask.charm", "생명력 플라스크": "flask.life", "마나 플라스크": "flask.mana",
    "스킬 젬": "gem.activegem", "보조 젬": "gem.supportgem", "메타 젬": "gem.metagem",
    "경로석": "map.waystone", "서판": "map.tablet",
    "Claws": "weapon.claw", "Daggers": "weapon.dagger", "One Hand Swords": "weapon.onesword",
    "One Hand Axes": "weapon.oneaxe", "One Hand Maces": "weapon.onemace", "Spears": "weapon.spear",
    "Flails": "weapon.flail", "Two Hand Swords": "weapon.twosword", "Two Hand Axes": "weapon.twoaxe",
    "Two Hand Maces": "weapon.twomace", "Quarterstaves": "weapon.warstaff", "Talismans": "weapon.talisman",
    "Bows": "weapon.bow", "Crossbows": "weapon.crossbow", "Wands": "weapon.wand", "Sceptres": "weapon.sceptre",
    "Staves": "weapon.staff", "Traps": "weapon.trap", "Helmets": "armour.helmet", "Body Armours": "armour.chest", "Gloves": "armour.gloves",
    "Boots": "armour.boots", "Quivers": "armour.quiver", "Shields": "armour.shield", "Tower Shields": "armour.towershield", "Targes": "armour.targe",
    "Crest Shields": "armour.crestshield", "Foci": "armour.focus",
    "Bucklers": "armour.buckler", "Amulets": "accessory.amulet", "Belts": "accessory.belt", "Rings": "accessory.ring",
    "Jewels": "jewel", "Charms": "flask.charm", "Life Flasks": "flask.life", "Mana Flasks": "flask.mana",
    "Skill Gems": "gem.activegem", "Support Gems": "gem.supportgem", "Meta Gems": "gem.metagem",
    "Waystones": "map.waystone", "Tablet": "map.tablet", "Tablets": "map.tablet",
}
RARITY = {"일반": "normal", "마법": "magic", "희귀": "rare", "고유": "unique",
          "Normal": "normal", "Magic": "magic", "Rare": "rare", "Unique": "unique"}
# 장비 시세의 희귀도 조건 (누를 때마다 다음 값). 마법 아이템은 '마법만'으로 시작한다 (2026-12-22 사용자 요청)
RARITY_CYCLE = ("nonunique", "normal", "magic", "rare")
# 옵션 줄 꼬리표 → 거래소 stat 묶음
TAGS = {"implicit": "implicit", "rune": "rune", "enchant": "enchant", "desecrated": "desecrated",
        "fractured": "fractured", "crafted": "crafted"}
# 짧은 화폐 이름 (거래소 static 의 긴 이름 대신)
CURRENCY_SHORT = {
    "ko": {"exalted": "엑잘", "divine": "신성", "chaos": "카오스", "regal": "제왕", "aug": "확장", "transmute": "진화",
           "alch": "연금", "vaal": "바알", "annul": "소멸", "mirror": "거울", "chance": "기회"},
    "en": {"exalted": "ex", "divine": "div", "chaos": "chaos", "regal": "regal", "aug": "aug", "transmute": "transmute",
           "alch": "alch", "vaal": "vaal", "annul": "annul", "mirror": "mirror", "chance": "chance"},
}
_NUM = re.compile(r"[+-]?\d+(?:\.\d+)?")
_RANGE = re.compile(r"(\d+(?:\.\d+)?)\(([+-]?\d+(?:\.\d+)?)-([+-]?\d+(?:\.\d+)?)\)")  # 47(40-48): 값 47, 등급 40~48
_TAG = re.compile(r"\s*\((implicit|rune|enchant|desecrated|fractured|crafted)\)$")
_FIXED = re.compile(r"\s*—\s*(변경이 불가능한 값|Unscalable Value)$")
_LOCAL = re.compile(r"\s*\((특정|Local)\)$")
# 고정 옵션 머리말 (카카오·1.0 문구는 줄 끝에 (implicit) 이 없고 이 줄만 있다)
_IMPLICIT_HEAD = re.compile(r"^\{\s*(고정 속성 부여|Implicit Modifier)")
# 같은 문구에 id 가 둘인 옵션은 count 묶음이 되는데, 거래소는 묶음이 둘 이상이면 "쿼리가 너무 복잡합니다" 로 거절한다.
# 매물이 없는 쪽 id 는 처음부터 뺀다 (2027-01-02 확인: 정신력 둘째 id 는 전체 0건, 치명타 확률 둘째 id 는 목걸이 0건)
_DEAD_IDS = {"stat_2704225257"}
_DEAD_ON_ACCESSORY = {"stat_2375316951"}
_REQ_LEVEL = re.compile(r"(?:레벨|Level)[: ]+(\d+)")
_PROP = re.compile(r"^([^:]+):\s*\+?(\d+(?:\.\d+)?)")  # "레벨: 20", "품질: +20%", "경로석 등급: 15"
_ARMOUR_LOCAL = ("방어도", "회피", "에너지 보호막", "막기", "Armour", "Evasion", "Energy Shield", "Block")
_GEM_LEVEL = ("레벨", "Level")
_QUALITY = ("품질", "퀄리티", "Quality")  # 카카오 한국어는 "퀄리티: +6%" (2026-12-22)
_TIER = ("경로석 등급", "Waystone Tier")
_ILVL = ("아이템 레벨", "Item Level")


def _skeleton(text: str) -> str:
    """숫자 자리를 # 로: "민첩 +12" → "민첩 #", "생명력 최대치 #" 그대로. 등급 범위는 먼저 지운다."""
    text = _RANGE.sub(r"\1", text)
    return _NUM.sub("#", text).strip()


@dataclass
class Stat:
    id: str
    text: str
    group: str  # explicit / implicit / rune / pseudo …
    local: bool = False
    slots: tuple[int, ...] = ()  # 숫자 자리 중 실제 값(#) 위치


@dataclass
class TradeData:
    stats: dict[tuple[str, str], list[Stat]] = field(default_factory=dict)  # (묶음, 뼈대) → 후보
    currency: dict[str, str] = field(default_factory=dict)  # id → 이름 (검색하는 거래소 언어)
    stack_ids: dict[str, str] = field(default_factory=dict)  # 아이템 이름 → 교환소 id (화폐·룬·영혼 핵 …)
    stack_group: dict[str, str] = field(default_factory=dict)  # 교환소 id → 묶음 (Currency / Runes … = poe.ninja type)
    bases: set[str] = field(default_factory=set)  # 베이스 이름 (매직 아이템 이름에서 찾기)
    translate: dict[str, str] = field(default_factory=dict)  # 문구 언어 이름 → 거래소 언어 이름 (영어 클라 + 카카오)
    leagues: dict[str, str] = field(default_factory=dict)  # 리그 id → 화면 이름 ("Forbidden Rites" → "금단의 의식")

    @classmethod
    def from_json(cls, raw: dict[str, dict], text_raw: Optional[dict[str, dict]] = None) -> "TradeData":
        """raw: 검색하는 거래소의 데이터. text_raw: 아이템 문구 언어가 다르면 그 언어의 데이터 (id 는 같다)."""
        d = cls()
        src = text_raw or raw
        for g in src.get("stats", {}).get("result", []):
            group = g["id"]
            for e in g["entries"]:
                text = e["text"].split("\n")[0]
                local = bool(_LOCAL.search(text))
                plain = _LOCAL.sub("", text)
                toks = re.findall(r"#|[+-]?\d+(?:\.\d+)?", plain)
                st = Stat(e["id"], plain, group, local, tuple(i for i, tk in enumerate(toks) if tk == "#"))
                d.stats.setdefault((group, _skeleton(plain.replace("#", "0"))), []).append(st)
        for lg in raw.get("leagues", {}).get("result", []):
            if lg.get("id"):
                d.leagues[lg["id"]] = lg.get("text") or lg["id"]
        for g in raw.get("static", {}).get("result", []):
            for e in g.get("entries", []):
                if e.get("id") and e.get("text"):
                    d.currency[e["id"]] = e["text"]
                    d.stack_group[e["id"]] = g["id"]
        for g in src.get("static", {}).get("result", []):
            for e in g.get("entries", []):
                if e.get("id") and e.get("text") and e["id"] != "sep":  # sep = 목록의 소제목 줄
                    d.stack_ids[e["text"]] = e["id"]
        for g in src.get("items", {}).get("result", []):
            for e in g.get("entries", []):
                if e.get("type"):
                    d.bases.add(e["type"])
        if text_raw:  # 같은 순서로 나오는 두 언어 목록을 맞대어 이름을 옮긴다
            mine = {g["id"]: g["entries"] for g in raw.get("items", {}).get("result", [])}
            for g in text_raw.get("items", {}).get("result", []):
                other = mine.get(g["id"], [])
                if len(other) != len(g["entries"]):
                    continue
                for a, b in zip(g["entries"], other):
                    for k in ("type", "name"):
                        if a.get(k) and b.get(k):
                            d.translate[a[k]] = b[k]
        return d

    @classmethod
    def load(cls, folder: Path, realm: str, text_lang: str = "",
             fetch: Optional[Callable[[str], bytes]] = None, since: float = 0.0) -> "TradeData":
        """하루 지난 캐시는 다시 받는다. 받기에 실패하면 예전 캐시라도 쓴다.
        since: 이 시각(게임 패치를 처음 본 때) 전에 받은 캐시도 다시 받는다 — 패치로 옵션·젬이 바뀌므로.
        text_lang="en" 이고 카카오면 영어 문구용으로 국제 거래소 데이터도 받는다."""
        def get(r: str) -> dict:
            out = {}
            for kind in DATA_KINDS:
                path = folder / f"{r}_{kind}.json"
                fresh = (path.exists() and time.time() - path.stat().st_mtime < DATA_TTL
                         and path.stat().st_mtime >= since)
                if not fresh:
                    try:
                        path.write_bytes((fetch or _http_get)(f"{REALMS[r]}/api/trade2/data/{kind}"))
                    except (OSError, urllib.error.URLError):
                        if not path.exists():
                            raise
                out[kind] = json.loads(path.read_text(encoding="utf-8"))
            return out
        folder.mkdir(parents=True, exist_ok=True)
        raw = get(realm)
        other = get("ggg") if realm == "kakao" and text_lang == "en" else None
        return cls.from_json(raw, other)

    def match(self, line: str, group: str, item_kind: str = "") -> Optional[tuple[list[Stat], list[float], Optional[float]]]:
        """옵션 한 줄 → (후보 stat, 값, 등급 최소). item_kind: weapon / armour / "" (장신구 등)."""
        cands = self.stats.get((group, _skeleton(line)))
        if not cands:
            return None
        nums = [float(n) for n in _NUM.findall(_RANGE.sub(r"\1", line))]
        tier = _RANGE.search(line)
        vals = [abs(nums[i]) for i in cands[0].slots if i < len(nums)]

        def ok(s: Stat) -> bool:  # 지역(특정) 옵션: 무기·방어구 자체에 붙은 것만 (장신구의 회피 +50 은 전역)
            if not s.local:
                return True
            return item_kind == ("armour" if any(k in s.text for k in _ARMOUR_LOCAL) else "weapon")
        locals_ = [s for s in cands if s.local and ok(s)]
        cands = locals_ or [s for s in cands if not s.local] or cands
        return cands, vals, float(tier[2]) if tier else None

    def name(self, text: str) -> str:
        return self.translate.get(text, text)


@dataclass
class Filter:
    key: str  # 화면·저장용 이름
    label: str
    kind: str  # stat / equip / req / type(베이스) / typef(type_filters) / misc / map
    ids: tuple[str, ...] = ()  # stat 후보 (둘 이상이면 count 묶음)
    min: Optional[float] = None
    max: Optional[float] = None
    enabled: bool = True
    unit: str = ""  # 화면 표시용 ("%")
    text: str = ""  # type 필터: 거래소에 보낼 베이스 이름
    orig: Optional[float] = None  # 처음 값 (휠로 바꾼 값 표시·한 칸 크기)
    step: Optional[float] = None  # 휠 한 칸 (없으면 1, 처음 값이 1 미만이면 0.1)
    avg: bool = False  # "1~18 추가" 처럼 두 값: 거래소는 평균으로 비교한다 (9.5 이상)
    orig_enabled: Optional[bool] = None
    orig_text: Optional[str] = None  # opt 필터(타락)의 처음 선택

    def __post_init__(self) -> None:
        if self.orig is None:
            self.orig = self.min if self.min is not None else self.max
        if self.orig_enabled is None:
            self.orig_enabled = self.enabled
        if self.orig_text is None:
            self.orig_text = self.text

    @property
    def changed(self) -> bool:
        return self.value != self.orig or self.enabled != self.orig_enabled or self.text != self.orig_text

    def cycle(self) -> None:
        """opt 필터: 상관없음 → 아님 → 만 → 상관없음. 희귀도: 고유 아님 → 일반 → 마법 → 희귀 → 고유 아님."""
        if self.kind == "rarity":
            self.text = RARITY_CYCLE[(RARITY_CYCLE.index(self.text) + 1) % len(RARITY_CYCLE)] \
                if self.text in RARITY_CYCLE else RARITY_CYCLE[0]
            return
        self.text = {"": "false", "false": "true", "true": ""}[self.text]

    def reset(self) -> None:
        if self.min is not None:
            self.min = self.orig
        elif self.max is not None:
            self.max = self.orig
        self.enabled = bool(self.orig_enabled)
        self.text = self.orig_text or ""

    @property
    def value(self) -> Optional[float]:
        return self.min if self.min is not None else self.max

    def nudge(self, steps: int) -> bool:
        """휠 한 칸 = step (이동 속도 5), 없으면 1 — 처음 값이 1 미만(흡수 0.5% 등)이면 0.1.
        바꾸면 조건을 켠다 (2026-10-17 사용자 요청: 옵션 한 줄도 1 단위)."""
        if self.value is None or self.orig is None:
            return False
        step = self.step or (1.0 if abs(self.orig) >= 1 else 0.1)
        attr = "min" if self.min is not None else "max"
        setattr(self, attr, round(max(0.0, getattr(self, attr) + step * steps), 1))
        self.enabled = True
        return True


@dataclass
class Query:
    item_class: str
    rarity: str
    name: str
    base: str
    category: str = ""
    filters: list[Filter] = field(default_factory=list)
    status: str = "securable"  # securable = 즉시 구매, available = 즉시 구매 + 직접 거래
    indexed: str = "1week"  # "" = 기간 상관없음
    unsupported: str = ""  # 비어 있지 않으면 검색하지 않는 이유
    exchange: str = ""  # 화폐 등: 교환소 id (이때는 search 대신 교환소)
    exchange_group: str = "Currency"  # poe.ninja type
    trade_name: str = ""  # 거래소 언어의 이름 (고유)
    trade_base: str = ""

    def body(self) -> dict:
        q: dict = {"status": {"option": self.status}, "stats": [{"type": "and", "filters": []}], "filters": {}}
        f = q["filters"]
        if self.rarity == "unique":
            q["name"], q["type"] = self.trade_name or self.name, self.trade_base or self.base
        type_f = {}
        if self.category:
            type_f["category"] = {"option": self.category}
        if self.rarity:
            pick = next((f.text for f in self.filters if f.kind == "rarity" and f.text), "")
            type_f["rarity"] = {"option": "unique" if self.rarity == "unique" else (pick or "nonunique")}
        trade = {"collapse": {"option": "true"}}
        if self.indexed:
            trade["indexed"] = {"option": self.indexed}
        f["trade_filters"] = {"filters": trade}
        for flt in self.filters:
            if not flt.enabled or flt.kind == "rarity":  # 희귀도는 위 type_filters 에
                continue
            val = {k: v for k, v in (("min", flt.min), ("max", flt.max)) if v is not None}
            if flt.kind == "stat":
                if len(flt.ids) == 1:
                    q["stats"][0]["filters"].append({"id": flt.ids[0], "value": val})
                else:  # 같은 문구가 여러 id (지역·전역 구분 없는 옵션): 하나만 맞으면 된다
                    q["stats"].append({"type": "count", "value": {"min": 1},
                                       "filters": [{"id": i, "value": val} for i in flt.ids]})
            elif flt.kind == "type":
                q["type"] = flt.text
            elif flt.kind == "typef":
                type_f[flt.key] = val
            elif flt.kind == "opt":  # 타락 등: 고른 값이 있을 때만
                if flt.text:
                    f.setdefault("misc_filters", {"filters": {}})["filters"][flt.key] = {"option": flt.text}
            else:
                group = {"equip": "equipment_filters", "req": "req_filters", "misc": "misc_filters",
                         "map": "map_filters"}[flt.kind]
                f.setdefault(group, {"filters": {}})["filters"][flt.key] = val
        f["type_filters"] = {"filters": type_f}
        return {"query": q, "sort": {"price": "asc"}}


def current_league(leagues: dict[str, str]) -> str:
    """거래소 리그 목록에서 지금 도전 리그 (상시 리그·HC·SSF 가 아닌 첫 리그). 없으면 "".
    게임 1.0 은 새 리그 캐릭터를 만들어도 설정 파일의 league_selected 를 비워 둔다 (2026-12-12)."""
    for lg in leagues:
        if lg not in ("Standard", "Hardcore") and not lg.startswith(("HC ", "SSF ", "Hardcore ", "Solo ")):
            return lg
    return ""


def trade_league(league: str) -> tuple[str, bool]:
    """게임 리그 → (거래소 리그, SSF 여부). SSF 는 거래소가 없어 같은 일반/하드코어 리그 시세를 본다.
    "SSF Forbidden Rites" → "Forbidden Rites", "HC SSF Forbidden Rites" → "HC Forbidden Rites",
    "SSF Standard" → "Standard", "SSF Hardcore" → "Hardcore"."""
    words = league.split()
    if "SSF" not in words:
        return league, False
    words.remove("SSF")
    rest = " ".join(words)
    return rest or "Standard", True


def _floor(v: float) -> float:
    # round 먼저: 4.6 * 10 = 45.999… 이 4.5 로 내려가지 않게
    return float(math.floor(round(v * MIN_RATIO * 10, 6)) / 10) if v < 10 else float(math.floor(round(v * MIN_RATIO, 6)))


def _base_of(header: list[str], rarity: str, bases: set[str]) -> tuple[str, str]:
    """(이름, 베이스). 희귀·고유는 두 줄, 일반은 베이스 한 줄, 매직은 접사가 붙은 한 줄에서 베이스를 찾는다."""
    if len(header) >= 2:
        return header[0], header[-1]
    line = header[0] if header else ""
    if rarity == "magic":
        found = [b for b in bases if b in line]
        if found:
            return line, max(found, key=len)
    return line, line


def _props(lines: list[str]) -> dict[str, float]:
    """속성 줄 "키: 숫자" (레벨·품질·경로석 등급·아이템 레벨 …). 첫 값만."""
    out: dict[str, float] = {}
    for ln in lines:
        if m := _PROP.match(ln):
            out.setdefault(m[1].strip(), float(m[2]))
    return out


def _prop(props: dict[str, float], keys: tuple[str, ...]) -> Optional[float]:
    return next((props[k] for k in keys if k in props), None)


# 방어구 자체의 방어 증가 옵션: "방어도 및 회피 73(68-79)% 증가", "73% increased Armour and Evasion"
_INC_KO = re.compile(r"^(.+?) (\d+)(?:\([^)]*\))?% 증가$")
_INC_EN = re.compile(r"^(\d+)(?:\([^)]*\))?% increased (.+)$")
_DEF_WORD = {"방어도": "방어도", "회피": "회피", "에너지 보호막": "에너지 보호막", "에너지 보호막 최대치": "에너지 보호막",
             "최대 에너지 보호막": "에너지 보호막", "Armour": "방어도", "Evasion": "회피", "Evasion Rating": "회피",
             "Energy Shield": "에너지 보호막", "maximum Energy Shield": "에너지 보호막"}


def _local_increase(lines: list[str], label: str) -> float:
    """방어구의 이 방어 종류(방어도·회피·에너지 보호막) 증가 % 합 (품질처럼 더하는 지역 옵션)."""
    total = 0.0
    for ln in lines:
        body = _TAG.sub("", ln.strip())
        if m := _INC_KO.match(body):
            words, val = m[1].split(" 및 "), float(m[2])
        elif m := _INC_EN.match(body):
            words, val = m[2].split(" and "), float(m[1])
        else:
            continue
        kinds = [_DEF_WORD.get(w.strip()) for w in words]
        if all(kinds) and label in kinds:
            total += val
    return total


def q20_defence(value: float, increase: float, quality: float) -> int:
    """표시된 방어 수치 → 품질 20% 일 때의 값 (품질은 증가 % 에 더해진다). 거래소의 방어도 조건이 이 기준."""
    if quality == 20:
        return int(value)
    return int(value * (100 + increase + 20) / (100 + increase + quality))

def build_query(text: str, data: TradeData, char_level: int = 0, profile: str = "") -> Query:
    """아이템 문구 → 검색 조건. 주요 옵션만 켜고(생명력·저항 합·이동 속도·능력치 합·스킬 레벨·DPS), 나머지는 꺼 둔다."""
    lines = [ln.strip() for ln in text.strip().splitlines()]
    cls = lines[0].split(":", 1)[1].strip() if lines and ":" in lines[0] else ""
    rarity_txt, header = "", []
    for ln in lines[1:]:
        if ln.startswith("--------"):
            break
        if ln.startswith(("아이템 희귀도:", "Rarity:")):
            rarity_txt = ln.split(":", 1)[1].strip()
        else:
            header.append(ln)
    rarity = RARITY.get(rarity_txt, "")
    name, base = _base_of(header, rarity, data.bases)
    q = Query(cls, rarity, name, base, CATEGORY.get(cls, ""))
    q.trade_name, q.trade_base = data.name(name), data.name(base)
    props = _props(lines)
    if name in data.stack_ids and not q.category.startswith(("gem", "map", "jewel", "flask")):
        q.exchange = data.stack_ids[name]  # 화폐·룬·영혼 핵·징조 …: 교환소
        q.exchange_group = data.stack_group.get(q.exchange, "Currency")
        q.rarity = ""
        return q
    if q.category.startswith("gem"):  # 젬: 이름 + 젬 레벨 + 품질
        q.rarity = ""
        q.filters.append(Filter("type", name, "type", text=q.trade_name))
        if (lv := _prop(props, _GEM_LEVEL)) is not None:
            q.filters.append(Filter("gem_level", "젬 레벨", "misc", min=lv, step=1))
        if (ql := _prop(props, _QUALITY)):
            q.filters.append(Filter("quality", "품질", "typef", min=ql, unit="%", step=1))
        return q
    item = parse_item(text)
    if item is None or not q.category:
        q.unsupported = "아직 이 종류는 시세를 찾지 못합니다"
        return q
    unique = rarity == "unique"  # 고유: 이름으로 찾고 옵션은 사용자가 켤 때만
    if q.category.startswith("map"):  # 경로석·서판: 등급 + 옵션
        if (tier := _prop(props, _TIER)) is not None:
            q.filters.append(Filter("map_tier", "등급", "map", min=tier, step=1))
        if q.category == "map.tablet" and not unique:
            q.filters.append(Filter("type", base, "type", text=q.trade_base))
        _add_mod_filters(q, lines, data, item, "", profile, auto=False)
        return q
    kind = "weapon" if item.is_weapon else ("armour" if q.category.startswith("armour") else "")
    plain = rarity in ("normal", "magic")  # 제작 베이스: 베이스 이름 (일반은 아이템 레벨까지)
    if plain:
        q.filters.append(Filter("type", base, "type", text=q.trade_base))
    if not unique and (ilvl := _prop(props, _ILVL)) is not None:  # 희귀는 꺼 두고 필요하면 켠다
        q.filters.append(Filter("ilvl", "아이템 레벨", "typef", min=ilvl, enabled=rarity == "normal", step=1))
    if item.is_weapon and not unique:
        dps_on = rarity != "normal"  # 일반 무기는 베이스가 곧 DPS
        dps = item.dps if item.ele_dps > 0 else item.phys_dps
        step = 1.0  # 휠 한 칸 (2026-10-17 사용자 요청: 합계·DPS 는 1 단위, 이동 속도만 5)
        if item.ele_dps > 0:
            q.filters.append(Filter("dps", "DPS", "equip", min=_floor(dps), enabled=dps_on, step=step))
        else:
            q.filters.append(Filter("pdps", "물리 DPS", "equip", min=_floor(dps), enabled=dps_on, step=step))
    if kind == "armour" and not unique:  # 방어구: 방어도·회피·에너지 보호막 (무기의 DPS 처럼, 2026-12-22 사용자 요청)
        # 거래소는 품질 20% 로 바꾼 값으로 비교한다 (매물 표시 1018~1224 가 '1193 이상'에 걸림) → 우리 값도 품질 20% 기준
        quality = _prop(props, _QUALITY) or 0.0
        for key, label, v in (("ar", "방어도", item.armour), ("ev", "회피", item.evasion), ("es", "에너지 보호막", item.energy_shield)):
            if v > 0:
                at20 = q20_defence(v, _local_increase(lines, label), quality)
                q.filters.append(Filter(key, label if at20 == v else f"{label} (품질 20%)", "equip", min=float(at20),
                                        enabled=rarity != "normal", step=10))
    # (stat, 이름, 값, 단위, 휠 한 칸): 이동 속도는 옵션 등급이 5% 단위, 나머지 합계는 1
    pseudo = (("pseudo.pseudo_total_life", "생명력 합", item.life, "", 1),
              ("pseudo.pseudo_total_resistance", "저항 합", item.res_total, "%", 1),
              ("pseudo.pseudo_increased_movement_speed", "이동 속도", item.move_speed, "%", 5),
              ("pseudo.pseudo_total_attributes", "능력치 합", item.attributes, "", 1))
    for sid, label, v, unit, step in pseudo:
        if v > 0:
            q.filters.append(Filter(sid, label, "stat", (sid,), _floor(v), enabled=not unique, unit=unit, step=step))
    _add_mod_filters(q, lines, data, item, kind, profile, auto=not unique)
    req = next((m for ln in lines if ln.startswith(("요구 사항", "Requires")) and (m := _REQ_LEVEL.search(ln))), None)
    req_lv = int(req[1]) if req else 0
    if char_level and not unique:  # 레벨링: 지금 낄 수 있는 것만
        q.filters.append(Filter("lvl", "착용 레벨", "req", max=float(max(char_level, req_lv)), step=1))
    elif req_lv:  # 엔드게임·고유: 이 아이템 착용 레벨 이하 (꺼 둠)
        q.filters.append(Filter("lvl", "착용 레벨", "req", max=float(req_lv), enabled=False, step=1))
    # 홈 개수 (꺼 둠: 룬을 바꿔 끼울 수 있어 값에 영향이 적다). 홈이 없는 무기·방어구도 휠로 "1개 이상" 을 찾을 수 있게.
    # 장신구는 원래 홈이 없고 특수 베이스(섬세한 허리띠·거머쥐는 반지 …)만 홈이 있어서, 그 아이템에 홈이 있을 때만
    # (스탠다드 2026-10-18 홈 1개 이상: 허리띠 1만+, 목걸이 122, 반지 59, 화살통 0)
    sockets = _sockets(lines)
    if sockets or (q.category.startswith(("weapon", "armour")) and q.category != "armour.quiver"):
        q.filters.append(Filter("rune_sockets", "홈 개수", "equip", min=float(sockets), enabled=False, step=1))
    if rarity and not unique:  # 희귀도: 마법은 마법끼리, 나머지는 예전처럼 '고유 아님'에서 시작
        q.filters.append(Filter("rarity", "희귀도", "rarity", text="magic" if rarity == "magic" else "nonunique"))
    corrupted = any(ln in ("타락", "Corrupted") for ln in lines)
    q.filters.append(Filter("corrupted", "타락", "opt", text="true" if corrupted else "", enabled=True))
    return q


def _sockets(lines: list[str]) -> int:
    """'홈: S S' / 'Sockets: S S' → 2."""
    for ln in lines:
        if ln.startswith(("홈:", "Sockets:")):
            return len(ln.split(":", 1)[1].split())
    return 0


# pseudo(합계) 로 이미 찾는 옵션: 생명력·저항·이동 속도·능력치
_PSEUDO_COVERED = re.compile(
    r"^(생명력 최대치 #|최대 생명력 #|.*저항 #%|이동 속도 #% 증가|힘 #|민첩 #|지능 #|모든 능력치 #|.* 및 .* #)$"
    r"|^(# to maximum Life|.*Resistances?|#% increased Movement Speed|# to (Strength|Dexterity|Intelligence|all Attributes)"
    r"|# to .* and .*)$")
# 자동으로 켜는 옵션 (pseudo 로 못 잡는 것): 스킬 레벨, 속도, 치명
_AUTO_ON = re.compile(r"스킬 레벨|Level of all|시전 속도|Cast Speed|공격 속도|Attack Speed|치명타|Critical|정신력|Spirit")
# pseudo 와 똑같은 옵션 줄 (이동 속도): 조건 목록에 두 번 나오지 않게 뺀다
_SAME_AS_PSEUDO = re.compile(r"^(이동 속도 #% 증가|#% increased Movement Speed)$")
_WEAPON_DPS = re.compile(r"피해 #~# 추가|Adds # to # .*Damage|공격 속도|Attack Speed|치명타 확률|Critical Hit Chance")


def _add_mod_filters(q: Query, lines: list[str], data: TradeData, item: Item, kind: str, profile: str,
                     auto: bool) -> None:
    implicit = False  # "{ 고정 속성 부여 }" 아래 줄
    dead = _DEAD_IDS | (_DEAD_ON_ACCESSORY if q.category.startswith("accessory") else set())
    for ln in lines:
        if not ln or ln.startswith(("{", "--------")):
            implicit = bool(_IMPLICIT_HEAD.match(ln))
            continue
        tag = _TAG.search(ln)
        group = TAGS[tag[1]] if tag else ("implicit" if implicit else "explicit")
        body = _FIXED.sub("", _TAG.sub("", ln))
        hit = data.match(body, group, kind)
        if not hit:  # 머리말·속성 줄·설명 문구 등
            continue
        stats, vals, tier = hit
        stats = [s for s in stats if s.id.split(".", 1)[-1] not in dead] or stats
        sk = _skeleton(body)
        if q.rarity != "unique" and _SAME_AS_PSEUDO.match(sk) and item.move_speed:
            continue
        on = auto and bool(_AUTO_ON.search(body)) and not _PSEUDO_COVERED.match(sk)
        if implicit:  # 베이스에 원래 붙은 옵션: 켜면 같은 베이스만 남아 매물이 크게 준다 (필요하면 카드에서 켠다)
            on = False
        if item.is_weapon and _WEAPON_DPS.search(sk):
            on = False  # 무기 자체의 피해·속도·치명은 DPS 필터에 이미 들어 있다
        if profile == "attack" and re.search(r"시전 속도|Cast Speed|주문|Spell", body):
            on = False
        if profile == "caster" and re.search(r"공격 속도|Attack Speed", body):
            on = False
        val = sum(vals) / len(vals) if vals else None
        # 고유는 굴림 범위가 있으면 "범위 아래쪽" 대신 지금 굴림 그대로를 최소로 (좋은 굴림 시세 보기)
        low = (val if q.rarity == "unique" else _floor(val)) if val else None
        q.filters.append(Filter(stats[0].id, _RANGE.sub(r"\1", body), "stat", tuple(s.id for s in stats),
                                low, enabled=on, avg=len(vals) > 1))


# ---------------------------------------------------------------- 요청 제한
@dataclass
class _Limit:
    max: int
    window: float
    hits: list[float] = field(default_factory=list)


class RateLimiter:
    """서버 헤더의 규칙(최대:기간:차단)을 따른다. 규칙을 알기 전에는 5초에 1번 (APT 기본값)."""

    def __init__(self) -> None:
        self.policies: dict[str, list[_Limit]] = {}
        self.blocked_until = 0.0

    def _limits(self, policy: str) -> list[_Limit]:
        return self.policies.setdefault(policy, [_Limit(1, 5.0)])

    def wait_time(self, policy: str, now: Optional[float] = None) -> float:
        now = time.monotonic() if now is None else now
        wait = max(0.0, self.blocked_until - now)
        for lim in self._limits(policy):
            lim.hits = [h for h in lim.hits if now - h < lim.window]
            if len(lim.hits) >= lim.max:
                wait = max(wait, lim.hits[-lim.max] + lim.window - now)
        return wait

    def record(self, policy: str, now: Optional[float] = None) -> None:
        now = time.monotonic() if now is None else now
        for lim in self._limits(policy):
            lim.hits.append(now)

    def update(self, policy: str, headers, now: Optional[float] = None) -> None:
        now = time.monotonic() if now is None else now
        rules = (headers.get("X-Rate-Limit-Rules") or "").split(",")
        new: list[_Limit] = []
        for rule in filter(None, (r.strip() for r in rules)):
            limits = (headers.get(f"X-Rate-Limit-{rule}") or "").split(",")
            states = (headers.get(f"X-Rate-Limit-{rule}-State") or "").split(",")
            for lim_s, st_s in zip(limits, states):
                try:
                    mx, win, _ = (int(x) for x in lim_s.split(":"))
                    count, _, blocked = (int(x) for x in st_s.split(":"))
                except ValueError:
                    continue
                if blocked:
                    self.blocked_until = max(self.blocked_until, now + blocked)
                old = next((l for l in self._limits(policy) if l.max == mx and l.window == win + 1), None)
                hits = [h for h in (old.hits if old else []) if now - h < win + 1]
                hits += [now] * max(0, count - len(hits))  # 서버가 센 횟수가 더 많으면 맞춘다
                new.append(_Limit(mx, win + 1.0, hits))  # 지연을 생각해 기간 1초 여유
        if new:
            self.policies[policy] = new
        if retry := headers.get("Retry-After"):
            try:
                self.blocked_until = max(self.blocked_until, now + float(retry))
            except ValueError:
                pass


class TooComplex(RuntimeError):
    """거래소가 조건이 많다고 거절 (로그인하지 않으면 한도가 낮다) — 카드에서 조건을 몇 개 끄면 된다."""


class RateLimited(Exception):
    def __init__(self, wait: float):
        super().__init__(f"{wait:.0f}s")
        self.wait = wait


@dataclass
class Listing:
    amount: float
    currency: str
    indexed: str
    seller: str
    ex: Optional[float] = None  # 엑잘 환산 (환율을 알 때)


@dataclass
class Result:
    total: int
    listings: list[Listing]
    url: str  # 브라우저로 같은 검색 열기
    unit_ex: Optional[float] = None  # 교환소: 1개 = 엑잘
    error: str = ""  # 검색 실패 이유 (화면 문구) — 카드는 조건을 고칠 수 있게 그대로 띄운다


def _http_get(url: str, data: Optional[bytes] = None, timeout: float = 8.0):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


class TradeClient:
    def __init__(self, realm: str, opener: Optional[Callable] = None):
        self.base = REALMS[realm]
        self.limiter = RateLimiter()
        self._cache: dict[str, tuple[float, Result]] = {}
        self._rates: dict[tuple[str, str], tuple[float, float]] = {}  # (리그, 화폐) → (시각, 1개 = 엑잘)
        self._ninja: dict[tuple[str, str], tuple[float, dict[str, float]]] = {}
        self._open = opener or self._urlopen

    @staticmethod
    def _urlopen(url: str, data: Optional[bytes]):
        req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=8.0) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def _call(self, policy: str, url: str, data: Optional[bytes] = None) -> dict:
        wait = self.limiter.wait_time(policy)
        if wait > MAX_WAIT:
            raise RateLimited(wait)
        if wait > 0:
            time.sleep(wait)
        self.limiter.record(policy)
        status, headers, body = self._open(url, data)
        self.limiter.update(policy, headers)
        if status == 429:
            raise RateLimited(max(1.0, self.limiter.blocked_until - time.monotonic()))
        d = json.loads(body or b"{}")
        if status >= 400 or "error" in d:
            msg = (d.get("error") or {}).get("message") or f"HTTP {status}"
            raise (TooComplex if "복잡" in msg or "too complex" in msg.lower() else RuntimeError)(msg)
        return d

    def search(self, league: str, query: Query) -> Result:
        if query.exchange:
            return self.exchange(league, query.exchange, query.exchange_group)
        body = query.body()
        key = json.dumps([league, body], ensure_ascii=False, sort_keys=True)
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_TTL:
            return hit[1]
        lg = urllib.parse.quote(league)
        d = self._call("search", f"{self.base}/api/trade2/search/poe2/{lg}",
                       json.dumps(body, ensure_ascii=False).encode("utf-8"))
        ids, qid = d.get("result", [])[:10], d.get("id", "")
        listings = []
        if ids:
            f = self._call("fetch", f"{self.base}/api/trade2/fetch/{','.join(ids)}?query={qid}")
            for r in f.get("result", []):
                if not r:
                    continue
                lst = r.get("listing", {})
                price = lst.get("price") or {}
                if price.get("amount"):
                    listings.append(Listing(float(price["amount"]), price.get("currency", ""), lst.get("indexed", ""),
                                            (lst.get("account") or {}).get("name", "")))
        res = Result(int(d.get("total", 0)), listings, f"{self.base}/trade2/search/poe2/{lg}/{qid}")
        self._cache[key] = (time.monotonic(), res)
        return res

    def _offers(self, league: str, want: str, status: str = "online") -> tuple[dict, list[float]]:
        """교환소: 엑잘을 내고 want 를 받는 매물 → 1개당 엑잘 (싼 순).
        보여 주는 검색(거래소에서 열기)은 온라인만 — 오프라인 매물은 살 수 없다 (2026-10-17 사용자 요청).
        환율 추정에만 오프라인까지 (status="any": 하드코어 리그는 온라인 매물이 거의 없다)."""
        lg = urllib.parse.quote(league)
        body = {"query": {"status": {"option": status}, "have": [BASE_CURRENCY], "want": [want]},
                "sort": {"have": "asc"}, "engine": "new"}
        d = self._call("exchange", f"{self.base}/api/trade2/exchange/poe2/{lg}", json.dumps(body).encode("utf-8"))
        per = []
        res = d.get("result") or {}
        for x in (res.values() if isinstance(res, dict) else res):
            for o in ((x or {}).get("listing") or {}).get("offers", [])[:1]:
                pay, get = o.get("exchange", {}).get("amount"), o.get("item", {}).get("amount")
                if pay and get:
                    per.append(float(pay) / float(get))
        return d, per[:10]

    def ninja(self, league: str, group: str = "Currency") -> dict[str, float]:
        """poe.ninja: 교환소 id → 1개 = 엑잘 (30분 캐시). 실패하면 빈 dict."""
        key = (league, group)
        hit = self._ninja.get(key)
        if hit and time.monotonic() - hit[0] < RATE_TTL:
            return hit[1]
        out: dict[str, float] = {}
        try:
            url = f"{NINJA}?league={urllib.parse.quote(league)}&type={urllib.parse.quote(NINJA_TYPE.get(group, group))}"
            status, _, body = self._open(url, None)
            d = json.loads(body or b"{}") if status == 200 else {}
            ex_per_div = float((d.get("core") or {}).get("rates", {}).get("exalted") or 0)
            if ex_per_div:
                out["divine"] = ex_per_div
                for line in d.get("lines", []):
                    if line.get("id") and line.get("primaryValue"):
                        out[line["id"]] = float(line["primaryValue"]) * ex_per_div
                out[BASE_CURRENCY] = 1.0
        except (OSError, ValueError, urllib.error.URLError):
            out = {}
        self._ninja[key] = (time.monotonic(), out)
        return out

    def exchange(self, league: str, want: str, group: str = "Currency") -> Result:
        key = json.dumps(["exchange", league, want])
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_TTL:
            return hit[1]
        url = f"{self.base}/trade2/exchange/poe2/{urllib.parse.quote(league)}"
        # poe.ninja 먼저: 교환소 API 는 로그인하지 않으면 Unauthorized 로 거절한다 (2026-12-30 카카오·공식 모두).
        # 예전에는 교환소를 먼저 불러 거기서 멈췄다 (바알 오브 시세 실패)
        unit, total = self.ninja(league, group).get(want), 0
        if unit is None:
            try:
                d, per = self._offers(league, want)
            except RuntimeError:
                d, per = {}, []
            total = int(d.get("total", 0))
            unit = statistics.median(per) if per else None
            if d.get("id"):
                url += f"/{d['id']}"
        if unit is not None:
            self._rates[(league, want)] = (time.monotonic(), unit)
        res = Result(total, [], url, unit)
        self._cache[key] = (time.monotonic(), res)
        return res

    def rate(self, league: str, currency: str) -> Optional[float]:
        """1 currency = ? 엑잘 (교환소 매물 중간값, 30분 캐시). 모르면 None."""
        if currency == BASE_CURRENCY:
            return 1.0
        if (v := self.ninja(league).get(currency)) is not None:
            return v
        hit = self._rates.get((league, currency))
        if hit and time.monotonic() - hit[0] < RATE_TTL:
            return hit[1]
        _, per = self._offers(league, currency, "any")
        if not per:
            return None
        unit = statistics.median(per)
        self._rates[(league, currency)] = (time.monotonic(), unit)
        return unit

    def add_rates(self, league: str, res: Result, limit: int = 3) -> None:
        """매물 가격에 엑잘 환산을 붙인다 (화폐 종류당 교환소 1번, 30분 캐시). 요청 제한이면 붙이지 않고 넘어간다."""
        seen: dict[str, Optional[float]] = {}
        for l in res.listings:
            if l.currency not in seen:
                if len(seen) >= limit + (BASE_CURRENCY in seen):
                    seen[l.currency] = None
                else:
                    try:
                        seen[l.currency] = self.rate(league, l.currency)
                    except (RateLimited, RuntimeError, OSError):
                        seen[l.currency] = None
            r = seen[l.currency]
            l.ex = l.amount * r if r is not None else None
        if res.listings and all(l.ex is not None for l in res.listings):
            # 거래소 정렬은 화폐 환산이 시세와 달라(1 카오스를 2 엑잘보다 싸게 봄) 엑잘 환산으로 다시 줄 세운다
            res.listings.sort(key=lambda l: l.ex)


def search_url(realm: str, league: str, query: Query) -> str:
    """지금 조건 그대로 거래소 검색 페이지 주소 (?q=). 카드에서 조건을 바꾼 뒤 다시 찾기 전에 ↗ 를 눌러도
    바뀐 조건으로 열리게 (검색 id 주소는 마지막으로 찾은 조건이다, 2026-10-19)."""
    lg = urllib.parse.quote(league)
    if query.exchange:
        return f"{REALMS[realm]}/trade2/exchange/poe2/{lg}"
    q = json.dumps(query.body(), ensure_ascii=False, separators=(",", ":"))
    return f"{REALMS[realm]}/trade2/search/poe2/{lg}?q={urllib.parse.quote(q)}"


def summary(res: Result) -> tuple[Optional[Listing], Optional[Listing], list[tuple[str, float, float, int]]]:
    """(최저, 중간, 화폐별 [(화폐, 최저, 최고, 개수)]). 엑잘 환산을 알면 add_rates 가 그 순서로 줄 세워 둔다."""
    if not res.listings:
        return None, None, []
    by: dict[str, list[float]] = {}
    for l in res.listings:
        by.setdefault(l.currency, []).append(l.amount)
    groups = [(cur, min(v), max(v), len(v)) for cur, v in by.items()]
    return res.listings[0], res.listings[len(res.listings) // 2], groups


def bait(res: Result) -> bool:
    """최저가가 중간 가격의 1/4 도 안 되면 미끼(낚시 매물)일 수 있다 (엑잘 환산을 알 때만)."""
    low, mid, _ = summary(res)
    return bool(low and mid and low.ex is not None and mid.ex and low.ex < mid.ex / 4)


def price_text(amount: float, currency: str, data: Optional[TradeData] = None, lang: str = "ko") -> str:
    name = CURRENCY_SHORT.get(lang, {}).get(currency) or (data.currency.get(currency) if data else "") or currency
    return f"{amount:g} {name}"


def ex_text(ex: float, lang: str = "ko") -> str:
    """엑잘 환산 표시: 10 이상은 정수, 그 아래는 소수 한 자리."""
    v = f"{ex:.0f}" if ex >= 10 else f"{ex:.1f}".rstrip("0").rstrip(".")
    return f"{v} {CURRENCY_SHORT[lang if lang in CURRENCY_SHORT else 'ko'][BASE_CURRENCY]}"
