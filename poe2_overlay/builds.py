"""게임 빌드 플래너(.build) 파일로 캐릭터 레벨/액트에 맞는 젬을 안내한다.

.build 는 JSON: {"name", "ascendancy", "skills": [{"id", "level_interval": [lo, hi],
"support_skills": [{"id", ...}]}], "passives", "inventory_slots", ...}
빌드 사이트에서 구간별로 받은 파일("Act 1 - [0.5.5] X", "Act 2 - [0.5.5] X", "Interludes - …",
"Early Endgame - …")은 같은 '묶음'으로 보고, 현재 액트에 맞는 파일을 자동으로 고른다.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from . import recommend

# 구간 접두어: "Act 1 & 2 (Pre-Ascend) - ", "Act 4 to Endgame - ", "Interludes - ", "LvL 1~42 - " ...
_STAGE = re.compile(
    r"^(?P<stage>Act \d+(?: ?& ?\d+)?(?: to Endgame)?(?: \([^)]*\))?|Interludes?|"
    r"(?:Budget|Early|Mid|Late|Uber|Crit)[ -]?Endgame|Endgame(?: \w+)?|Crit|Imported|"
    r"LvL \d+ ?~ ?\d+)\s+-\s+(?P<rest>.+)$", re.IGNORECASE)
FAMILY_KEY_LEN = 14  # 파일 이름이 잘려 저장되므로 앞부분으로 묶는다

# 직접 정한 이름 규칙: "<빌드 이름> <번호>. <구간>" (예: "젬링 유탄 1. Lv 1-42", "젬링 유탄 3. 엔드 초기",
# "쉴드 스미스 3. 액트 2 Lv 22+")
# 게임 목록에서 같은 빌드끼리 번호 순으로 모인다. 이름은 40바이트 안쪽 (게임이 잘라 저장한다).
_NUMBERED = re.compile(r"^(?P<family>.+?) (?P<n>\d+)\. (?P<stage>.+)$")
_STAGE_KO = {"엔드 초기": "Early Endgame", "엔드 풀라이프": "Early Endgame", "엔드 로우라이프": "Late Endgame", "엔드 중기": "Mid Endgame", "엔드 후기": "Late Endgame",
             "엔드 최종": "Uber Endgame", "엔드 치명": "Crit", "엔드 탱커": "Endgame Tankier",
             "엔드": "Endgame", "막간": "Interludes", "액트 올인원": "All-In-One", "액트 4 이후": "Act 4 to Endgame",
             "엔드 고투자": "Uber Endgame", "엔드 최상급": "Uber Endgame", "엔드 비치명": "Endgame Non-Crit"}


def _numbered_stage(text: str) -> str:
    """'Lv 1-42' → 'LvL 1~42', '액트 1' → 'Act 1', '엔드 초기' → 'Early Endgame'. 모르면 그대로."""
    t = re.sub(r"\s*\([^)]*\)$", "", text.strip())  # 끝의 (메모)는 구간 판단에서 뺀다: "액트 1-2 (전직 전)"
    if m := re.fullmatch(r"[Ll]v\.? ?(\d+) ?(?:[-~] ?(\d+))?(\+)?", t):  # "Lv 29-58+", "Lv 60+" 는 끝까지
        if m[2] or m[3]:
            return f"LvL {m[1]}~{100 if m[3] else m[2]}"
    if m := re.fullmatch(r"액트 (\d+) 이후", t):
        return f"Act {m[1]} to Endgame"
    if m := re.fullmatch(r"액트 (\d+(?: ?[-~] ?\d+)?)(?: [Ll]v\.? ?(\d+) ?(?:[-~] ?(\d+)|\+))?", t):
        act = "Act " + m[1].replace("-", " & ").replace("~", " & ")
        return f"{act} (LvL {m[2]}~{m[3] or 100})" if m[2] else act  # "액트 2 Lv 22+" → 액트 2 중 22레벨부터
    if t not in _STAGE_KO and t.startswith("엔드 "):  # 모르는 엔드게임 변형도 엔드게임 구간으로
        return f"Endgame {t[3:]}"
    return _STAGE_KO.get(t, t)


@dataclass
class Gem:
    id: str
    lo: int
    hi: int
    supports: list[str] = field(default_factory=list)


@dataclass
class BuildFile:
    path: Path
    name: str
    ascendancy: str
    stage: str
    family: str
    gems: list[Gem]
    label: str = ""  # 화면 표시용 묶음 이름 (잘리지 않은 뒷부분)
    version: str = ""  # 빌드가 맞춘 게임 버전 ("0.5.5"): 원래 이름의 [0.5.5] 또는 등록 때 적어 둔 것
    asc_nodes: list[str] = field(default_factory=list)  # 계획의 전직 노드 ID (파일 순서 — 찍는 순서라는 보장은 없다, asc_order)
    gear: list = field(default_factory=list)  # 🧩 부위별 추천 장비 [recommend.Rec]
    asc_sets: dict[str, list[int]] = field(default_factory=dict)  # 무기 세트 전용 전직 노드 → 세트 번호 (다재다능한 대가)

    @property
    def acts(self) -> set[str]:
        """이 구간이 맡는 액트 라벨 (guide.act_label 형식)."""
        s = self.stage.lower()
        if not s:
            return set()
        if s.startswith("act"):
            nums = [int(n) for n in re.findall(r"\d+", s.split("(")[0])]
            out = {f"액트 {n}" for n in range(min(nums), max(nums) + 1)} if nums else set()
            if "endgame" in s:  # "Act 4 to Endgame": 1.0 은 액트 5·6, 0.x 는 막간까지
                out |= {f"액트 {n}" for n in range(max(nums or [1]), 7)} | {"막간 1", "막간 2", "막간 3", "엔드게임"}
            return out
        if s.startswith("interlude"):
            return {"막간 1", "막간 2", "막간 3"}
        if "endgame" in s or s in ("crit", "imported"):
            return {"엔드게임"}
        return set()

    @property
    def pre_ascend(self) -> bool:
        """1차 전직 전용 구간: 이름에 "(전직 전)" 또는 원문 "(Pre-Ascend)"."""
        return "전직 전" in self.name or "pre-ascend" in (self.stage + self.name).lower()

    @property
    def levels(self) -> Optional[tuple[int, int]]:
        m = re.search(r"lvl (\d+) ?~ ?(\d+)", self.stage.lower())
        return (int(m[1]), int(m[2])) if m else None

    @property
    def order(self) -> int:
        """엔드게임 변형이 여러 개면 입문용부터."""
        s = self.stage.lower()
        for i, k in enumerate(("early", "budget", "mid", "late", "crit", "uber")):
            if s.startswith(k):
                return i
        return 0 if s.startswith(("act", "interlude", "lvl")) or s == "endgame" else 9  # 그냥 'Endgame' 은 기본 엔드게임


def load_build(path: Path) -> Optional[BuildFile]:
    try:
        d = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None
    name = d.get("name") or path.stem
    if name.lower().startswith("unnamed"):  # poe.ninja 내보내기 등
        name = path.stem
    if n := _NUMBERED.match(name.replace("�", "").strip()):
        fam = n["family"].strip()
        gems = _gems(d)
        return BuildFile(path, name, game_ascendancy(d.get("ascendancy", "")), _numbered_stage(n["stage"]), fam, gems, fam,
                         asc_nodes=_asc_nodes(d), gear=recommend.from_build(d), asc_sets=_asc_sets(d))
    m = _STAGE.match(name)
    stage, rest = (m["stage"], m["rest"]) if m else ("", name)
    gems = _gems(d)
    rest = rest.replace("�", "").strip()  # 게임이 잘라 저장한 파일 이름의 깨진 글자
    name = name.replace("�", "").strip()
    return BuildFile(path, name, game_ascendancy(d.get("ascendancy", "")), stage, rest[:FAMILY_KEY_LEN].strip(), gems, rest,
                     asc_nodes=_asc_nodes(d), gear=recommend.from_build(d), asc_sets=_asc_sets(d))


def _asc_nodes(d: dict) -> list[str]:
    out = []
    for p in d.get("passives", []) or []:
        i = p.get("id", "") if isinstance(p, dict) else ""
        # 시작 노드(Ascendancy…Start)는 찍는 노드가 아니라 로그에도 안 나온다
        if i.startswith("Ascendancy") and not re.search(r"Start_?$", i) and i not in out:
            out.append(i)
    return out


def _asc_sets(d: dict) -> dict[str, list[int]]:
    """무기 세트 전용으로 찍는 전직 노드 → 세트 번호들 (무기 숙련: 파탄 → [1])."""
    out: dict[str, list[int]] = {}
    for p in d.get("passives", []) or []:
        if isinstance(p, dict) and str(p.get("id", "")).startswith("Ascendancy") and isinstance(p.get("weapon_set"), int):
            sets = out.setdefault(p["id"], [])
            if p["weapon_set"] not in sets:
                sets.append(p["weapon_set"])
    return {k: sorted(v) for k, v in out.items()}


def skill_sets(rows: dict, build_name: str, gems: list[Gem]) -> list[tuple[str, int]]:
    """스킬별 무기 세트 → [(젬 ID, 세트)], 지금 쓰는 젬만 적힌 순서대로. .build 에는 칸이 없어 묶음 정보에 적는다:
    "weapon_sets": {구간 이름 또는 "*": {"SkillGemEviscerate": 2}}."""
    if not isinstance(rows, dict):
        return []
    want = rows.get(build_name) or rows.get("*")
    now = {g.id.rpartition("/")[2]: g.id for g in gems}
    return [(now[k], v) for k, v in want.items() if k in now and isinstance(v, int)] if isinstance(want, dict) else []


def _gems(d: dict) -> list[Gem]:
    gems = []
    for s in d.get("skills", []) or []:
        lo, hi = (s.get("level_interval") or [1, 100])[:2]
        gems.append(Gem(s.get("id", ""), int(lo), int(hi),
                        [x.get("id", "") for x in s.get("support_skills", []) or []]))
    return gems


def scan(folder: Path) -> list[BuildFile]:
    if not folder.is_dir():
        return []
    out = [b for p in sorted(folder.glob("*.build")) if (b := load_build(p))]
    meta = load_meta(folder)
    for b in out:
        b.version = (meta.get(b.family) or {}).get("version") or version_of(b.name)
    return out


def families(builds: list[BuildFile]) -> dict[str, list[BuildFile]]:
    out: dict[str, list[BuildFile]] = {}
    for b in builds:
        out.setdefault(b.family, []).append(b)
    for files in out.values():  # 묶음 이름은 가장 긴(덜 잘린) 것으로
        label = max((f.label for f in files), key=len)
        for f in files:
            f.label = label
    return out


def family_of(builds: list[BuildFile], build_name: str) -> Optional[str]:
    """게임 설정 active_builds 의 빌드 이름 → 묶음."""
    for b in builds:
        if b.name == build_name or b.path.stem == build_name:
            return b.family
    return None


# 레벨업 줄의 직업 이름 → .build 의 ascendancy 앞부분 (전직 이름은 tracker.ASCENDANCY_KO 로 되짚는다)
CLASS_IDS = {"워리어": "Warrior", "머서너리": "Mercenary", "레인저": "Ranger", "헌트리스": "Huntress",
             "위치": "Witch", "소서리스": "Sorceress", "몽크": "Monk", "드루이드": "Druid",
             "듀얼리스트": "Duelist", "쉐도우": "Shadow"}  # 1.0 새 직업 (빌드 파일 직업 ID 는 출시 후 확인)


def family_for_class(builds: list[BuildFile], cls: str) -> Optional[str]:
    """직업(또는 전직)이 맞는 빌드 묶음이 딱 하나면 그 묶음."""
    from .tracker import ASCENDANCY_EN, ASCENDANCY_KO
    ids = [k for names in (ASCENDANCY_KO, ASCENDANCY_EN) for k, v in names.items() if v == cls]  # 전직 이름이면 정확히
    prefix = CLASS_IDS.get(cls) or (cls if cls in CLASS_IDS.values() else None)  # 한국어·영어 클라이언트
    fams = {b.family for b in builds
            if b.ascendancy and (b.ascendancy in ids or (prefix and b.ascendancy.startswith(prefix)))}
    return fams.pop() if len(fams) == 1 else None


def pick_stage(files: list[BuildFile], act: str, level: int,
               ascended: Optional[bool] = None) -> Optional[BuildFile]:
    """현재 액트(없으면 레벨)에 맞는 구간 파일. 맞는 게 없으면 가장 가까운 앞 구간.
    ascended: 1차 전직 여부(로그로 안다). 전직 전이면 "(전직 전)" 구간을 우선, 전직 후면 뺀다."""
    if not files:
        return None
    if ascended is not None and any(b.pre_ascend for b in files):
        same_act = [b for b in files if act in b.acts]
        pre = [b for b in same_act if b.pre_ascend]
        if not ascended and pre:
            return pre[0]
        if ascended and len(pre) < len(same_act):
            files = [b for b in files if not b.pre_ascend]
    def off_level(b: BuildFile) -> bool:  # 같은 액트 파일이 레벨로 나뉜 경우 (액트 2 Lv 1-21 / Lv 22+)
        return bool(b.levels) and not b.levels[0] <= level <= b.levels[1]

    by_act = sorted((b for b in files if act in b.acts), key=lambda b: (off_level(b), b.order, len(b.acts)))
    if by_act:
        return by_act[0]
    by_lvl = [b for b in files if b.levels and b.levels[0] <= level <= b.levels[1]]
    if by_lvl:
        return by_lvl[0]
    return files[0] if len(files) == 1 else sorted(files, key=lambda b: (b.levels or (0, 0))[0])[0]


# ---------------------------------------------------------------- 받은 빌드 zip 정리·등록
# 빌드 사이트(Mobalytics 등)의 "Download Build File" 은 구간마다 .build 하나씩 든 zip 을 준다.
# 파일 안 이름은 "<구간> - <빌드 제목>" 을 40자에서 자른 것 ("Act 4 - Hollow Form Temp Swap - [0.5.5] ").
# 이것을 "<빌드 이름> 01. 액트 1" 처럼 구간 순서대로 번호를 붙여 빌드 플래너 폴더에 넣는다 (게임 목록에서 모이게).
META_FILE = "saegida_builds.json"  # 빌드 플래너 폴더에 두는 묶음 정보 (게임 버전 등, 게임은 .build 만 읽는다)
BACKUP_DIR = "BuildPlanner 새기다 백업"  # 같은 이름 묶음을 다시 등록할 때 옛 파일을 옮겨 두는 곳 (빌드 플래너 옆, 지우지 않는다)
_VERSION = re.compile(r"\[(?:POE ?2 )?(\d+\.\d+(?:\.\d+)?[a-z]?)\]|^(\d+\.\d+(?:\.\d+)?[a-z]?)\s", re.IGNORECASE)
_ACT_LEVEL = {1: 1, 2: 15, 3: 29, 4: 42, 5: 55, 6: 62}  # 액트 시작 레벨 (구간 이름이 액트·레벨로 섞여 있을 때 순서)


@dataclass
class ImportItem:
    data: dict  # .build JSON
    variant: str  # 원래 구간 이름 ("Act 4 - Hollow Form Temp Swap")
    label: str = ""  # 한국어 구간 ("액트 4")
    key: tuple = ()  # 정렬 순서
    name: str = ""  # 새 이름 ("낙뢰 몽크 04. 액트 4")
    attributes: dict = field(default_factory=dict)  # 능력치 노드 선택 수 (Maxroll 만, .build 에는 칸이 없어 묶음 정보에)
    gear: list = field(default_factory=list)  # 추천 장비 (Maxroll 만, recommend.from_maxroll)


@dataclass
class ImportPlan:
    title: str  # 빌드 제목 (zip 이름 등)
    version: str  # "0.5.5", 모르면 ""
    items: list[ImportItem]
    family: str = ""

    @property
    def names(self) -> list[str]:
        return [i.name for i in self.items]


_PATCH = re.compile(r"Web root: \S*/patch/(\d+(?:\.\d+)+)/")


def patch_version(line: str) -> str:
    """게임 로그의 패치 서버 주소 → 게임 버전. 'Web root: …/patch/0.5.5.4.2/' → '0.5.5'.
    0.5.5 전까지는 앞자리가 4 였다 ('4.5.4.11' = 0.5.4, '4.1.0.10.2' = 0.1.0) → 0 으로 읽는다."""
    m = _PATCH.search(line)
    if not m:
        return ""
    parts = m[1].split(".")[:3]
    if parts[0] == "4" and len(parts) == 3:
        parts[0] = "0"
    return ".".join(parts)


def outdated(build_ver: str, game_ver: str) -> bool:
    """빌드가 맞춘 게임 버전이 지금 게임보다 큰 단계(0.5 → 1.0 등, 앞 두 자리) 앞이면 True. 모르면 False."""
    def key(v: str):
        nums = re.findall(r"\d+", v)[:2]
        return tuple(int(n) for n in nums) if len(nums) == 2 else None
    b, g = key(build_ver), key(game_ver)
    return bool(b and g and b < g)


def version_of(*texts: str) -> str:
    for s in texts:
        if m := _VERSION.search(s or ""):
            return m[1] or m[2]
    return ""


def _variant(name: str, title: str) -> str:
    """'<구간> - <제목>'(40자에서 잘림) → 구간. 제목을 모르면 ' - [' 앞까지."""
    name = name.strip()
    tail = " - " + title if title else ""
    for i in range(1, len(name)):
        if tail and tail.startswith(name[i:].rstrip()) and len(name[i:].rstrip()) >= 3:
            return name[:i].strip()
    if (j := name.find(" - [")) > 0:
        return name[:j].strip()
    return name


def stage_label(variant: str) -> tuple[tuple, str]:
    """원래 구간 이름 → (정렬 순서, 한국어 구간 이름). 한국어 이름은 _numbered_stage 가 다시 읽을 수 있는 말로."""
    s = " ".join(variant.replace("\ufffd", "").split())  # "lvl  6-14" (Fubgun 1.0: 띄어쓰기 두 칸) → 레벨 구간으로 읽히게
    low = s.lower()
    # 한국어 사이트로 받은 파일: "1장 - <제목>", "4장 - 엔드게임", "초반 엔드게임", "엔드게임 (로우 라이프)",
    # "맵핑 시작 (1~5티어)" (Mobalytics 1.0, 2026-12-14). 이름은 40바이트에서 잘려 깨진 글자(\ufffd)가 붙는다.
    if m := re.match(r"^(\d+)장", s):
        a = int(m[1])
        return (0, _ACT_LEVEL.get(a, a * 10), 0), f"액트 {a}" + (" 이후" if "엔드게임" in s[m.end():] else "")
    if s.startswith("막간"):
        return (1, 0, 0), "막간"
    if any(k in s for k in ("엔드게임", "맵핑", "초반", "중반", "후반")):
        for i, (keys, ko) in enumerate(((("초반", "맵핑 시작"), "엔드 초기"), (("중반",), "엔드 중기"),
                                        (("후반",), "엔드 후기"), (("로우 라이프", "로우라이프"), "엔드 로우라이프"))):
            if any(k in s for k in keys):
                return (2, i, 0), ko
        return (2, -1, 0), "엔드"
    if m := re.match(r"^act (\d+)(?: ?(?:&|-|~|to) ?(\d+))?", low):
        a, b = int(m[1]), int(m[2]) if m[2] else None
        label = f"액트 {a}-{b}" if b else f"액트 {a}"
        if "to endgame" in low or "+" in low[m.end():m.end() + 2]:
            label = f"액트 {a} 이후"
        if "pre-ascend" in low or "pre ascend" in low:
            label += " (전직 전)"
        return (0, _ACT_LEVEL.get(a, a * 10), 0), label
    if m := re.match(r"^(?:level|lvl|lv)\.? ?(\d+) ?(?:[-~] ?(\d+))?(\+)?", low):
        if m[2] or m[3]:
            return (0, int(m[1]), 1), f"Lv {m[1]}" + (f"-{m[2]}" if m[2] else "") + ("+" if m[3] else "")
    if low.startswith("interlude"):
        return (1, 0, 0), "막간"
    if any(k in low for k in ("endgame", "end game", "midgame", "crit", "investment", "mirror", "early", "mid",
                              "late", "uber", "tank")):
        note = ""
        if "chaos inoculation" in low or re.search(r"\bci\b", low):
            note = " (CI)"
        elif "budget" in low:
            note = " (저예산)"
        for i, (keys, ko) in enumerate((
                (("early",), "엔드 초기"), (("mid",), "엔드 중기"), (("late",), "엔드 후기"),
                (("non-crit", "non crit"), "엔드 비치명"), (("crit",), "엔드 치명"), (("tank",), "엔드 탱커"),
                (("high investment", "expensive", "uber"), "엔드 고투자"), (("mirror",), "엔드 최상급"))):
            if any(k in low for k in keys):
                return (2, i, 0), ko + note
        return (2, -1 if not note else 2, 0), "엔드" + note
    return (3, 0, 0), s.split(" - ")[0][:24]  # "스릴스틸 버전 - 1.0 방패 벽 + …" → 앞부분만


def suggest_family(title: str) -> str:
    """빌드 제목 → 묶음 이름 후보: 버전·'League Starter…' 같은 꼬리를 뗀다."""
    t = _VERSION.sub("", title).strip(" -")
    t = re.split(r"\s+-\s+|\s*\((?:level|lvl)[^)]*\)", t, maxsplit=1, flags=re.IGNORECASE)[0]
    t = re.sub(r"\s*(league ?starter|leveling guide|levelling|leveling|starter)\b.*$", "", t, flags=re.IGNORECASE)
    return " ".join(t.split()).strip(" -") or title.strip()


def game_ascendancy(value: str) -> str:
    """빌드 파일의 전직 값 → 게임 ID. Mobalytics 1.0 일부 파일은 'master-at-arms' 처럼 웹 주소 이름을 넣는다
    (같은 사이트의 다른 빌드는 'Shadow2'). 게임 ID 면 그대로."""
    from .tracker import ASCENDANCY_EN
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    for gid, name in ASCENDANCY_EN.items():
        if slug == re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"):
            return gid
    return value


def read_bundle(path: Path) -> ImportPlan:
    """zip(구간별 .build) 또는 .build 하나 → 등록 계획 (이름은 아직 없음)."""
    import zipfile
    raw: list[tuple[str, bytes]] = []
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            raw = [(n, z.read(n)) for n in z.namelist() if n.lower().endswith(".build")]
    else:
        raw = [(path.name, path.read_bytes())]
    title = path.stem
    items = []
    for fname, b in raw:
        try:
            d = json.loads(b.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError):
            continue
        if not isinstance(d, dict) or not ("skills" in d or d.get("passives")):  # 패시브만 있는 구간도 (엔드 트리)
            continue
        if d.get("ascendancy"):
            d["ascendancy"] = game_ascendancy(d["ascendancy"])
        name = d.get("name") or Path(fname).stem
        var = _variant(name, title if path.suffix.lower() == ".zip" else "")
        key, label = stage_label(var)
        items.append(ImportItem(d, var, label, key))
    items.sort(key=lambda i: (i.key, i.variant))
    return ImportPlan(title, version_of(title, *(i.data.get("name", "") for i in items)), items)


_LABEL_EN = (("액트 ", "Act "), (" 이후", " to Endgame"), (" (전직 전)", " (Pre-Ascend)"), ("막간", "Interludes"),
             ("엔드 초기", "Early Endgame"), ("엔드 중기", "Mid Endgame"), ("엔드 후기", "Late Endgame"),
             ("엔드 비치명", "Endgame Non-Crit"), ("엔드 치명", "Crit Endgame"), ("엔드 탱커", "Endgame Tankier"),
             ("엔드 고투자", "Uber Endgame"), ("엔드 최상급", "Uber Endgame Mirror"), ("(저예산)", "(Budget)"),
             ("엔드", "Endgame"))


def name_plan(plan: ImportPlan, family: str, start: int = 1, lang: str = "ko") -> ImportPlan:
    """구간 순서대로 '<묶음> 01. <구간>' (start: 이어 붙일 때 첫 번호). 같은 구간 이름이 겹치면 원래 구간 이름을 덧붙인다.
    lang="en": 구간 이름을 영어로 ("Act 1", "Early Endgame") — 영어 이름도 구간 판단(_numbered_stage)에 그대로 맞는다."""
    plan.family = family.strip()
    seen: dict[str, int] = {}
    for it in plan.items:
        seen[it.label] = seen.get(it.label, 0) + 1
    for n, it in enumerate(plan.items, start):
        label = it.label if seen[it.label] == 1 or it.label == it.variant[:24] else f"{it.label} {it.variant[:16]}"
        if lang == "en":
            for ko, en in _LABEL_EN:
                label = label.replace(ko, en)
        it.name = f"{plan.family} {n:02d}. {label}"
    return plan


def family_files(folder: Path, family: str) -> list[Path]:
    """폴더에 이미 있는 같은 묶음(번호 붙은 이름) 파일."""
    out = []
    for p in folder.glob("*.build"):
        if (m := _NUMBERED.match(p.stem)) and m["family"].strip() == family:
            out.append(p)
    return sorted(out)


def next_number(folder: Path, family: str) -> int:
    """같은 묶음에 이어 붙일 때 첫 번호 (레벨링 zip + 엔드게임 zip 을 한 묶음으로)."""
    nums = [int(m["n"]) for p in family_files(folder, family) if (m := _NUMBERED.match(p.stem))]
    return max(nums) + 1 if nums else 1


_UNIQUE_GEM = re.compile(r"/Unique(SkillGem[A-Za-z]+)$")


def craftable_skills(skills: list) -> list:
    """고유 아이템이 주는 판(UniqueSkillGemHeraldOfAsh) → 미가공 젬으로 만드는 일반 젬(SkillGemHeraldOfAsh).
    고유 판이면 게임이 미가공 젬 추천에 띄우지 않는다 (2027-01-01 키타바 방패벽 HC 01).
    일반 젬이 같은 구간에 따로 있으면 일부러 둘 다 쓰는 것이라 그대로 둔다."""
    have = {s.get("id") for s in skills if isinstance(s, dict)}
    out = []
    for s in skills:
        if isinstance(s, dict) and (new := _UNIQUE_GEM.sub(r"/\1", str(s.get("id", "")))) not in have:
            s = {**s, "id": new}
        out.append(s)
    return out


def apply_import(plan: ImportPlan, folder: Path, now: str, append: bool = False) -> tuple[list[Path], list[Path]]:
    """빌드 플래너 폴더에 쓴다. append 가 아니면 같은 묶음의 옛 파일은 옆 폴더 BuildPlanner 새기다 백업/<now>/ 로
    옮긴다 (지우지 않음). 반환: (새 파일, 옮긴 옛 파일)."""
    old = [] if append else family_files(folder, plan.family)
    moved = []
    if old:
        dest = folder.parent / BACKUP_DIR / now
        dest.mkdir(parents=True, exist_ok=True)
        for p in old:
            target = dest / p.name
            p.replace(target)
            moved.append(target)
    written = []
    for it in plan.items:
        d = dict(it.data)
        d["name"] = it.name
        if isinstance(d.get("skills"), list):
            d["skills"] = craftable_skills(d["skills"])
        out = folder / f"{_safe(it.name)}.build"
        out.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        written.append(out)
    meta = load_meta(folder)
    prev = meta.get(plan.family, {}) if append else {}
    meta[plan.family] = prev | {k: v for k, v in (("version", plan.version), ("title", plan.title),
                                           ("author", plan.items[0].data.get("author", "") if plan.items else ""),
                                           ("link", plan.items[0].data.get("link", "") if plan.items else ""),
                                           ("imported", now)) if v}
    for key in ("attributes", "gear"):
        if new := {it.name: getattr(it, key) for it in plan.items if getattr(it, key)}:
            meta[plan.family][key] = (meta[plan.family].get(key, {}) if append else {}) | new
    save_meta(folder, meta)
    return written, moved


def _safe(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def load_meta(folder: Path) -> dict:
    try:
        d = json.loads((folder / META_FILE).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_meta(folder: Path, meta: dict) -> None:
    (folder / META_FILE).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


def is_build_zip(path: Path) -> bool:
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            return any(n.lower().endswith(".build") for n in z.namelist())
    except (OSError, zipfile.BadZipFile):
        return False


# ---------------------------------------------------------------- 젬 이름
def _norm(name: str) -> str:
    """Window Of Opportunity / Uul-Netol's Embrace 처럼 표기가 조금 달라도 같게."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _english(gem_id: str) -> str:
    last = gem_id.rsplit("/", 1)[-1]
    last = re.sub(r"^(SkillGem|SupportGem)", "", last)
    roman = {"Two": " II", "Three": " III", "Four": " IV"}
    for k, v in roman.items():
        if last.endswith(k):
            last = last[: -len(k)] + v
            break
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", last).strip()


class GemNames:
    """젬 ID → 게임 검색용 한국어 이름.

    1) 보정 파일 names (게임에서 직접 확인) 2) 거래소 데이터(표시 영어 이름 → 한국어)
    3) 레임 가이드 이름 사전 4) 없으면 영어 이름 + 표시.
    빌드 파일의 ID 는 게임 내부 이름이라 표시 이름과 다를 수 있어(Scattershot → Multishot) 보정 파일 ids 로 바꾼다.
    """

    def __init__(self, mapping: Optional[dict[str, str]] = None):
        self.map = mapping or {}  # 레임: 소문자 영어 이름 / 젬 ID 끝부분 → 한국어
        self.trade: dict[str, str] = {}  # 거래소: 표시 영어 이름(등급 포함) → 한국어
        self.ids: dict[str, str] = {}  # 내부 이름 → 표시 영어 이름
        self.names: dict[str, str] = {}  # 게임에서 확인한 한국어 (소문자 영어 키)
        self.patch: dict[str, str] = {}  # 패치 노트 이름 (거래소에 아직 없는 새 스킬, 영어 짝은 추정)
        self.game: dict[str, dict] = {}  # 게임 데이터: 내부 ID 끝부분 → {"en", "ko"} (가장 정확)
        self.pob: dict[str, dict] = {}  # 내부 ID 끝부분 → {"name": 표시 영어 이름(등급 포함), "spirit": bool}
        self.unknown_mark = ""  # 한국어 이름을 모를 때 영어 이름 뒤에 붙일 표시

    @staticmethod
    def _read(path: Optional[Path]) -> dict:
        try:
            return json.loads(path.read_text(encoding="utf-8")) if path and path.is_file() else {}
        except (OSError, ValueError):
            return {}

    @classmethod
    def load(cls, folder: Optional[Path], overrides: Optional[Path] = None,
             trade: Optional[Path] = None, pob: Optional[Path] = None, game: Optional[Path] = None) -> "GemNames":
        """folder: 레임 가이드 pob_leveling (gems_ko.json, ko_names.json)."""
        mapping: dict[str, str] = {}
        if folder and folder.is_dir():
            for en, ko in (cls._read(folder / "ko_names.json").get("gems") or {}).items():
                mapping[en.lower()] = ko
            for key, v in cls._read(folder / "gems_ko.json").items():
                if isinstance(v, dict) and v.get("name"):
                    mapping[key.rsplit("/", 1)[-1]] = v["name"]
        names = cls(mapping)
        ov = cls._read(overrides)
        names.ids = {k.lower(): v for k, v in (ov.get("ids") or {}).items()}
        names.names = {k.lower(): v for k, v in (ov.get("names") or {}).items()}
        names.patch = {k.lower(): v for k, v in (ov.get("patch_note_names") or {}).items()}  # 1.0 새 스킬 (확인 전)
        names.trade = dict(cls._read(trade).get("names") or {})
        names.trade.update({_norm(k): v for k, v in names.trade.items()})  # 대소문자·기호가 달라도 찾게
        names.pob = dict(cls._read(pob).get("ids") or {})
        names.game = dict(cls._read(game).get("ids") or {})
        names.unknown_mark = " (한글명 미확인)"
        return names

    def spirit(self, gem_id: str) -> bool:
        """미가공 정신력 젬으로 만드는 젬인지: POB 표(gemType Buff), 없으면 이름으로. 소환수 젬은 스킬 젬."""
        if (e := self.pob.get(gem_id.rsplit("/", 1)[-1])) is not None:
            return bool(e.get("spirit"))
        return is_spirit(gem_id)

    english = False  # 영어 화면: 게임 표시 영어 이름 그대로

    def _english_name(self, gem_id: str) -> str:
        last = gem_id.rsplit("/", 1)[-1]
        if (g := self.game.get(last)) is not None and "{" not in g["en"]:
            if "PlayerDefault" in last:
                return f"Default attack: {g['en']} (not a gem)"
            return f"Ascendancy skill: {g['en']}" if last.startswith("SkillGemAscendancy") else g["en"]
        if (e := self.pob.get(last)) is not None:
            return e["name"]
        if "PlayerDefault" in last:
            return "Default attack (not a gem)"
        if last.startswith("SkillGemAscendancy"):
            return f"Ascendancy skill: {_english(gem_id).removeprefix('Ascendancy ')}"
        m = re.match(r"^(.*?)( (?:II|III|IV))?$", _english(gem_id))
        return self.ids.get(m[1].lower(), m[1]) + (m[2] or "")

    def __call__(self, gem_id: str) -> str:
        if self.english:
            return self._english_name(gem_id)
        last = gem_id.rsplit("/", 1)[-1]
        if (g := self.game.get(last)) is not None and "{" not in g["ko"]:  # 게임 데이터 (게임에서 확인한 보정이 있으면 그쪽)
            ko = self.names.get(g["en"].lower()) or g["ko"]
            if "PlayerDefault" in last:  # 무기 기본 공격: 젬이 아니라 검색할 필요 없음
                return f"기본 공격: {ko} (젬 아님)"
            if last.startswith("SkillGemAscendancy"):  # 전직 노드가 주는 스킬
                return f"전직 스킬: {ko}"
            return ko
        if (e := self.pob.get(gem_id.rsplit("/", 1)[-1])) is not None:  # 내부 ID → 표시 이름 (POB)
            shown = e["name"]
            if ko := self.names.get(shown.lower()):
                return ko
            for key in (shown, _norm(shown), _norm(shown + " I")):
                if ko := self.trade.get(key):
                    return ko
        last = gem_id.rsplit("/", 1)[-1]
        if "PlayerDefault" in last:  # 무기 기본 공격: 젬이 아니라 검색할 필요 없음
            return "기본 공격 (젬 아님)"
        if last.startswith("SkillGemAscendancy"):  # 전직 노드가 주는 스킬
            return f"전직 스킬: {_english(gem_id).removeprefix('Ascendancy ')}"
        en = _english(gem_id)
        m = re.match(r"^(.*?)( (?:II|III|IV))?$", en)
        base, tier = m[1], m[2] or ""
        shown = self.ids.get(base.lower(), base)  # 게임 표시 영어 이름
        if ko := self.names.get(shown.lower()) or self.names.get(base.lower()):
            return ko + tier
        for key in ((f"{shown}{tier}",) if tier else (shown, f"{shown} I")):
            if ko := self.trade.get(key):
                return ko
        if ko := self.map.get(gem_id.rsplit("/", 1)[-1]):
            return ko
        if ko := self.map.get(en.lower()):
            return ko
        if ko := self.map.get(base.lower()):
            return ko + tier
        if ko := self.patch.get(shown.lower()):  # 1.0 새 스킬: 거래소·POB 에 아직 없으면 패치 노트 이름
            return ko + tier
        return shown + tier + self.unknown_mark

@dataclass
class GemPlan:
    build: BuildFile
    now: list[Gem]
    upcoming: list[Gem]  # 아직 레벨이 안 되는 젬 (가까운 순)
    unlocked_at: list[Gem]  # 정확히 이 레벨에 새로 쓰게 되는 젬
    asc: list = field(default_factory=list)  # 🎓 전직 계획 [(표시 이름, 찍었나)] — asc_plan
    asc_ordered: bool = False  # asc 가 찍는 순서인가 (Maxroll 로 등록한 빌드만). 아니면 남은 노드 목록일 뿐
    attrs: dict = field(default_factory=dict)  # 💪 능력치 노드 선택 수 {'str': n, ...} (Maxroll 로 등록한 빌드만)
    sets: list = field(default_factory=list)  # ⚔ 스킬별 무기 세트 [(젬 ID, 세트)] — skill_sets


def plan(build: BuildFile, level: int) -> GemPlan:
    now = [g for g in build.gems if g.lo <= level <= g.hi]
    upcoming = sorted((g for g in build.gems if g.lo > level), key=lambda g: g.lo)
    return GemPlan(build, now, upcoming, [g for g in build.gems if g.lo == level])


# ---------------------------------------------------------------- 미가공 젬 도우미
_UNCUT = re.compile(r"미가공 (스킬|보조|정신력) 젬|Uncut (Skill|Support|Spirit) Gem")
_UNCUT_KIND = {"스킬": "skill", "보조": "support", "정신력": "spirit",
               "Skill": "skill", "Support": "support", "Spirit": "spirit"}
_UNCUT_LEVEL = (re.compile(r"\((\d+)레벨\)"), re.compile(r"\(Level (\d+)\)"),
                re.compile(r"^(?!아이템)(?:젬 )?레벨: ?(\d+)", re.M), re.compile(r"^(?!Item)Level: ?(\d+)", re.M))
# 정신력(지속 효과) 젬: 빌드 파일에는 종류가 없어서 이름으로 가린다
SPIRIT_HINTS = ("Herald", "Attrition", "Archmage", "Berserk", "Banner", "Invocation", "Ghost Dance", "Grim Feast",
                "Iron Ward", "Magma Barrier", "Mana Remnants", "Wind Dancer", "Scavenged Plating", "Presence",
                "Alchemist's Boon", "Arctic Armour", "Trinity", "Raging Spirits", "Sacrifice", "Time Of Need",
                "Combat Frenzy", "Charge Infusion", "Elemental Conflux", "Convalescence", "Plague Bearer",
                "Siphon Elements", "Lingering Illusion", "Cast On", "Blink", "Shard Scavenger")


def parse_uncut(text: str) -> Optional[tuple[str, int]]:
    """클립보드의 미가공 젬 → (skill|support|spirit, 레벨). 레벨을 못 읽으면 0."""
    m = _UNCUT.search(text)
    if not m:
        return None
    kind = _UNCUT_KIND[m[1] or m[2]]
    for rx in _UNCUT_LEVEL:
        if lv := rx.search(text):
            return kind, int(lv[1])
    return kind, 0


def is_spirit(gem_id: str) -> bool:
    return any(h.lower() in _english(gem_id).lower() for h in SPIRIT_HINTS)


def _tier(gem_id: str) -> int:
    t = _english(gem_id).rsplit(" ", 1)[-1]
    return {"II": 2, "III": 3, "IV": 4}.get(t, 1)


def uncut_advice(build: BuildFile, kind: str, level: int, char_level: int, names) -> str:
    """미가공 젬으로 무엇을 만들지 빌드 기준으로 (HTML 한 덩어리)."""
    import html
    esc = lambda s: html.escape(s)
    if kind == "support":
        rows = []
        for g in sorted(build.gems, key=lambda g: g.lo):
            ok = [names(s) for s in g.supports if not level or _tier(s) <= level]
            later = [names(s) for s in g.supports if level and _tier(s) > level]
            if ok or later:
                line = f"{esc(names(g.id))}: " + " · ".join(esc(n) for n in ok)
                if later:
                    line += f' <span style="color:#9a9284">(더 높은 등급 필요: {esc(" · ".join(later))})</span>'
                rows.append(line)
        return "<br>".join(rows) or "이 빌드에는 보조 젬이 없습니다"
    spirit = getattr(names, "spirit", is_spirit)
    real = [g for g in build.gems if "Ascendancy" not in g.id and "PlayerDefault" not in g.id]  # 전직·기본 공격은 젬이 아님
    gems = [g for g in real if spirit(g.id) == (kind == "spirit")]
    if not gems:
        return "이 빌드에서 만들 젬이 없습니다"
    now = [g for g in sorted(gems, key=lambda g: g.lo) if g.lo <= char_level]
    nxt = [g for g in sorted(gems, key=lambda g: g.lo) if g.lo > char_level]
    parts = []
    if now:
        parts.append("지금 쓰는 젬: " + " · ".join(f"<b>{esc(names(g.id))}</b>" for g in now))
    if nxt:
        parts.append("다음: " + " · ".join(f"{esc(names(g.id))} (Lv {g.lo})" for g in nxt))
    return "<br>".join(parts)


def skill_info(names: "GemNames", gem_ids: list[str]) -> list[dict]:
    """활성 스킬 젬들의 POB 정보 (tags·weapon). 정보가 없는 젬(전직 스킬 등)은 뺀다."""
    out = []
    for gid in gem_ids:
        e = names.pob.get(gid.rsplit("/", 1)[-1])
        if e and (e.get("tags") or e.get("weapon")):
            out.append(e)
    return out


def main_skills(gp: "GemPlan") -> list[str]:
    """지금 쓰는 주력 스킬 (보조 젬을 단 스킬). 없으면 지금 젬 전부 — 이동기·오라 등 곁가지가 무기 판단을 흐리지 않게."""
    main = [g.id for g in gp.now if g.supports]
    return main or [g.id for g in gp.now]


# ---------------------------------------------------------------- Maxroll 플래너 링크
# 사용자가 붙여넣은 링크 하나만 받는다 (목록을 훑거나 모으지 않는다). Maxroll 플래너 페이지가 쓰는 공개 데이터 주소.
# 프로필(=단계)마다 레벨·젬 묶음이 있다: profiles[].level, profiles[].skills.steps[active].skills[].gems[{id}]
# — 젬 ID 는 게임 .build 와 같은 'Metadata/Items/Gems/…'. 패시브는 숫자(그래프 번호) → guides/passive_ids.json 으로 이름.
MAXROLL_API = "https://planners.maxroll.gg/profiles/poe2/{id}"
_MAXROLL_LINK = re.compile(r"maxroll\.gg/poe2/planner/([A-Za-z0-9]+)")


def maxroll_id(text: str) -> str:
    """'https://maxroll.gg/poe2/planner/e8bz1g07' (뒤에 #1 등) → 'e8bz1g07'. 아니면 ""."""
    m = _MAXROLL_LINK.search(text or "")
    return m[1] if m else ""


def load_passive_ids(path: Path) -> dict[str, str]:
    """guides/passive_ids.json: 노드 번호(문자열) → .build 노드 이름. 없으면 빈 표 (패시브 없이 젬만)."""
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("ids", {})
    except (OSError, ValueError):
        return {}


ATTR_KEYS = ("str", "dex", "int")  # Maxroll attributes 값 0/1/2 (듀얼리스트 빌드에서 0 이 가장 많아 0 = 힘으로 봄)


def _maxroll_taken(variant: dict) -> list[tuple[int, int]]:
    """트리의 찍은 기록 → 남은 노드 [(노드 번호, 무기 세트 0|1|2)], 찍은 순서대로.
    기록 한 칸: 번호 · {'id', 'set'} · {'add': [...]} (경로째 찍기) · {'remove': [번호…]} (되돌리기, 세트 표시 없음)."""
    taken: dict[tuple[int, int], None] = {}

    def key(x):
        return (x, 0) if isinstance(x, int) else (x.get("id"), int(x.get("set") or 0))
    for h in variant.get("history", []):
        if isinstance(h, dict) and "id" not in h:
            for x in h.get("remove") or []:
                num, ws = key(x)
                for k in [k for k in taken if k[0] == num and (not ws or k[1] == ws)]:
                    del taken[k]
            for x in h.get("add") or []:
                taken[key(x)] = None
        else:
            taken[key(h)] = None
    return list(taken)


def _min_level(x: dict) -> Optional[int]:
    lv = (x.get("buildMetadata") or {}).get("minLevel")
    return max(int(lv), 1) if isinstance(lv, (int, float)) else None


def _level_marks(variants: list[dict]) -> list[int]:
    """젬·트리·장비 변형들의 시작 레벨 (따로 적힌 값, 없으면 이름의 'Level 22+').
    하나라도 모르거나 커지는 순서가 아니면 [] — 레벨이 아니라 용도로 나눈 변형일 수 있다."""
    out = []
    for v in variants:
        lv = _min_level(v)
        if lv is None and (m := re.search(r"\b(?:level|lvl|lv)\.? ?(\d+)", str(v.get("name") or ""), re.I)):
            lv = int(m[1])
        if lv is None or (out and lv <= out[-1]):
            return []
        out.append(lv)
    return out


def _maxroll_stages(p: dict) -> list[tuple[int, dict]]:
    """프로필 하나 → [(시작 레벨, 그 레벨의 젬·트리·장비를 고른 프로필)].
    프로필 레벨은 minLevel 이 있으면 그것 (레벨링 공략은 level 이 모두 100). 젬 단계가 레벨로 나뉘어 있으면
    ('Level 1-13', 'Level 14+') 단계마다 한 구간 (첫 단계는 프로필 시작 레벨부터), 아니면 제작자가 골라 둔 단계 하나."""
    skills = p.get("skills") or {}
    steps = skills.get("steps") or []
    if not steps:
        return []
    marks = _level_marks(steps) if len(steps) > 1 else []
    base = _min_level(p)
    if marks and base is not None and base < marks[0]:
        marks[0] = base  # 프로필은 14부터인데 첫 단계 이름은 'Level 16-21': 14부터 이 프로필의 트리를 쓴다
    picks = list(zip(marks, range(len(steps)))) or [
        (base if base is not None else int(p.get("level") or 0), min(int(skills.get("step") or 0), len(steps) - 1))]
    out = []
    for lv, step in picks:
        q = {**p, "skills": {**skills, "step": step}}
        for part in ("passives", "equipment"):
            vs = (p.get(part) or {}).get("variants") or []
            if len(vs) > 1 and (at := _level_marks(vs)):
                q[part] = {**p[part], "active": max((i for i, a in enumerate(at) if a <= lv), default=0)}
        out.append((lv, q))
    return out


def maxroll_attributes(p: dict) -> dict[str, int]:
    """프로필 트리에서 찍은 능력치 노드의 선택 수 {'str': n, 'dex': n, 'int': n} (0 은 뺀다)."""
    pv = p.get("passives") or {}
    vs = pv.get("variants") or []
    if not vs:
        return {}
    v = vs[min(int(pv.get("active") or 0), len(vs) - 1)]
    taken = {str(num) for num, _ in _maxroll_taken(v)}
    out = {k: 0 for k in ATTR_KEYS}
    for node, val in (v.get("attributes") or {}).items():
        if str(node) in taken and 0 <= int(val) < 3:
            out[ATTR_KEYS[int(val)]] += 1
    return {k: n for k, n in out.items() if n}


def _maxroll_passives(p: dict, ids: dict[str, str]) -> list[dict]:
    """프로필의 지금 트리 → [{'id'}, {'id', 'weapon_set': 1|2}]. 숫자는 노드 번호, {'id', 'set'} 은 무기 세트 노드."""
    pv = p.get("passives") or {}
    vs = pv.get("variants") or []
    if not vs or not ids:
        return []
    v = vs[min(int(pv.get("active") or 0), len(vs) - 1)]
    out, seen = [], set()
    for num, ws in _maxroll_taken(v):
        if (name := ids.get(str(num))) and (name, ws) not in seen:
            seen.add((name, ws))
            out.append({"id": name, "weapon_set": ws} if ws else {"id": name})
    return out


def read_maxroll(doc: dict, link: str = "", passive_ids: Optional[dict[str, str]] = None) -> ImportPlan:
    """Maxroll 플래너 JSON → 등록 계획. 레벨 순서로 'Lv 1-35', 'Lv 36-44', … 마지막은 'Lv 96+'."""
    data = doc.get("data")
    data = json.loads(data) if isinstance(data, str) else (data or {})
    meta = doc.get("metadata")
    meta = json.loads(meta) if isinstance(meta, str) else (meta or {})
    author = (meta.get("author") or {}).get("contentCreator") or (doc.get("user") or {}).get("username", "")
    asc = game_ascendancy(doc.get("class", ""))
    stages = []
    for level, p in (s for prof in data.get("profiles", []) for s in _maxroll_stages(prof)):
        cur = p["skills"]["steps"][p["skills"]["step"]]
        skills = []
        for grp in cur.get("skills", []):
            gems = [g["id"] for g in grp.get("gems", []) if g.get("id")]
            if gems:
                skills.append({"id": gems[0], "support_skills": [{"id": g} for g in gems[1:]]})
        if skills:
            stages.append((level, _maxroll_passives(p, passive_ids or {}), skills, maxroll_attributes(p),
                           recommend.from_maxroll(p, data.get("items") or {})))
    stages.sort(key=lambda s: s[0])
    # 같은 레벨 프로필이 둘이면 뒤엣것(다듬은 판)만
    stages = [st for i, st in enumerate(stages) if i == len(stages) - 1 or stages[i + 1][0] != st[0]]
    items = []
    # 프로필 레벨 = 그 레벨에서 갖춘 모습 → 그 레벨부터 다음 프로필 전까지 (첫 구간은 1부터).
    # 반대로 잡으면 아직 못 쓰는 젬을 미리 안내하게 된다.
    for i, (lv, passives, skills, attrs, gear) in enumerate(stages):
        lo = 1 if i == 0 else lv
        last = i == len(stages) - 1
        hi = 100 if last else max(stages[i + 1][0] - 1, lo)
        variant = f"Lv {lo}+" if last else f"Lv {lo}-{hi}"
        d = {"name": f"{variant} - {doc.get('name', '')}", "ascendancy": asc, "skills": skills, "passives": passives,
             "author": author, "link": link}
        key, label = stage_label(variant)
        items.append(ImportItem(d, variant, label, (key, i), attributes=attrs, gear=gear))
    title = str(doc.get("name", "")).strip()
    return ImportPlan(title, version_of(title), items)


# 스타일 노드에서 고르는 선택지는 Notable1 뿐 (전투의 전통 › 바알 유물). ID 에 Style 이 있어도 Small 은 길목 노드,
# 무기 숙련은 '다재다능한 대가'의 무료 선택이라 스타일을 찍기 전에도 찍힌다 (2026-12-12 로그)
_STYLE = re.compile(r"^(Ascendancy\w+?)Style(\d+)Choice\d+Notable1_?$")


def asc_order(build: BuildFile, stages: list[BuildFile]) -> list[str]:
    """찍는 순서: 앞 구간에 먼저 나온 노드부터, 같은 구간 안에서는 파일(Maxroll history) 순서.
    지금 구간 계획에 없는 노드(나중에 되돌린 것)는 뺀다."""
    out: list[str] = []
    for s in sorted(stages, key=lambda b: b.name):
        out += [i for i in s.asc_nodes if i in build.asc_nodes and i not in out]
        if s.name == build.name:
            break
    return out + [i for i in build.asc_nodes if i not in out]


def asc_plan(build: BuildFile, allocated: list[str], names: dict[str, list[str]], lang: str = "ko",
             stages: Optional[list[BuildFile]] = None) -> list[tuple[str, bool]]:
    """계획의 전직 노드 → [(이름, 찍었나)]. 스타일에서 고르는 선택지(마스터 앳 암즈 1.0)는 '스타일 › 노드'.
    stages: 같은 묶음의 구간들 — 주면 asc_order 순서로.
    names: guides/passive_names.json 의 {ID: [한국어, 영어]}. 이름을 모르는 노드는 ID 그대로."""
    li = 0 if lang == "ko" else 1

    def nm(i: str) -> str:
        n = names.get(i)
        return (n[li] or n[1 - li]) if n else i
    out = []
    for i in (asc_order(build, stages) if stages else build.asc_nodes):
        label = nm(i)
        if m := _STYLE.match(i):
            style = f"{m[1]}StyleSelection{m[2]}"
            if style in names:
                label = f"{nm(style)} › {label}"
        if sets := build.asc_sets.get(i):
            n = "·".join(map(str, sets))
            label += f" (set {n})" if li else f" ({n}번 세트)"
        out.append((label, i in allocated))
    return out


def load_passive_names(path: Path) -> dict[str, list[str]]:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("names", {})
    except (OSError, ValueError):
        return {}
