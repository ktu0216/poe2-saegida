"""화면 문구 번역 (한국어 기본, 영어 추가).

한국어 문구를 그대로 키로 쓴다: t("세션 지도 {n}판", n=3). 언어가 en 이면 EN 사전에서 찾고, 없으면 한국어 그대로.
저장 데이터·내부 키(액트 이름 "액트 1", 모드 "하드코어" 등)는 바꾸지 않고 화면에 보일 때만 번역한다.
"""
from __future__ import annotations

import re

LANG = "ko"  # "ko" | "en"
LANGS = ("auto", "ko", "en")  # 설정값: auto = 로그 파일(Client.txt → 영어, KakaoClient.txt → 한국어)


def set_lang(lang: str) -> None:
    global LANG
    LANG = "en" if lang == "en" else "ko"


def resolve(setting: str, log_path) -> str:
    """설정(auto/ko/en)과 로그로 실제 언어. auto 는 로그 내용(마지막 지역 이름이 한글인지), 없으면 파일 이름."""
    if setting in ("ko", "en"):
        return setting
    if lang := detect_log_lang(log_path):
        return lang
    name = str(log_path or "").lower()
    return "ko" if not name or "kakao" in name else "en"


_SCENE = re.compile(rb"\[SCENE\] Set Source \[([^\]\r\n]+)\]")
_HANGUL = re.compile("[가-힣]")


def scene_lang(name: str) -> str:
    """지역 이름(로그 [SCENE]) → 게임 클라이언트 언어. 카카오판도 영어로 바꿀 수 있어 파일 이름만으로는 모른다."""
    return "ko" if _HANGUL.search(name) else "en"


def detect_log_lang(log_path, tail: int = 2 * 1024 * 1024) -> str:
    """로그 끝부분의 마지막 지역 이름으로 게임 언어. 모르면 ""."""
    try:
        with open(log_path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - tail))
            data = f.read()
    except (OSError, TypeError):
        return ""
    for m in reversed(_SCENE.findall(data)):
        name = m.decode("utf-8", "replace")
        if name not in ("(null)", "(unknown)"):
            return scene_lang(name)
    return ""


def t(ko: str, **kw) -> str:
    s = EN.get(ko, ko) if LANG == "en" else ko
    return s.format(**kw) if kw else s


_ACT = re.compile(r"^(액트|막간) (\d+)$")


def act(name: str) -> str:
    """액트 이름 (내부 키) → 화면 표시."""
    if LANG != "en":
        return name
    if m := _ACT.match(name):
        return ("Act " if m[1] == "액트" else "Interlude ") + m[2]
    return EN.get(name, name)


# 직업·전직 이름: 로그에 찍힌 게임 언어 그대로 저장되므로 화면에 보일 때 바꾼다
CLASS_EN = {  # poe2db.tw/kr·us Ascendancy_class 공식 표기 (2026-10-05)
    "워리어": "Warrior", "머서너리": "Mercenary", "레인저": "Ranger", "헌트리스": "Huntress",
    "위치": "Witch", "소서리스": "Sorceress", "몽크": "Monk", "드루이드": "Druid",
    "머라우더": "Marauder", "듀얼리스트": "Duelist", "쉐도우": "Shadow", "템플러": "Templar",
    "타이탄": "Titan", "워브링어": "Warbringer", "스미스 오브 키타바": "Smith of Kitava",
    "택티션": "Tactician", "위치헌터": "Witchhunter", "젬링 리저네어": "Gemling Legionnaire",
    "데드아이": "Deadeye", "패스파인더": "Pathfinder",
    "아마존": "Amazon", "스피릿 워커": "Spirit Walker", "리추얼리스트": "Ritualist",
    "인퍼널리스트": "Infernalist", "블러드 메이지": "Blood Mage", "리치": "Lich", "심연의 리치": "Abyssal Lich",
    "스톰위버": "Stormweaver", "크로노맨서": "Chronomancer", "디사이플 오브 바라시타": "Disciple of Varashta",
    "마셜 아티스트": "Martial Artist", "인보커": "Invoker", "애컬라이트 오브 차율라": "Acolyte of Chayula",
    "오라클": "Oracle", "샤먼": "Shaman",
    "마스터 앳 암즈": "Master at Arms", "나이트": "Knight", "어쌔신": "Assassin", "인필트레이터": "Infiltrator",  # 1.0
}
CLASS_KO = {v: k for k, v in CLASS_EN.items()}


def cls(name: str) -> str:
    """직업 이름 (게임 언어) → 화면 언어."""
    return CLASS_EN.get(name, name) if LANG == "en" else CLASS_KO.get(name, name)


EN: dict[str, str] = {
    # 액트·모드 (내부 키)
    "엔드게임": "Endgame",
    "캠페인 전체": "Campaign",
    "소프트코어": "Softcore",
    "하드코어": "Hardcore",
    "미지정": "Not set",
    # 패널
    "캠페인 완료": "Campaign done",
    "전체": "Total",
    "구간 기록": "Splits",
    "(PB = 이전 캐릭터 최고)": "(PB = best of previous characters)",
    "(보조 젬 없음)": "(no supports)",
    "다음": "Next",
    "젬": "Gems",
    "{n}개 모두 받음": "all {n} received",
    "경험치 {pct}%": "XP {pct}%",
    "세션 지도 {n}판": "Session maps {n}",
    "평균 {v}": "avg {v}",
    "사망 {n}": "deaths {n}",
    "누적 {n}": "total {n}",
    "최종 보스 처치 {k} · 도전 {n}": "Pinnacle kills {k} · attempts {n}",
    "최종 보스": "Pinnacle bosses",
    "(처치는 확인되는 보스만)": "(kills only where the log confirms them)",
    "처치 {k} / 도전 {n}": "kills {k} / attempts {n}",
    "도전 {n}": "attempts {n}",
    " · 사망 {n}": " · deaths {n}",
    "POE2 새기다": "POE2 Saegida",
    "새 캐릭터 — 모드를 선택하세요": "New character — choose a mode",
    " (Ctrl+Alt+T 로 클릭 통과를 끄고 선택)": " (turn off click-through with Ctrl+Alt+T first)",
    "건너뛰기": "Skip",
    "⚔ 아이템 비교": "⚔ Item compare",
    "💎 젬": "💎 Gems",
    "이 캐릭터에 빌드가 지정되지 않았습니다": "No build is set for this character",
    "우클릭 → 빌드 (젬 안내) 에서 고르거나, 게임 빌드 플래너에 연결":
        "Right-click → Build (gem guide), or link one in the in-game Build Planner",
    "{name} 정규식": "{name} regex",
    "{key} 복사": "{key} to copy",
    "PoE2 실행 대기 중": "Waiting for PoE2",
    "게임에 접속하면 캐릭터를 자동으로 이어서 추적합니다.": "Log in and tracking continues automatically.",
    "캐릭터 없음": "No character",
    "게임에서 지역을 이동하면 자동으로 인식합니다.": "Change area in game and the character is detected.",
    "대기 중…": "Waiting…",
    "캐릭터 확인 중": "Identifying character",
    "접속 중": "Connecting",
    "레벨업·보상·사망 메시지가 나오면 자동으로 확정됩니다.":
        "Confirmed automatically on the next level-up, reward or death message.",
    "우클릭 → 캐릭터 메뉴에서 직접 고를 수도 있습니다.": "Or pick it from Right-click → Character.",
    "새 캐릭터 (이름 확인 중)": "New character (name pending)",
    " {n}차": " · Asc {n}",
    "(추정)": "(guess)",
    "가이드 경로 밖": "off the guide route",
    "이동": "Move on",
    "🗺 엔드게임": "🗺 Endgame",
    "전투 중": "fighting",
    "처치": "killed",
    "에게 사망": " — died",
    "⚔ {boss} 전투 중": "⚔ fighting {boss}",
    "✓ {boss} 처치": "✓ {boss} killed",
    "☠ {boss}에게 사망": "☠ died to {boss}",
    "· 추천: {tip}": "· pick: {tip}",
    " (확인 전)": " (unverified)",
    "✓ 퀘스트 패시브 +2 받음": "✓ quest passives +2 received",
    "퀘스트 패시브 +2 ({src})": "quest passives +2 ({src})",
    "🏆 영구 보상 {v}": "🏆 Permanent rewards {v}",
    " · 퀘스트 패시브 {v}": " · quest passives {v}",
    " · {act} 남음 {n}개": " · {n} left in {act}",
    "(적정 {lo}~{hi})": "(best {lo}~{hi})",
    "🔒 클릭 통과 중 (Ctrl+Alt+T 해제)": "🔒 Click-through on (Ctrl+Alt+T to turn off)",
    "다음 Lv {lv}:": "Next Lv {lv}:",
    "이전 단계 (Ctrl+Alt+←)": "Previous step (Ctrl+Alt+←)",
    "다음 단계 (Ctrl+Alt+→)": "Next step (Ctrl+Alt+→)",
    "영구 보상·구간 기록 (Ctrl+Alt+R)": "Rewards & splits (Ctrl+Alt+R)",
    "젬 카드 (Ctrl+Alt+G)": "Gem card (Ctrl+Alt+G)",
    "전체 메뉴 (우클릭과 같음)": "Full menu (same as right-click)",
    "POE2 가이드 알림": "POE2 guide notices",
    # 보스전 간단 모드
    "보스": "boss",
    "⚔ {name} 전투 중": "⚔ fighting {name}",
    "⚠ 곧 {name}": "⚠ {name} soon",
    " · Lv {lv} · 지역 {area}": " · Lv {lv} · area {area}",
    "· Tab→미니맵": "· Tab→minimap",
    # 알림
    "단축키 등록 실패: ": "Hotkey registration failed: ",
    "로그 파일을 찾지 못했습니다. 메뉴 → 로그 파일 선택": "Log file not found. Menu → Choose log file",
    "💎 Lv {lv} — {names} 장착 가능": "💎 Lv {lv} — {names} can be equipped",
    "📋 {name} 정규식 복사됨 — 검색창에 Ctrl+V": "📋 {name} regex copied — Ctrl+V in the search box",
    "자동 숨김 켜짐": "Auto-hide on",
    "자동 숨김 꺼짐 (항상 표시)": "Auto-hide off (always shown)",
    # 아이템 비교
    "두 번 복사": "double copy",
    "💰 {key} → 시세 ({sec}초 안)": "💰 {key} → price ({sec}s)",
    "💰 시세": "💰 Price",
    "💰 시세 찾는 중…": "💰 Searching the trade site…",
    "리그를 알 수 없습니다 — 캐릭터 선택 화면에서 리그를 고른 뒤 다시": "Unknown league — pick a league on the character screen and try again",
    "거래소 요청 제한 — {sec}초 뒤 다시": "Trade rate limit — try again in {sec}s",
    "거래소 연결 실패: {err}": "Trade site error: {err}",
    "아직 장비만 시세를 찾습니다": "Only gear can be price-checked for now",
    "{label} {n} 이상": "{label} {n}+",
    "조건 (누르면 켜고 끄기 · 휠로 수치)": "Filters (click to toggle · wheel to change)",
    "다시 찾는 중…": "Searching again…",
    "✕ 닫기": "✕ Close",
    "닫기": "Close",
    "조건 원래대로": "Reset filters",
    "공격력 {n}% (무기 기준)": "Attack {n}% (vs your weapon)",
    "🛡 장비 점검": "🛡 Gear check",
    "📦 받은 빌드": "📦 Downloaded build",
    "📦 빌드 플래너에 등록": "📦 Add to Build Planner",
    "구간 {n}개{ver} — 빌드 플래너에 번호를 붙여 정리해 넣을까요?": "{n} stages{ver} — number them and add to the Build Planner?",
    "📦 받은 빌드 zip 등록…": "📦 Add a downloaded build zip…",
    "받은 빌드 zip 알림 (다운로드 폴더)": "Notify on downloaded build zips (Downloads)",
    "게임 빌드 플래너 폴더를 찾지 못했습니다.": "Couldn't find the game's Build Planner folder.",
    "받은 빌드 zip 선택": "Choose a downloaded build zip",
    "빌드 (*.zip *.build)": "Builds (*.zip *.build)",
    "빌드 파일을 읽지 못했습니다: {e}": "Couldn't read the build file: {e}",
    "이 파일에는 빌드(.build)가 없습니다.": "This file has no builds (.build).",
    "빌드 이름 (게임 목록에 '이름 01. 액트 1' 처럼 보입니다)": "Build name (shown in game as 'Name 01. Act 1')",
    "'{fam}' 빌드가 이미 있습니다.": "A build named '{fam}' already exists.",
    "뒤에 이어 붙이기": "Add after it",
    "바꾸기 (옛 파일은 백업)": "Replace (old files backed up)",
    "게임 버전 {v}": "game version {v}",
    "게임 버전 모름": "game version unknown",
    "{n}개 구간을 이렇게 넣습니다 ({ver}):": "Adding {n} stages like this ({ver}):",
    "빌드 파일을 쓰지 못했습니다: {e}": "Couldn't write the build files: {e}",
    "📦 빌드 등록 완료": "📦 Build added",
    "{fam}: {n}개 구간 등록": "{fam}: {n} stages added",
    "옛 파일 {n}개는 'BuildPlanner 새기다 백업' 폴더로": "{n} old files moved to the 'BuildPlanner 새기다 백업' folder",
    "💎 {name} 젬 안내에 쓰기": "💎 Use for {name}'s gem guide",
    "게임 빌드 플래너에서 캐릭터에 연결해도 따라갑니다": "Linking it to the character in the game's Build Planner works too",
    "게임 빌드 플래너에서 캐릭터에 연결하세요": "Link it to your character in the game's Build Planner",
    "💎 {name} — 젬 안내를 '{fam}' 빌드로 ({key} 젬 카드)": "💎 {name} — gem guide now follows '{fam}' ({key} gem card)",
    "옛 버전": "old version",
    "⚠ {bv} 빌드 · 지금 게임 {gv} — 패시브·젬이 맞지 않을 수 있습니다. 새 버전 빌드를 받으세요":
        "⚠ {bv} build · the game is {gv} — passives and gems may not match. Get an updated build",
    "🆕 게임 {v} — 빌드 플래너의 {old} 빌드는 패시브·젬이 맞지 않을 수 있습니다 (💎 카드에 ⚠)":
        "🆕 Game {v} — your {old} builds in the Build Planner may not match any more (⚠ on the 💎 card)",
    "가이드에 없는 {act} 지역": "{act} area — not in the guide yet",
    "🛡 저항 부족": "🛡 Low res",
    "🛡 장비 등록 {done}/{need}": "🛡 Gear registered {done}/{need}",
    "(등록 {done}/{need})": "(registered {done}/{need})",
    "남은 칸: {slots}": "left: {slots}",
    "🛡 등록 {done}/{need} · 남은 칸: {slots}": "🛡 Registered {done}/{need} · left: {slots}",
    "🛡 장비 {need}칸 모두 등록 — 저항 합계가 정확합니다": "🛡 All {need} slots registered — resistance totals are complete",
    "패널에 모자란 저항 표시 (🛡)": "Show low resistances on the panel (🛡)",
    "패널 아래 단축키 안내 (⌨)": "Shortcut hint under the panel (⌨)",
    "←→ 단계": "←→ step",
    "클릭 통과": "click-through",
    "통과 끄기": "click-through off",
    "숨김": "hide",
    "보상": "rewards",
    "🎮 R3 두 번: 메뉴": "🎮 R3 twice: menu",
    "빌드·저항으로 상점 정규식 자동 만들기": "Build vendor regex from your build and resistances",
    "🎮 컨트롤러 조작 (R3 두 번 → 오른쪽 스틱)": "🎮 Controller controls (double-tap R3 → right stick)",
    "🎮 컨트롤러 연결됨 — 우클릭 → 컨트롤러 조작을 켜면 R3 두 번으로 메뉴 (오른쪽 스틱으로 고르기·실행)":
        "🎮 Controller connected — Right-click → Controller controls: double-tap R3 opens a menu (right stick to choose and run)",
    "🎮 R3 두 번 (또는 L3 + R3 1초): 메뉴 열기 — 오른쪽 스틱 ↑↓ 고르기 · → 실행 (여러 번 가능) · ← 닫기":
        "🎮 Double-tap R3 (or L3 + R3 for 1 s): open the menu — right stick ↑↓ choose · → run (repeatable) · ← close",
    "숨기기": "Hide",
    "컨트롤러 메뉴": "Controller menu",
    "오른쪽 스틱 ↑↓ 고르기 · → 실행 · ← 닫기": "Right stick ↑↓ choose · → run · ← close",
    "POE2 새기다 컨트롤러 메뉴": "POE2 Saegida controller menu",
    "💎 젬 카드": "💎 Gem card",
    "🏆 보상·기록": "🏆 Rewards & splits",
    "▶ 다음 단계": "▶ Next step",
    "◀ 이전 단계": "◀ Previous step",
    "장비 점검": "Gear check",
    "저항 {n}%": "res {n}%",
    "저항 감소 없음": "no res penalty",
    "미등록": "not saved",
    "{slots} 미등록 — 끼고 있는 장비에 Ctrl+C 두 번 (합계는 일부만)":
        "{slots} not saved — Ctrl+C twice on what you wear (totals are partial)",
    "화염": "Fire",
    "냉기": "Cold",
    "번개": "Lightning",
    "카오스": "Chaos",
    "생명력 +{n}": "Life +{n}",
    "방어 {n}": "Armour {n}",
    "회피 {n}": "Evasion {n}",
    "보호막 {n}": "ES {n}",
    "이속 {n}%": "Move {n}%",
    "{slot}: {els} 저항": "{slot}: {els} res",
    " + 생명력": " + life",
    "무기 교체 시기 (요구 {req} · Lv {lv})": "Time to replace the weapon (req {req} · Lv {lv})",
    "조건 · 누르면 켜고 끄기 · 휠로 수치": "Filters · click to toggle · wheel to change",
    "이상": "or more",
    "이하": "or less",
    "평균": "avg",
    "⚠ 최저가가 유난히 쌉니다 (미끼일 수 있음)": "⚠ The lowest price is unusually low (may be bait)",
    "매물 {n}개 · 싼 {k}개 {lo}~{hi}": "{n} listed · cheapest {k}: {lo}~{hi}",
    "매물 {n}개": "{n} listed",
    "교환소 온라인 매물 {n}개": "{n} online exchange offers",
    "리그: {league}": "League: {league}",
    "(거래 리그 시세)": "(trade league prices)",
    "홈 개수": "Sockets",
    "타락": "Corrupted",
    "상관없음": "any",
    "타락 아님": "no",
    "타락만": "only",
    "{label} 평균 {n} 이상": "{label} average {n}+",
    "🔍 이 조건으로 다시 검색": "🔍 Search again with these filters",
    "(위 가격은 바꾸기 전 조건)": "(prices above are for the old filters)",
    "베이스 {name}": "Base {name}",
    "즉시 구매만": "Instant buyout only",
    "최근 1주일": "Last week",
    "비슷한 매물이 없습니다": "No similar listings",
    "비슷한 매물 {n}개 — 싼 10개: {s}": "{n} similar listings — cheapest 10: {s}",
    "⚠ 최저가가 다른 매물보다 훨씬 쌉니다 (미끼일 수 있음)": "⚠ The lowest price is far below the rest (may be bait)",
    "1개 ≈ {p}": "1 each ≈ {p}",
    "(교환소 매물 {n}개 중간값)": "(median of {n} exchange offers)",
    "교환소에 엑잘로 사는 매물이 없습니다": "No exchange offers for exalted orbs",
    "💰 마지막 시세 다시 보기": "💰 Show the last price check again",
    "아직 이 종류는 시세를 찾지 못합니다": "This kind of item can't be price-checked yet",
    "젬 레벨": "Gem level",
    "품질": "Quality",
    "등급": "Tier",
    "아이템 레벨": "Item level",
    "{label} {n} 이하": "{label} ≤ {n}",
    "찾은 조건: {c}": "Searched for: {c}",
    "이름만": "name only",
    "거래소에서 열기 ↗": "Open on the trade site ↗",
    "비슷한 매물이 없습니다 (즉시 구매 · 최근 1주일)": "No similar listings (instant buyout, last week)",
    "최저 {p}": "Lowest {p}",
    "중간 {p}": "Middle {p}",
    "비슷한 매물 {n}개 (즉시 구매 · 최근 1주일) — 싼 10개: {s}": "{n} similar listings (instant buyout, last week) — cheapest 10: {s}",
    "착용 레벨": "Wear level",
    "생명력 합": "Total life",
    "물리 DPS": "Physical DPS",
    "요구 레벨": "Required level",
    "📌 장착 중 ({slot}) · {title}": "📌 Equipped ({slot}) · {title}",
    "기준 없음 · 장착 중이면 Ctrl+C 한 번 더 → 등록": "Not saved · wearing it? Ctrl+C again → save",
    "▲ 더 좋음": "▲ better",
    "▼ 더 나쁨": "▼ worse",
    "≈ 비슷": "≈ similar",
    "(직전 복사 대비)": "(vs. previous copy)",
    "📌 {slot} 장착 기준 저장 · {title}": "📌 Saved as equipped {slot} · {title}",
    "{slot} 대비": "vs. {slot}",
    " (약한 쪽)": " (weaker)",
    "({slot} 대비)": "(vs. {slot})",
    "장착했으면 Ctrl+C 한 번 더 → 기준 갱신": "Equipped it? Ctrl+C again → update",
    "미가공 스킬 젬": "Uncut Skill Gem",
    "미가공 보조 젬": "Uncut Support Gem",
    "미가공 정신력 젬": "Uncut Spirit Gem",
    " ({lv}레벨)": " (level {lv})",
    "빌드가 연결되지 않았습니다 — 우클릭 메뉴 → 빌드 (젬 안내)": "No build linked — Right-click → Build (gem guide)",
    "💎 {title} → 빌드 기준": "💎 {title} → for your build",
    "📌 {how}{slot} 장착 기준 등록 · {title}": "📌 {how}saved as equipped {slot} · {title}",
    "{other} 자리에 꼈다면 한 번 더 두 번 복사 (또는 {key})": "Worn in {other}? Double copy again (or {key})",
    "반지 1": "Ring 1",
    " 또는 ": " or ",
    "물리": "Phys",
    "원소": "Ele",
    "공속": "APS",
    "치명": "Crit",
    "방어도": "Armour",
    "회피": "Evasion",
    "에너지 보호막": "Energy Shield",
    "생명력": "Life",
    "저항 합": "Total res",
    "이동 속도": "Move speed",
    "능력치 합": "Total attributes",
    "공격 추가 피해": "Added attack dmg",
    "정신력": "Spirit",
    "{kind} 스킬 레벨": "{kind} skill levels",
    "{kind} 피해 증가": "{kind} damage",
    "시전 속도": "Cast speed",
    "공격 속도": "Attack speed",
    "반지 2": "Ring 2",
    "☕ 개발자에게 커피 사주기 (Ko-fi)": "☕ Buy the developer a coffee (Ko-fi)",
    # PC 옮기기
    "진행 코드 (PC 옮기기)": "Progress code (switching PCs)",
    "진행 코드 복사": "Copy progress code",
    "진행 코드 붙여넣기 (클립보드)": "Paste progress code (clipboard)",
    "이전 보상 받음으로 채우기 (지나온 단계)": "Mark earlier rewards as received (steps behind you)",
    "안내 닫기": "Dismiss notice",
    "진행 코드 복사됨 ({n}자) — 카톡 나에게 보내기 등에 붙여 두세요": "Progress code copied ({n} chars) — keep it in a note or a message to yourself",
    "클립보드에 진행 코드가 없습니다 — 코드 전체를 복사한 뒤 다시": "No progress code in the clipboard — copy the whole code and try again",
    "{name}: 이 PC 의 기록(Lv {a}, {at})이 코드(Lv {b}, {bt})보다 최근입니다. 코드로 바꿀까요? 이 PC 기록은 '(이전)' 이름으로 남겨 둡니다.":
        "{name}: the record on this PC (Lv {a}, {at}) is newer than the code (Lv {b}, {bt}). Replace it with the code? The record on this PC is kept under an '(이전)' name.",
    "✓ {name} 진행을 가져왔습니다 (Lv {lv}, {step}단계)": "✓ Imported {name} (Lv {lv}, step {step})",
    "지나온 단계: 영구 보상 {n}칸 · 퀘스트 패시브 +{p} 받음으로 표시": "Steps behind you: {n} permanent rewards · +{p} quest passives marked as received",
    "📋 {act} 중간부터 잡힌 캐릭터 — 다른 PC 의 기록이 있으면 우클릭 → 진행 코드 → 붙여넣기, 없으면 → 이전 보상 받음으로 채우기":
        "📋 Character picked up mid-{act} — if you have a record from another PC: Right-click → Progress code → Paste; otherwise → Mark earlier rewards as received",
    "이전 기록": "earlier record",
    "기록: {act} 중간부터": "Recorded from mid-{act}",
    "게임 기준 총 {time} (/played)": "game total {time} (/played)",
    # 장비 부위 (저장 키는 언어 무관한 한국어)
    "갑옷": "Body Armour",
    "투구": "Helmet",
    "장갑": "Gloves",
    "장화": "Boots",
    "허리띠": "Belt",
    "목걸이": "Amulet",
    "반지": "Ring",
    "손": "Weapon",
    "주 손": "Main hand",
    "보조 손": "Off hand",
    "양손 무기를 들고 있음 — 한 손 무기로 바꿔야 함께 들 수 있음": "You hold a two-handed weapon — swap to a one-handed weapon to use this",
    "양손 무기: 보조 손이 빠짐 ({name} · {stats})": "Two-handed: you lose the off hand ({name} · {stats})",
    "한 손 무기: 보조 손에 방패·집중구를 함께 들 수 있음": "One-handed: frees the off hand for a shield or focus",
    "보조 손 기준을 비움 — 양손 무기를 한 손에 든다면 보조 손 아이템도 다시 등록": "Off hand cleared — if you hold two-handers in one hand, register the off-hand item again",
    # 메뉴
    "다음 단계  ({key})": "Next step  ({key})",
    "이전 단계  ({key})": "Previous step  ({key})",
    "캐릭터": "Character",
    "자동 인식": "Auto-detect",
    "모드: {mode}": "Mode: {mode}",
    "모드": "Mode",
    "빌드 (젬 안내)": "Build (gem guide)",
    "게임에 연결된 빌드 따라가기": "Follow the build linked in game",
    "{label}  ({n}개 구간)": "{label}  ({n} stages)",
    "투명도: {v}%  ({key} / Down)": "Opacity: {v}%  ({key} / Down)",
    "보스전 간단 모드 (한 줄)": "Compact mode in boss fights (one line)",
    "보스전 시작 시 Tab → 미니맵 안내": "Tab → minimap hint when a boss fight starts",
    "지역 길 찾기 메모 (🧭)": "Zone layout tips (🧭)",
    "상인 대화 시 정규식 자동 복사": "Auto-copy vendor regex",
    "PB 비교 표시 (연습용)": "Show PB comparison (practice)",
    "클릭 통과  ({key})": "Click-through  ({key})",
    "숨기기/보이기  ({key})": "Hide / show  ({key})",
    "게임 창이 아닐 때 자동 숨김  ({key})": "Auto-hide when the game is not focused  ({key})",
    "영구 보상 전체 목록  ({key})": "All rewards & splits  ({key})",
    "젬 카드  ({key})": "Gem card  ({key})",
    "위치 초기화 (왼쪽 위 기본 위치)": "Reset position (top-left)",
    "가이드 CSV 선택…": "Choose guide CSV…",
    "가이드: {name}": "Guide: {name}",
    "기본 (보상 다 챙기기)": "Standard (all rewards)",
    "스피드런": "Speedrun",
    "가이드 파일 열기": "Open guide file",
    "로그 파일 선택…": "Choose log file…",
    "가이드: {name} ({n}단계)": "Guide: {name} ({n} steps)",
    "로그: {path}": "Log: {path}",
    "없음": "none",
    "종료": "Quit",
    "언어 / Language": "Language / 언어",
    "🆕 {v} 내려받는 중…": "🆕 Downloading {v}…",
    "업데이트 확인 중…": "Checking for updates…",
    "· 클릭: 펼치기 ({key})": "· click: expand ({key})",
    "✓ 최신 버전입니다 ({v})": "You are on the latest version ({v})",
    "업데이트 확인 실패: {e}": "Update check failed: {e}",
    "🆕 새 버전 {v} — 우클릭 → 업데이트": "🆕 Version {v} is out — right-click → update",
    "🆕 업데이트 설치 ({v})": "🆕 Install update ({v})",
    "🆕 새 버전 받기 ({v}) — 릴리스 페이지": "🆕 Get version {v} — release page",
    "업데이트 (현재 {v})": "Updates (current {v})",
    "지금 확인": "Check now",
    "캠페인": "Campaign",
    "캠페인 완주": "Campaign complete",
    "🏁 완주": "🏁 Complete",
    "🔒 통과": "🔒 Pass",
    "◀ 이전": "◀ Prev",
    "🎓 전직 계획": "🎓 Ascendancy plan",
    "🎓 다음 전직: {node}": "🎓 Next ascendancy: {node}",
    "(그다음 {n}개 — 💎 카드)": "({n} more — 💎 card)",
    "({done}/{n} 찍음)": "({done}/{n} taken)",
    "그다음:": "Then:",
    "남은 노드 (순서 무관):": "Remaining (any order):",
    "🎓 남은 전직 {n}개: {nodes}": "🎓 {n} ascendancy nodes left: {nodes}",
    "✓ 계획한 전직 노드를 모두 찍었습니다": "✓ All planned ascendancy nodes taken",
    "💪 능력치 노드 선택:": "💪 Attribute picks:",
    "{a} {n}": "{a} {n}",
    "힘": "Str",
    "민첩": "Dex",
    "지능": "Int",
    "Maxroll 플래너 링크 (maxroll.gg/poe2/planner/…)": "Maxroll planner link (maxroll.gg/poe2/planner/…)",
    "Maxroll 플래너 링크가 아닙니다.": "Not a Maxroll planner link.",
    "Maxroll 빌드를 받지 못했습니다: {e}": "Could not fetch the Maxroll build: {e}",
    "이 Maxroll 빌드에는 젬 구성이 없습니다.": "This Maxroll build has no gem setups.",
    "Maxroll: 젬만 옮깁니다 (패시브 트리는 아직)": "Maxroll: gems only (passive tree not yet)",
    "🔗 Maxroll 링크로 빌드 등록…": "🔗 Register build from Maxroll link…",
    "다음 ▶": "Next ▶",
    "🏆 보상": "🏆 Rewards",
    "💎 젬": "💎 Gems",
    "🛡 장비": "🛡 Gear",
    "⚙ 메뉴": "⚙ Menu",
    "🖱 조작": "🖱 Edit",
    "클릭 통과 중 — Ctrl+Alt+T 로 끄기": "Click-through on — Ctrl+Alt+T to turn off",
    "패널 조작 중 (게임 클릭을 막음) — 누르거나 Ctrl+Alt+T 로 클릭 통과": "Panel is clickable (blocks game clicks) — click or Ctrl+Alt+T for click-through",
    "💡 받았는지는 패시브 트리 가운데 원에서 확인 (밝으면 받음 · 어두우면 아직 · ?는 엔드게임)": "💡 Check the ring around the centre of the passive tree (lit = received · dark = not yet · ? = endgame)",
    "🏁 캠페인 완주! 완주 카드 저장: {p}": "🏁 Campaign complete! Card saved: {p}",
    "완주 카드 저장: {p}": "Campaign card saved: {p}",
    "LiveSplit 파일 저장: {p}": "LiveSplit file saved: {p}",
    "기록 내보내기": "Export records",
    "캠페인 완주 카드 (PNG)": "Campaign complete card (PNG)",
    "LiveSplit 스플릿 파일 (.lss)": "LiveSplit splits file (.lss)",
    "저장 폴더 열기": "Open the export folder",
    "새 버전 자동 확인": "Check for new versions automatically",
    "자동 (로그 파일 기준)": "Auto (from the log file)",
    "POE2 로그 파일 선택": "Choose the POE2 log file",
    "로그 (*.txt)": "Log (*.txt)",
    "가이드 CSV 선택": "Choose guide CSV",
}
