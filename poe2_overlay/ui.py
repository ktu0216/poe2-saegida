"""가이드 우선 오버레이 창."""
from __future__ import annotations

import html
import re
from typing import Callable, Optional

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QFont, QGuiApplication, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMenu, QProgressBar, QPushButton, QToolTip, QVBoxLayout, QWidget,
)

from .guide import Step, is_town
from .i18n import act as tact, cls as tcls, t
from .regex import RegexRule
from .rewards import SlotState
from .timing import CAMPAIGN, ENDGAME, TimerView, fmt, fmt_delta
from .tracker import NEW_CHAR, UNKNOWN_CHAR, Snapshot
from .xp import full_xp_areas, xp_multiplier

ACCENT = "#e8b04a"
TEXT = "#ece6da"
DIM = "#9a9284"
WARN = "#ff8a65"
OK = "#8fd18b"
GIFT = "#c9a0ff"
BG = QColor(18, 16, 14)

_EMPH = re.compile(r"「([^」]+)」|&quot;([^&]+?)&quot;")


def rich(text: str) -> str:
    """가이드 문구 강조: 「단어」, "단어", 화살표."""
    t = html.escape(text.strip())
    t = _EMPH.sub(lambda m: f'<b style="color:{ACCENT}">{m.group(1) or m.group(2)}</b>', t)
    t = t.replace("→", f'<span style="color:{ACCENT}">→</span>')
    return t


def _timer_line(tv: TimerView) -> str:
    """한 줄에 들어가게: PB 는 차이만 (PB 기록 자체는 Ctrl+Alt+R 구간 기록에)."""
    act, cur, pb = tv.act, tv.act_time, tv.pb
    if tv.rows[-1][0] == CAMPAIGN:  # 캠페인을 끝낸 캐릭터는 완주 시간만
        _, cur, _, pb = tv.rows[-1]
        act = t("캠페인 완료")
    else:
        act = tact(act)
    line = f'⏱ {html.escape(act)} <b style="color:{TEXT}">{fmt(cur)}</b>'
    if pb:
        diff = cur - pb
        line += f' <span style="color:{OK if diff <= 0 else WARN}">(PB {fmt_delta(diff)})</span>'
    return line + f' · {t("전체")} {fmt(tv.total)}'


def _split_table(tv: TimerView) -> str:
    out = [f'<div style="color:{ACCENT};margin-top:6px"><b>{t("구간 기록")}</b> <span style="color:{DIM}">{t("(PB = 이전 캐릭터 최고)")}</span></div>']
    for act, dur, done, pb in tv.rows:
        cmp = ""
        if pb:
            diff = dur - pb
            cmp = f' <span style="color:{OK if diff <= 0 else WARN}">{fmt_delta(diff)}</span> <span style="color:{DIM}">/ PB {fmt(pb)}</span>'
        mark = "✓" if done else "▶"
        out.append(f'<div style="color:{TEXT}">{mark} {html.escape(tact(act))} {fmt(dur)}{cmp}</div>')
    return "".join(out)




def _asc_html(asc: list, attrs: dict, ordered: bool = False) -> list[str]:
    """🎓 전직 계획 (게임 빌드 플래너는 전직 선택 노드를 보여 주지 않는다) + 💪 능력치 노드 선택 수.
    ordered 가 아니면 찍는 순서를 모르므로 ▶ 다음 없이 남은 노드를 모두 나열한다."""
    out = []
    if asc:
        done = sum(1 for _, d in asc if d)
        left = [n for n, d in asc if not d]
        out.append(f'<div style="margin-top:6px;color:{ACCENT}"><b>{t("🎓 전직 계획")}</b>'
                   f' <span style="color:{DIM}">{t("({done}/{n} 찍음)", done=done, n=len(asc))}</span></div>')
        if left and not ordered:
            out.append(f'<div style="color:#c8bfae">{t("남은 노드 (순서 무관):")} {" · ".join(html.escape(n) for n in left)}</div>')
        elif left:
            out.append(f'<div>▶ <b style="color:{TEXT}">{html.escape(left[0])}</b></div>')
            if len(left) > 1:
                more = " · ".join(html.escape(n) for n in left[1:5]) + (" …" if len(left) > 5 else "")
                out.append(f'<div style="color:{DIM}">{t("그다음:")} {more}</div>')
        else:
            out.append(f'<div style="color:{OK}">{t("✓ 계획한 전직 노드를 모두 찍었습니다")}</div>')
    if attrs:
        parts = [t("{a} {n}", a=t({"str": "힘", "dex": "민첩", "int": "지능"}[k]), n=n)
                 for k, n in attrs.items() if n]
        out.append(f'<div style="margin-top:4px;color:#c8bfae">{t("💪 능력치 노드 선택:")} {" · ".join(parts)}</div>')
    return out


def _gem_card(gems, names, game_ver: str = "") -> tuple[str, str]:
    """빌드 플래너 기준 (머리글, 본문): 스킬 아래 보조 젬 들여쓰기, 다음 레벨 젬. (미가공 젬은 Ctrl+C 도우미)
    game_ver: 로그로 안 게임 버전 — 빌드가 큰 버전 앞이면(0.5.5 빌드 + 1.0 게임) 경고 한 줄."""
    from .builds import outdated
    b = gems.build
    head = (f'💎 {html.escape(b.label)} <span style="color:{DIM};font-weight:normal">'
            f'· {html.escape(b.stage or "-")}{" · " + html.escape(b.version) if b.version else ""}</span>')
    out = []
    if b.version and outdated(b.version, game_ver):
        out.append(f'<div style="color:{WARN}">' + t("⚠ {bv} 빌드 · 지금 게임 {gv} — 패시브·젬이 맞지 않을 수 있습니다. 새 버전 빌드를 받으세요",
                                                    bv=html.escape(b.version), gv=html.escape(game_ver)) + '</div>')
    for g in (g for g in gems.now if g.supports):  # 스킬 하나에 한 줄 (두 줄이면 카드가 화면 밖으로 길어진다)
        sup = " · ".join(html.escape(names(s)) for s in g.supports)
        out.append(f'<div style="margin-top:2px"><b style="color:{TEXT}">● {html.escape(names(g.id))}</b>'
                   f' <span style="color:#c8bfae">— {sup}</span></div>')
    alone = [g for g in gems.now if not g.supports]
    if alone:
        out.append(f'<div style="margin-top:3px"><b style="color:{TEXT}">◆ {" · ".join(html.escape(names(g.id)) for g in alone)}</b>'
                   f' <span style="color:{DIM}">{t("(보조 젬 없음)")}</span></div>')
    if sets := getattr(gems, "sets", []):
        out.append(f'<div style="margin-top:4px;color:#c8bfae">{t("⚔ 무기 세트:")} '
                   + " · ".join(f'{html.escape(names(i))} <b style="color:{ACCENT}">{n}</b>' for i, n in sets) + '</div>')
    out += _asc_html(getattr(gems, "asc", []), getattr(gems, "attrs", {}), getattr(gems, "asc_ordered", False))
    if gems.upcoming:
        lv = gems.upcoming[0].lo
        for g in (x for x in gems.upcoming if x.lo == lv):
            sup = " · ".join(html.escape(names(s)) for s in g.supports)
            out.append(f'<div style="margin-top:6px;color:{DIM}">{t("다음 Lv {lv}:", lv=lv)} <b style="color:#c8bfae">{html.escape(names(g.id))}</b>'
                       + (f' + {sup}' if sup else "") + '</div>')
    return head, "".join(out)

def _reward_list(rewards: list[SlotState]) -> str:
    """액트별 전체 보상 체크리스트. 다 받은 액트는 한 줄로 접는다 (목록이 길면 위쪽 패널이 눌린다)."""
    groups: dict[str, list[SlotState]] = {}
    for r in rewards:
        groups.setdefault(r.slot.act, []).append(r)
    out = []
    for act, rs in groups.items():
        if all(r.done for r in rs):
            out.append(f'<div style="color:{OK}">✓ <b>{html.escape(tact(act))}</b> '
                       f'<span style="color:{DIM}">— {t("{n}개 모두 받음", n=len(rs))}</span></div>')
            continue
        out.append(f'<div style="color:{ACCENT};margin-top:4px"><b>{html.escape(tact(act))}</b></div>')
        for r in rs:
            if r.done:
                out.append(f'<div style="color:{OK}">✓ {html.escape(", ".join(r.got))}'
                           f' <span style="color:{DIM}">— {html.escape(r.slot.source)}</span></div>')
            else:
                out.append(f'<div style="color:{TEXT}">○ {html.escape(r.slot.list_label)}'
                           f' <span style="color:{DIM}">— {html.escape(r.slot.source)}</span></div>')
    if not all(r.done for r in rewards):
        # 아이템 사용 보상은 로그에 안 남는다 → 게임 안에서 확인하는 곳 (1.0: 패시브 트리 가운데 원 둘레의 보상 노드)
        out.append(f'<div style="color:{DIM};margin-top:4px">'
                   f'{t("💡 받았는지는 패시브 트리 가운데 원에서 확인 (밝으면 받음 · 어두우면 아직 · ?는 엔드게임)")}</div>')
    return "".join(out)


MODE_COLOR = {"하드코어": "#ff6b5b", "HC SSF": "#ff6b5b", "SSF": "#7fb8ff"}


def _xp_badge(level: int, area_level: int) -> str:
    """경험치 효율: 100% 초록, 80% 이상 노랑, 50% 이상 주황, 그 아래 빨강. 100% 가 아니면 범위도."""
    pct = round(xp_multiplier(level, area_level) * 100)
    color = OK if pct >= 100 else ACCENT if pct >= 80 else WARN if pct >= 50 else "#ff5252"
    text = f'<span style="color:{color}">{t("경험치 {pct}%", pct=pct)}</span>'
    if pct < 100:
        lo, hi = full_xp_areas(level)
        text += f' <span style="color:{DIM}">{t("(적정 {lo}~{hi})", lo=lo, hi=hi)}</span>'
    return text


def _endgame_html(eg) -> str:
    """엔드게임 요약 (캠페인을 끝낸 캐릭터: 마지막 가이드 단계 대신). 짧게 — 보스별 자세한 기록은 Ctrl+Alt+R."""
    line = t("세션 지도 {n}판", n=f'<b style="color:{TEXT}">{eg.maps}</b>')
    if eg.avg_secs:
        line += " · " + t("평균 {v}", v=fmt(eg.avg_secs))
    if eg.deaths:
        line += f' · <span style="color:{WARN}">{t("사망 {n}", n=eg.deaths)}</span>'
    line += f' <span style="color:{DIM}">({t("누적 {n}", n=eg.total_maps)})</span>'
    out = [line]
    if eg.cur_name:
        out.append(f'▶ <b style="color:{TEXT}">{html.escape(eg.cur_name)}</b> {fmt(eg.cur_secs)}')
    if eg.bosses:
        kills = sum(k for _, _, k, _, ok in eg.bosses if ok)
        tries = sum(n for _, n, _, _, _ in eg.bosses)
        out.append(f'<span style="color:{DIM}">👑 {t("최종 보스 처치 {k} · 도전 {n}", k=kills, n=tries)}</span>')
    return f'<span style="font-size:small">{"<br>".join(out)}</span>'


def _endgame_detail(eg) -> str:
    """Ctrl+Alt+R 목록: 최종 보스별 도전·처치·사망."""
    if not eg.bosses:
        return ""
    out = [f'<div style="color:{ACCENT};margin-top:6px"><b>{t("최종 보스")}</b> '
           f'<span style="color:{DIM}">{t("(처치는 확인되는 보스만)")}</span></div>']
    for name, tries, kills, deaths, countable in sorted(eg.bosses, key=lambda b: -b[1]):
        stat = t("처치 {k} / 도전 {n}", k=kills, n=tries) if countable else t("도전 {n}", n=tries)
        if deaths:
            stat += t(" · 사망 {n}", n=deaths)
        out.append(f'<div style="color:{TEXT}">👑 {html.escape(name)} <span style="color:{DIM}">{stat}</span></div>')
    return "".join(out)


def _league_line(league: str, mode: str, cls_html: str = "") -> str:
    parts = []
    if league.startswith("HC ") and mode and "하드코어" not in mode and "HC" not in mode:
        league = league[3:]  # 하드코어에서 죽어 일반 리그로 옮겨진 캐릭터 (게임 설정의 리그 선택은 HC 로 남아 있다)
    if league:
        parts.append(f"🏳 {html.escape(league)}")
    if mode:
        parts.append(f'<b style="color:{MODE_COLOR.get(mode, DIM)}">{html.escape(t(mode))}</b>')
    cls_line = (f'<br><span style="color:{DIM};font-weight:normal;font-size:small">{cls_html}</span>'
                if cls_html else "")  # 직업·전직은 따로 한 줄 (리그와 합치면 줄이 넘어간다)
    if not parts:
        return cls_line
    return cls_line + f'<br><span style="color:{DIM};font-weight:normal;font-size:small">{" · ".join(parts)}</span>'


def make_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(30, 26, 22))
    p.setPen(QColor(ACCENT))
    p.drawEllipse(4, 4, 56, 56)
    path = QPainterPath()
    path.moveTo(32, 10)
    path.lineTo(40, 32)
    path.lineTo(32, 54)
    path.lineTo(24, 32)
    path.closeSubpath()
    p.setBrush(QColor(ACCENT))
    p.drawPath(path)
    p.end()
    return QIcon(pm)


TIP = "#6fd3c1"  # 🧭 지역 메모 띠·방향 글자
# 카드 안의 종류별 색 띠: 보스(빨강·처치하면 초록) / 보상(보라) / 지역 메모(청록) — 글을 읽기 전에 종류가 보이게
_BAND = "QLabel{{color:{fg};background:rgba({rgb},22);border-left:2px solid {line};padding:1px 0 1px 6px;margin-top:2px}}"
_RGB = {WARN: "255,138,101", OK: "143,209,139", GIFT: "201,160,255", TIP: "111,211,193"}


def _band(lb: QLabel, line: str, fg: str) -> None:
    lb.setStyleSheet(_BAND.format(fg=fg, rgb=_RGB[line], line=line))


_DIR_KO = re.compile(r"(?<![가-힣])(?:북동|북서|남동|남서|북쪽|남쪽|동쪽|서쪽|오른쪽|왼쪽|아래|위(?!치|험))"
                     r"(?:\s*/\s*(?:오른쪽|왼쪽|아래|위(?!치|험)))*(?:\s(?:위|아래)(?![가-힣]))?|\d+시 방향")
_DIR_EN = re.compile(r"\b(?:(?:top|bottom|north|south)[- ]?(?:left|right|east|west)?|left|right(?! away| now)|"
                     r"(?<!pick )up(?! close)|down)(?:\s*/\s*(?:left|right|up|down))*\b|\b\d+ o(?:'|&#x27;)clock\b", re.I)


def directions(text: str) -> str:
    """지역 메모의 방향 말(위/왼쪽, 오른쪽 벽, 북쪽, 3시 방향 …)을 청록 굵게 — 한눈에 방향만 읽히게. text 는 이미 escape 됨."""
    rx = _DIR_KO if re.search(r"[가-힣]", text) else _DIR_EN
    return rx.sub(lambda m: f'<b style="color:{TIP}">{m.group(0)}</b>', text)


def _label(size: int, color: str = TEXT, bold: bool = False, wrap: bool = True) -> QLabel:
    lb = QLabel()
    f = QFont("Malgun Gothic", size)
    f.setBold(bold)
    lb.setFont(f)
    lb.setStyleSheet(f"color:{color}; background:transparent;")
    lb.setWordWrap(wrap)
    lb.setTextFormat(Qt.RichText)
    return lb


class Overlay(QWidget):
    moved = Signal(int, int)
    mode_chosen = Signal(str)  # 새 캐릭터 모드 선택 ("" = 건너뛰기)
    action = Signal(str)  # 오른쪽 위 아이콘: prev / next / rewards / gems

    def __init__(self, settings: dict):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle(t("POE2 새기다"))
        self.setWindowIcon(make_icon())
        self.settings = settings
        self.opacity = float(settings.get("opacity", 0.88))
        self.click_through = False
        self._drag: Optional[QPoint] = None
        self._press_at: Optional[QPoint] = None  # 끌지 않고 누른 것(클릭)인지 가리기
        self.waiting = False  # 게임이 꺼져 있음 (실행 대기 화면)
        self.passive_sources: list = []  # rewards.PassiveSource: 🎁 퀘스트 패시브 표시
        self.zone_tips: dict[str, str] = {}  # 지역 코드 → 🧭 길 찾기 메모 (비우면 표시 안 함)
        self._anchor: Optional[QPoint] = None  # 프로그램/드래그로 정한 위치 (창 높이가 바뀔 때 Windows 가 옮기면 되돌린다)
        self.menu_builder: Optional[Callable[[QMenu], None]] = None

        fs = int(settings.get("font_size", 13))
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(6)

        # 조작 모드 아이콘 줄: 패널 맨 위 오른쪽, 따로 한 줄 (이름·액트 줄과 겹치지 않게). 내용은 _build_tools
        self.tools_row = QHBoxLayout()
        self.tools_row.setContentsMargins(0, 0, 0, 0)
        root.addLayout(self.tools_row)

        head = QHBoxLayout()
        self.char_lbl = _label(fs - 1, TEXT, True)
        self.act_lbl = _label(fs - 2, ACCENT, True, wrap=False)
        head.addWidget(self.char_lbl, 1)
        head.addWidget(self.act_lbl, 0, Qt.AlignRight)
        # 클릭 통과 상태 칩: 늘 보인다 (보스전 한 줄 모드에서도). 조작 중일 때 누르면 클릭 통과로.
        self.ct_chip = QPushButton()
        self.ct_chip.setFont(QFont("Malgun Gothic", max(7, fs - 4)))
        self.ct_chip.setCursor(Qt.PointingHandCursor)
        self.ct_chip.clicked.connect(lambda: self.action.emit("click_through"))
        head.addWidget(self.ct_chip, 0, Qt.AlignRight | Qt.AlignTop)
        root.addLayout(head)
        self.set_click_through_chip(False)

        # 새 캐릭터: 모드 선택 (선택/건너뛰기/진행하면 사라짐)
        self.mode_box = QFrame()
        self.mode_box.setObjectName("modebox")
        self.mode_box.setStyleSheet(
            f"QFrame#modebox{{background:rgba(127,184,255,30);border:1px solid #7fb8ff;border-radius:4px}}"
            f"QPushButton{{background:#2a2622;color:{TEXT};border:1px solid #5a5040;border-radius:3px;padding:2px 6px}}"
            f"QPushButton:hover{{border-color:{ACCENT}}}")
        ml = QVBoxLayout(self.mode_box)
        ml.setContentsMargins(8, 5, 8, 6)
        ml.setSpacing(4)
        self.mode_msg = _label(fs - 2, TEXT, True)
        self.mode_msg.setText(t("새 캐릭터 — 모드를 선택하세요"))
        ml.addWidget(self.mode_msg)
        row = QHBoxLayout()
        row.setSpacing(4)
        for mode in ("소프트코어", "하드코어", "SSF", "HC SSF"):
            b = QPushButton(t(mode))
            b.setFont(QFont("Malgun Gothic", fs - 3))
            b.clicked.connect(lambda _=False, md=mode: self.mode_chosen.emit(md))
            row.addWidget(b)
        row.addStretch(1)
        skip = QPushButton(t("건너뛰기"))
        skip.setFont(QFont("Malgun Gothic", fs - 3))
        skip.clicked.connect(lambda: self.mode_chosen.emit(""))
        row.addWidget(skip)
        ml.addLayout(row)
        self.mode_box.setVisible(False)
        root.addWidget(self.mode_box)

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(3)
        self.bar.setStyleSheet(
            f"QProgressBar{{background:#3a342c;border:none;border-radius:1px}}"
            f"QProgressBar::chunk{{background:{ACCENT};border-radius:1px}}")
        root.addWidget(self.bar)

        self.timer_lbl = _label(fs - 2, DIM)
        root.addWidget(self.timer_lbl)

        self.loc_lbl = _label(fs - 2, DIM)
        root.addWidget(self.loc_lbl)

        card = QFrame()
        card.setObjectName("card")  # QLabel 도 QFrame 이라 이름으로 한정해야 자식에 번지지 않는다
        card.setStyleSheet(
            f"QFrame#card{{background:rgba(232,176,74,28);border-left:3px solid {ACCENT};border-radius:4px}}")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(10, 6, 8, 8)
        cl.setSpacing(2)
        self.step_area = _label(fs - 1, ACCENT, True)
        self.step_text = _label(fs + 2, TEXT, True)
        self.step_boss = _label(fs - 1, WARN, True)  # ⚔ 보스 전투·처치 (빨강 띠, 처치하면 초록)
        self.step_gift = _label(fs - 1, GIFT, True)  # 🎁 보상·표식 (보라 띠)
        self.step_tip = _label(fs - 1, TEXT)  # 🧭 지역 길 찾기 메모 (청록 띠, 방향 말 강조)
        _band(self.step_gift, GIFT, GIFT)
        _band(self.step_tip, TIP, "#d8d2c6")
        cl.addWidget(self.step_area)
        cl.addWidget(self.step_text)
        cl.addWidget(self.step_boss)
        cl.addWidget(self.step_gift)
        cl.addWidget(self.step_tip)
        root.addWidget(card)
        self.card = card

        self.gem_lbl = _label(fs - 2, DIM)  # 빌드 플래너 기준 젬 안내
        root.addWidget(self.gem_lbl)

        self.next_lbl = _label(fs - 1, DIM)
        root.addWidget(self.next_lbl)

        # 창 높이를 줄이지 않아 남는 공간은 여기(영구 보상 줄 위)에만 모은다.
        # 없으면 Qt 가 위쪽 줄 사이에 나눠 넣어, 목록을 펼치거나(Ctrl+Alt+R) 접을 때 위쪽이 들썩인다.
        root.addStretch(1)

        self.foot_lbl = _label(fs - 3, DIM)
        root.addWidget(self.foot_lbl)

        self.reward_lbl = _label(fs - 3, DIM)  # 전체 보상 목록 (Ctrl+Alt+R)
        self.reward_lbl.setVisible(False)
        root.addWidget(self.reward_lbl)
        self.show_rewards = False

        # 보스전 간단 모드: 이 한 줄만 보이고 나머지는 숨긴다
        self.compact_lbl = _label(fs - 1, TEXT, True)
        self.compact_lbl.setVisible(False)
        root.insertWidget(0, self.compact_lbl)
        self.compact = False
        self._full = [w for w in (self.char_lbl, self.act_lbl, self.bar, self.timer_lbl, self.loc_lbl, card,
                                  self.gem_lbl, self.next_lbl, self.foot_lbl, self.reward_lbl, self.mode_box)]

        self.setFixedWidth(int(settings["window"].get("w", 420)))
        self._build_tools(fs)
        self.update_tools()
        self._grow_key = None  # 이 값(캐릭터)이 같은 동안은 창 높이를 줄이지 않는다 (흔들림 방지)
        self._min_h = 0
        # 아이템 비교·정규식·알림은 패널 아래에 붙는 별도 창에 (패널 크기가 변하지 않도록)
        self.toast = Toast(fs, self.width())
        w = settings["window"]
        if w.get("x") is not None:
            self.move(int(w["x"]), int(w.get("y") or 0))

    # ------------------------------------------------------------ 표시
    def render(self, s: Snapshot, notice: str = "", rewards: Optional[list[SlotState]] = None,
               passive_total: int = 0, timer: Optional[TimerView] = None,
               regex: Optional[RegexRule] = None, regex_key: str = "", flash: str = "",
               item_msg: str = "", gems=None, gem_names=None, gem_card: bool = False,
               item_color: str = ACCENT, endgame=None, price_msg: str = "", price_color: str = ACCENT,
               price_tools: tuple = (), price_head: str = "", gear_card: Optional[tuple] = None,
               build_card: Optional[tuple] = None, gear_line: str = "",
               key_hint: str = "") -> None:
        rewards = rewards or []
        self._render_gems(gems, gem_names, hidden=gem_card)
        # 알림 창 카드: 순서 고정 (알림 → 아이템 비교 → 젬 → 정규식)
        cards = []
        if flash:
            cards.append(("", html.escape(flash), OK))
        if item_msg:
            cards.append((t("⚔ 아이템 비교"), item_msg, item_color))
        if price_msg:
            cards.append((price_head or t("💰 시세"), price_msg, price_color, tuple(price_tools)))
        if gear_card:  # 🛡 장비 점검 (머리글, 본문, 색, 아이콘)
            cards.append(gear_card)
        if build_card:  # 📦 받은 빌드 zip 등록 (머리글, 본문, 색, 아이콘)
            cards.append(build_card)
        if gem_card:  # Ctrl+Alt+G
            if gems is not None:
                head, body = _gem_card(gems, gem_names, self.settings.get("game_version", ""))
                cards.append((head, body, ACCENT))
            elif s.character is not None and s.character.name == NEW_CHAR:
                cards.append((t("💎 젬"), t("게임에서 고른 빌드는 2레벨이 된 뒤 캐릭터 선택 화면에 다녀오면 나옵니다.")
                              + f'<br><span style="color:{DIM}">{t("지금 보려면 우클릭 → 빌드 (젬 안내) 에서 고르세요")}</span>', ACCENT))
            else:
                cards.append((t("💎 젬"), f'<span style="color:{WARN}">{t("이 캐릭터에 빌드가 지정되지 않았습니다")}</span>'
                              f'<br><span style="color:{DIM}">{t("우클릭 → 빌드 (젬 안내) 에서 고르세요. 게임에서 골랐다면 캐릭터 선택 화면에 다녀오면 나옵니다")}</span>', WARN))
        if regex and not flash:
            cards.append((f'🔎 {t("{name} 정규식", name=html.escape(regex.name))} <span style="color:{DIM};font-weight:normal">· {t("{key} 복사", key=html.escape(regex_key))}</span>',
                          f'<span style="color:{ACCENT};font-family:Consolas">{html.escape(regex.regex)}</span>',  # 맑은 고딕은 \ 를 ₩ 로 그린다
                          DIM))
        self.toast.set_cards(cards, self.isVisible())
        self._follow()
        self.timer_lbl.setText(_timer_line(timer) if timer else "&nbsp;")  # 비어도 자리 유지
        for lb in (self.step_boss, self.step_gift):  # 보스·보상 표시가 있을 때만 보인다
            lb.setText("")
            lb.setVisible(False)
        self.step_tip.setVisible(False)
        key = (s.character.name, s.character.zone) if s.character else None  # 지역을 옮기면 다시 내용에 맞게
        if key != self._grow_key:
            self._grow_key, self._min_h = key, 0
        self.reward_lbl.setVisible(False)
        c = s.character
        if c is None:
            if self.waiting:
                self.char_lbl.setText(t("PoE2 실행 대기 중"))
                self.loc_lbl.setText(t("게임에 접속하면 캐릭터를 자동으로 이어서 추적합니다."))
            else:
                self.char_lbl.setText(t("캐릭터 없음"))
                self.loc_lbl.setText(t("게임에서 지역을 이동하면 자동으로 인식합니다."))
            self.act_lbl.setText("")
            self.step_area.setText("")
            self.step_text.setText(t("대기 중…"))
            self.next_lbl.setText("")
            self.foot_lbl.setText(notice)
            self._fit()
            return

        if c.name == UNKNOWN_CHAR:
            self.char_lbl.setText(t("캐릭터 확인 중") + _league_line(s.league, c.mode))
            self.act_lbl.setText("")
            self.loc_lbl.setText(f"📍 {html.escape(c.area_name or c.zone or t('접속 중'))}")
            self.step_area.setText("")
            self.step_text.setText(t("레벨업·보상·사망 메시지가 나오면 자동으로 확정됩니다."))
            self.next_lbl.setText(t("우클릭 → 캐릭터 메뉴에서 직접 고를 수도 있습니다."))
            self.foot_lbl.setText(notice)
            self.foot_lbl.setVisible(bool(notice))
            self._fit()
            return

        name = t("새 캐릭터 (이름 확인 중)") if c.name == NEW_CHAR else html.escape(c.name)
        # 첫 줄은 이름·레벨만 (전직 이름이 길면 줄이 밀린다), 직업·전직은 리그 줄로
        cls = f'<span style="color:{TEXT}">{html.escape(tcls(c.cls))}</span>' if c.cls else ""
        if c.ascension:
            cls += t(" {n}차", n=c.ascension)
        if c.deaths:  # 이 캐릭터 누적 사망 (로그의 "사망했습니다")
            cls += f' · <span style="color:{WARN}">☠ {c.deaths}</span>'
        tag ="" if s.confirmed else f' <span style="color:{DIM};font-weight:normal">{t("(추정)")}</span>'
        if c.campaign_done or ENDGAME in c.splits:  # 캠페인을 끝낸 캐릭터
            tag += f' <span style="color:{ACCENT}">{t("🏁 완주")}</span>'
        league = _league_line(s.league, c.mode, cls)
        self.char_lbl.setText(f"{name} · Lv {c.level}{tag}{league}")

        step = s.step
        if step:
            self.act_lbl.setText(f"{tact(step.act)}  {step.index + 1}/{s.total}")
            self.bar.setMaximum(max(1, s.total - 1))
            self.bar.setValue(step.index)

        loc = html.escape(c.area_name or c.zone or "-")
        loc_html = f"📍 {loc}"
        if c.area_level and not is_town(c.zone):  # 마을은 안전 지대라 레벨·경험치 표시 없음
            gap = c.area_level - c.level
            color = WARN if gap >= 3 else (OK if gap <= 0 else DIM)
            # 한 줄에 들어가게 짧게: 레벨 차이 "(−6)" 는 빼고 색(주황 = 지역이 3 이상 높음)과 경험치 적정 범위로
            loc_html += f' · <span style="color:{color}">Lv {c.area_level}</span>'
            loc_html += " · " + _xp_badge(c.level, c.area_level)
        if s.new_act and not is_town(c.zone):  # 새 패치(1.0 액트 5·6 등)로 생긴 지역: 진행은 그대로
            loc_html += f' · <span style="color:{WARN}">{t("가이드에 없는 {act} 지역", act=html.escape(tact(s.new_act)))}</span>'
        elif s.off_route and not is_town(c.zone) and endgame is None:  # 캠페인을 끝낸 캐릭터는 가이드 경로가 없다
            loc_html += f' · <span style="color:{WARN}">{t("가이드 경로 밖")}</span>'
        self.loc_lbl.setText(loc_html)

        if step:
            self.step_area.setText(html.escape(step.area))
            self.step_text.setText(rich(step.text) or t("이동"))
            here = s.character.zone if s.character else ""  # 하위 지역(집정관의 능묘 등)에 있으면 그 지역 메모
            if endgame is not None:  # 캠페인을 끝낸 캐릭터: 마지막 단계 문구 대신 엔드게임 기록
                self.step_area.setText(t("🗺 엔드게임"))
                self.step_text.setText(_endgame_html(endgame))
            elif tip := self.zone_tips.get(here) or self.zone_tips.get(step.zone):
                self.step_tip.setText("🧭 " + directions(html.escape(tip)))
                self.step_tip.setVisible(True)
            parts, fight = [], []  # 보상·표식(보라 띠) / 보스(빨강 띠)
            if marker := s.flags.get("marker"):
                parts.append(f'<span style="color:{TEXT}">◆ {html.escape(marker)}</span>')
            for label, st in s.flags.get("sub", {}).items():  # 하위 지역 보스 (집정관, 배우자 등)
                icon, color, word = {"engaged": ("⚔", WARN, t("전투 중")), "killed": ("✓", OK, t("처치")),
                                     "died": ("☠", WARN, t("에게 사망"))}.get(st, ("", DIM, st))
                fight.append((f'<span style="color:{color}">{icon} {html.escape(label)} {word}</span>', st))
            boss = html.escape(s.boss)
            state = s.flags.get("boss")
            if state == "engaged":
                fight.append((f'<span style="color:{WARN}">{t("⚔ {boss} 전투 중", boss=boss)}</span>', state))
            elif state == "killed":
                fight.append((f'<span style="color:{OK}">{t("✓ {boss} 처치", boss=boss)}</span>', state))
            elif state == "died":
                fight.append((f'<span style="color:{WARN}">{t("☠ {boss}에게 사망", boss=boss)}</span>', state))
            if fight:  # 모두 처치했으면 초록 띠, 아니면 빨강
                done = all(st == "killed" for _, st in fight)
                _band(self.step_boss, OK if done else WARN, OK if done else WARN)
                self.step_boss.setText(" · ".join(h for h, _ in fight))
                self.step_boss.setVisible(True)
            gifts = [html.escape(r.slot.brief + (t(" (확인 전)") if r.slot.unverified else "")) + (f' <span style="color:{DIM}">{t("· 추천: {tip}", tip=html.escape(r.slot.tip))}</span>' if r.slot.tip else "")
                     for r in rewards if not r.done and r.slot.on(step.zone, step.text)]
            passive = [src for src in self.passive_sources if src.on(step.zone, step.text)]
            if passive and s.flags.get("passive"):  # 이 단계에서 이미 받음
                parts.append(f'<span style="color:{OK}">{t("✓ 퀘스트 패시브 +2 받음")}</span>')
            elif passive:
                gifts += [t("퀘스트 패시브 +2 ({src})", src=html.escape(src.label)) for src in passive]
            if gifts:
                parts.append("🎁 " + " · ".join(gifts))
            if parts:
                self.step_gift.setText(" · ".join(parts))
                self.step_gift.setVisible(True)
        rows = []
        if s.upcoming:  # 바로 다음 단계만 전체 문구, 그 뒤는 지역 이름만
            st = s.upcoming[0]
            rows.append(f'<div><span style="color:{TEXT}">{html.escape(st.area)}</span> — {rich(st.text)}</div>')
            if rest := s.upcoming[1:]:
                rows.append(f'<div style="font-size:small;color:#6f685c">→ '
                            + " → ".join(html.escape(x.area) for x in rest) + "</div>")
        self.next_lbl.setText("".join(rows))

        foot = [gear_line] if gear_line else []  # 🛡 모자란 저항 (하드코어: 늘 보이게)
        if rewards:
            done = sum(r.done for r in rewards)
            line = (t("🏆 영구 보상 {v}", v=f'<b style="color:{TEXT}">{done}/{len(rewards)}</b>')
                    + t(" · 퀘스트 패시브 {v}", v=f'<b style="color:{TEXT}">{c.passive_points}/{passive_total}</b>'))
            left = [r.slot for r in rewards if not r.done and step and r.slot.act == step.act]
            if left:  # 이름은 🏆(Ctrl+Alt+R) 에서 — 패널에서는 개수만 (줄이 2~3줄로 꺾이던 문제)
                line += t(" · {act} 남음 {n}개", act=html.escape(tact(step.act)),
                          n=f'<span style="color:{GIFT}">{len(left)}</span>')
            foot.append(line)
            if self.show_rewards:
                self.reward_lbl.setText(_reward_list(rewards) + (_split_table(timer) if timer else "")
                                        + (_endgame_detail(endgame) if endgame else ""))  # 젬은 젬 카드(Ctrl+Alt+G)에
                self.reward_lbl.setVisible(True)
        if notice:
            foot.append(notice)
        if key_hint:  # 클릭 통과 상태도 이 줄 맨 앞 🔒 로
            foot.append(f'<span style="color:#8a8272">{key_hint}</span>')
        elif self.click_through:
            foot.append(t("🔒 클릭 통과 중 (Ctrl+Alt+T 해제)"))
        self.foot_lbl.setText("<br>".join(foot))
        self.foot_lbl.setVisible(bool(foot))
        self._fit()

    def _fit(self) -> None:
        """폭은 고정, 높이는 줄바꿈된 내용에 딱 맞게 (adjustSize 는 줄어들지 않는 경우가 있다)."""
        lay = self.layout()
        # 할 일 카드는 테두리·여백 때문에 전체 높이 계산에서 줄바꿈이 작게 잡힐 때가 있다(글자 겹침·잘림)
        # → 카드의 실제 폭 기준으로 필요한 높이를 최소 높이로 정해 둔다.
        m = lay.contentsMargins()
        card_w = self.card.width() if self.card.width() > 0 else self.width() - m.left() - m.right()
        self.card.setMinimumHeight(self.card.layout().totalHeightForWidth(card_w))
        lay.activate()
        h = lay.heightForWidth(self.width()) if lay.hasHeightForWidth() else lay.sizeHint().height()
        h = max(h, lay.minimumSize().height())
        if not self.show_rewards:  # 전체 목록을 펼친 경우만 예외
            h = max(h, self._min_h)
            self._min_h = h
        self.setFixedHeight(h)
        self._follow()

    # ------------------------------------------------------------ 그리기/조작
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bg = QColor(BG)
        bg.setAlphaF(self.opacity)
        p.setBrush(bg)
        p.setPen(QColor(90, 78, 60, 160))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)

    def set_click_through_chip(self, on: bool) -> None:
        """🔒 통과(게임 클릭이 그대로 지나감) / 🖱 조작(패널을 누르고 끌 수 있음 — 게임 클릭을 막는다)."""
        color, bg = (OK, "rgba(143,209,139,30)") if on else (ACCENT, "rgba(232,176,74,45)")
        self.ct_chip.setText(t("🔒 통과") if on else t("🖱 조작"))
        self.ct_chip.setToolTip(t("클릭 통과 중 — Ctrl+Alt+T 로 끄기") if on
                                else t("패널 조작 중 (게임 클릭을 막음) — 누르거나 Ctrl+Alt+T 로 클릭 통과"))
        self.ct_chip.setStyleSheet(f"QPushButton{{color:{color};background:{bg};border:1px solid {color};"
                                   f"border-radius:7px;padding:0px 6px}}")
        if getattr(self, "compact", False) and getattr(self, "_compact_html", ""):
            self.render_compact(self._compact_html)  # 한 줄 모드 맨 앞 아이콘도 바로
        if hasattr(self, "tools"):
            self.update_tools()

    def render_compact(self, html_text: str) -> None:
        """보스전: 한 줄만 남기고 알림 창도 숨긴다."""
        if not self.compact:
            self.compact = True
            for w in self._full:
                w.setVisible(False)
            self.ct_chip.setVisible(False)
            self.compact_lbl.setVisible(True)
            self.toast.set_cards([], False)
            self.update_tools()
        # 한 줄 모드: 칩 대신 맨 앞 아이콘으로 클릭 통과 상태 (칩 줄이 따로 생기면 두 줄이 된다)
        self._compact_html = html_text
        mark = (f'<span style="color:{OK}">🔒</span> ' if self.click_through
                else f'<span style="color:{ACCENT}">🖱</span> ')
        self.compact_lbl.setText(mark + html_text)
        self._min_h = 0
        self._fit()

    def leave_compact(self) -> None:
        if not self.compact:
            return
        self.compact = False
        self.compact_lbl.setVisible(False)
        self.ct_chip.setVisible(True)
        for w in self._full:
            if w not in (self.reward_lbl, self.mode_box):  # 이 둘은 render 가 필요할 때만 켠다
                w.setVisible(True)
        self._min_h = 0
        self.update_tools()

    def show_mode_prompt(self, show: bool) -> None:
        if show:
            self.mode_msg.setText(t("새 캐릭터 — 모드를 선택하세요") + (
                t(" (Ctrl+Alt+T 로 클릭 통과를 끄고 선택)") if self.click_through else ""))
        if show != self.mode_box.isVisible():
            self.mode_box.setVisible(show)
            self._min_h = 0  # 선택 줄이 사라지면 창을 줄인다
            self._fit()

    def _render_gems(self, gems, names, hidden: bool = False) -> None:
        """패널에는 다음에 쓸 젬 한 줄만 (전체 세팅은 젬 카드 Ctrl+Alt+G). 젬 카드가 열려 있으면 숨김."""
        show = gems is not None and not hidden and bool(gems.upcoming)
        self.gem_lbl.setVisible(show)
        if not show:
            return
        nxt = gems.upcoming[0].lo
        soon = " · ".join(html.escape(names(g.id)) for g in gems.upcoming if g.lo == nxt)
        self.gem_lbl.setText(f'💎 <span style="color:{DIM}">{t("다음 Lv {lv}:", lv=nxt)}</span> '
                             f'<span style="color:{GIFT}">{soon}</span>')

    def _clamped(self, pos: QPoint) -> QPoint:
        """pos 에 창을 두었을 때 화면 안에 들어오는 위치 (위쪽이 잘리면 캐릭터 줄이 안 보인다)."""
        center = pos + QPoint(self.width() // 2, self.height() // 2)
        screen = QGuiApplication.screenAt(center) or QGuiApplication.screenAt(QCursor.pos())             or QGuiApplication.primaryScreen()
        a = screen.availableGeometry()
        x = min(max(pos.x(), a.left()), a.right() + 1 - self.width())
        y = min(max(pos.y(), a.top()), a.bottom() + 1 - min(self.height(), a.height()))
        return QPoint(x, y)

    def clamp_to_screen(self) -> None:
        p = self._clamped(self.pos())
        if p != self.pos():
            self.move(p)

    def _follow(self) -> None:
        self.toast.follow(self.frameGeometry())

    def move(self, *args) -> None:
        super().move(*args)
        self._anchor = self.pos()

    def moveEvent(self, e):
        super().moveEvent(e)
        self._follow()
        # 높이가 커질 때 Windows 가 창을 위로 끌어올리는 경우가 있다 (화면 위로 잘림) → 정한 위치로 되돌린다
        if self._drag is None and self._anchor is not None and e.pos() != self._anchor:
            QTimer.singleShot(0, self._restore_anchor)

    def _restore_anchor(self) -> None:
        if self._drag is None and self._anchor is not None and self.pos() != self._anchor:
            super().move(self._anchor)

    def setVisible(self, visible: bool) -> None:
        super().setVisible(visible)
        self.toast.set_cards(self.toast.cards, visible)

    def setWindowOpacity(self, value: float) -> None:
        super().setWindowOpacity(value)  # 글자까지 함께 투명하게 (사용자 선택)
        self.toast.setWindowOpacity(value)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._press_at = e.globalPosition().toPoint()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            # 옮길 위치를 먼저 화면 안으로 맞춘 뒤 한 번만 옮긴다 (밖으로 갔다 되돌아오면 가장자리에서 떨린다)
            p = self._clamped(e.globalPosition().toPoint() - self._drag)
            if p != self.pos():
                self.move(p)

    def mouseReleaseEvent(self, e):
        clicked = (self._press_at is not None
                   and (e.globalPosition().toPoint() - self._press_at).manhattanLength() < 5)
        self._press_at = None
        if self._drag is not None:
            self._drag = None
            self.clamp_to_screen()
            self.moved.emit(self.x(), self.y())
        if clicked and self.compact:  # 보스전 한 줄을 클릭 = 일반 패널로 펼치기 (끌어서 옮긴 건 제외)
            self.action.emit("expand")

    # ------------------------------------------------------------ 맨 위 아이콘 줄 (🖱 조작 모드일 때)
    # 패널 폭을 채우는 글자 버튼 (아이콘만 있으면 오른쪽에 몰려 왼쪽이 비고, 뜻도 알기 어렵다)
    TOOLS = (("◀ 이전", "prev", "이전 단계 (Ctrl+Alt+←)"), ("다음 ▶", "next", "다음 단계 (Ctrl+Alt+→)"),
             ("🏆 보상", "rewards", "영구 보상·구간 기록 (Ctrl+Alt+R)"), ("💎 젬", "gems", "젬 카드 (Ctrl+Alt+G)"),
             ("🛡 장비", "gear", "장비 점검"),
             ("⚙ 메뉴", "menu", "전체 메뉴 (우클릭과 같음)"))

    def _build_tools(self, fs: int) -> None:
        self.tools = QWidget(self)
        self.tools.setStyleSheet(
            "QWidget{background:rgba(255,255,255,10);border-radius:5px}"
            f"QPushButton{{color:{TEXT};background:transparent;border:none;padding:2px 2px}}"
            f"QPushButton:hover{{color:{ACCENT};background:rgba(232,176,74,40);border-radius:4px}}")
        lay = QHBoxLayout(self.tools)
        lay.setContentsMargins(3, 1, 3, 1)
        lay.setSpacing(0)
        for icon, key, tip in self.TOOLS:
            b = QPushButton(t(icon), self.tools)
            b.setFont(QFont("Malgun Gothic", max(8, fs - 4)))
            b.setToolTip(t(tip))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key, w=b: self._tool(k, w))
            lay.addWidget(b, 1)
        self.tools.hide()
        self.tools_row.addWidget(self.tools, 1)

    def _tool(self, key: str, button: QWidget) -> None:
        if key == "menu":
            if self.menu_builder:
                m = QMenu(self)
                self.menu_builder(m)
                m.exec(button.mapToGlobal(QPoint(0, button.height())))
        else:
            self.action.emit(key)

    def update_tools(self) -> None:
        """아이콘 줄: 🖱 조작 모드면 늘 보이고, 🔒 클릭 통과 중(누를 수 없음)·보스전 한 줄 모드에선 숨긴다."""
        show = not self.click_through and not self.compact
        if show != self.tools.isVisibleTo(self):
            self.tools.setVisible(show)
            self._min_h = 0  # 한 줄이 늘고 줄어든다
            if hasattr(self, "toast"):  # 처음 만들 때는 아직 알림 창이 없다
                self._fit()

    def contextMenuEvent(self, e):
        if self.menu_builder:
            m = QMenu(self)
            self.menu_builder(m)
            m.exec(e.globalPos())


class _WheelLabel(QLabel):
    """시세 카드의 조건 한 줄: 누르면 켜고 끄기(링크), 휠로 수치 올리고 내리기."""

    def __init__(self, key: str, emit, *args):
        super().__init__(*args)
        self.key, self._emit = key, emit

    def wheelEvent(self, e):
        dy = e.angleDelta().y()
        if dy:
            self._emit(f"w:{self.key}:{1 if dy > 0 else -1}")
        e.accept()


class PadMenu(QWidget):
    """🎮 컨트롤러 메뉴 (L3 + R3 를 누르고 있는 동안): 항목 전체를 세로로, 지금 고른 항목을 강조.
    패널을 숨긴 동안에도 뜬다. 마우스는 통과 (게임 조작을 막지 않게)."""

    def __init__(self, fs: int):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle(t("POE2 새기다 컨트롤러 메뉴"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.label = _label(fs, TEXT, wrap=False)
        self.label.setStyleSheet(f"color:{TEXT};background:rgba(14,12,10,235);border:2px solid {ACCENT};"
                                 "border-radius:6px;padding:8px 14px")
        lay.addWidget(self.label)

    def show_items(self, labels: list[str], index: int, pos: QPoint) -> None:
        rows = []
        for i, text in enumerate(labels):
            if i == index:
                rows.append(f'<div style="color:#14110d;background-color:{ACCENT};font-weight:bold">&nbsp;▶ {html.escape(text)}&nbsp;</div>')
            else:
                rows.append(f'<div style="color:{DIM}">&nbsp;&nbsp;&nbsp;{html.escape(text)}</div>')
        foot = f'<div style="color:{DIM};font-size:small;margin-top:4px">{t("오른쪽 스틱 ↑↓ 고르기 · → 실행 · ← 닫기")}</div>'
        self.label.setText(f'<div style="color:{ACCENT};font-weight:bold">🎮 {t("컨트롤러 메뉴")}</div>' + "".join(rows) + foot)
        self.adjustSize()
        self.move(pos)
        self.show()
        self.raise_()


class Toast(QWidget):
    """가이드 패널 바로 아래(공간이 없으면 위)에 붙는 알림 창. 카드(머리글+본문)를 위아래로 쌓는다."""
    link = Signal(str)  # 카드 안 링크 (시세: 조건 켜고 끄기 f:N / o:status, 거래소 열기 http…)

    def __init__(self, fs: int, width: int):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle(t("POE2 가이드 알림"))
        self.fs = fs
        self.cards: list[tuple[str, str, str]] = []
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(6)
        self.setFixedWidth(width)

    def set_cards(self, cards: list[tuple[str, str, str]], parent_visible: bool) -> None:
        """cards: [(머리글 html, 본문 html, 테두리 색)]"""
        if cards != self.cards:
            self.cards = list(cards)
            while self.lay.count():
                w = self.lay.takeAt(0).widget()
                if w:
                    w.deleteLater()
            built = [self._sized(head, body, color, tools[0] if tools else ()) for head, body, color, *tools in cards]
            # 카드가 여럿이면 화면 아래로 길어진다 → 화면 높이의 절반을 넘으면 아래 카드부터 머리글만 (✕ 로 닫으면 다시 펼쳐짐)
            scr = self.screen()
            cap = int(scr.availableGeometry().height() * 0.5) if scr else 10 ** 6
            gap = self.lay.spacing()
            total = lambda: sum(h for _, h in built) + gap * max(0, len(built) - 1)
            for i in range(len(built) - 1, 0, -1):
                if total() <= cap:
                    break
                head, _, color, *tools = cards[i]
                if head:
                    built[i][0].deleteLater()
                    built[i] = self._sized(head + f' <span style="color:{DIM};font-weight:normal">…</span>', "", color,
                                           tools[0] if tools else ())
            for card, h in built:
                self.lay.addWidget(card)
                card.show()  # 이미 떠 있는 창에 새로 넣은 카드는 직접 보이게 해야 한다
            if cards:
                self.setFixedHeight(total())
        self.setVisible(bool(cards) and parent_visible)

    def _sized(self, head: str, body, color: str, tools: tuple = ()) -> tuple[QFrame, int]:
        """카드 + 폭 기준 높이 (줄바꿈 글자 높이를 계산해 고정)."""
        card = self._card(head, body, color, tools)
        cl = card.layout()
        cl.activate()
        h = cl.totalHeightForWidth(self.width()) if cl.hasHeightForWidth() else card.sizeHint().height()
        card.setFixedHeight(h)
        return card, h

    def _card(self, head: str, body: str, color: str, tools: tuple = ()) -> QFrame:
        """tools: 머리글 오른쪽 아이콘 [(아이콘, 링크, 설명)] — 메인 패널 오른쪽 위 아이콘과 같은 모양 (시세: ↗ 거래소, ✕ 닫기)."""
        f = QFrame()
        f.setObjectName("tcard")
        f.setStyleSheet(f"QFrame#tcard{{background:rgba(14,12,10,242);border:2px solid {color};border-radius:6px}}"
                        f"QPushButton{{color:{TEXT};background:transparent;border:none;padding:0px 4px}}"
                        f"QPushButton:hover{{color:{ACCENT};background:rgba(232,176,74,40);border-radius:4px}}")
        lay = QVBoxLayout(f)
        lay.setContentsMargins(10, 6, 10, 8)
        lay.setSpacing(3)
        if head:
            h = _label(self.fs - 1, color, True)
            h.setText(head)
            if tools:
                row = QHBoxLayout()
                row.setContentsMargins(0, 0, 0, 0)
                row.setSpacing(0)
                row.addWidget(h, 1)
                for icon, href, tip in tools:
                    btn = QPushButton(icon)
                    btn.setFont(QFont("Segoe UI Emoji", max(8, self.fs - 4)))
                    btn.setToolTip(tip)
                    btn.setCursor(Qt.PointingHandCursor)
                    btn.clicked.connect(lambda _=False, u=href: self.link.emit(u))
                    row.addWidget(btn)
                lay.addLayout(row)
            else:
                lay.addWidget(h)
        if isinstance(body, tuple):  # 시세 카드: (위 html, [(키, 조건 한 줄 html)], 아래 html)
            top, rows, bottom = body
            parts = [("", top)] + list(rows) + [("", bottom)]
        else:
            parts = [("", body)]
        for key, part in parts:
            if not part:
                continue
            b = _label(self.fs - 2, TEXT)
            if key:
                b = _WheelLabel(key, self.link.emit)
                b.setFont(QFont("Malgun Gothic", self.fs - 2))
                b.setStyleSheet(f"color:{TEXT}; background:transparent;")
                b.setWordWrap(True)
                b.setTextFormat(Qt.RichText)
            if "<a " in part:  # 조건 켜고 끄기, 다시 검색 / 장비 칸 아이콘 (tip: 마우스를 올리면 이름)
                b.setTextInteractionFlags(Qt.LinksAccessibleByMouse)
                b.linkActivated.connect(self.link.emit)
                b.linkHovered.connect(self._hover)
            b.setText(part)
            lay.addWidget(b)
        return f

    @staticmethod
    def _hover(href: str) -> None:
        if href.startswith("tip:"):
            tip = href[4:]
            QToolTip.showText(QCursor.pos(), tip.partition("|")[2] if tip.startswith("g:") else tip)
        else:
            QToolTip.hideText()

    def setWindowOpacity(self, value: float) -> None:
        super().setWindowOpacity(max(value, 0.9))  # 카드는 패널보다 덜 투명하게 (읽기 쉽게)

    def follow(self, g) -> None:
        """패널 아래, 자리가 없으면 위, 둘 다 없으면(패널이 길 때) 패널 오른쪽 위에 붙인다."""
        scr = QGuiApplication.screenAt(g.center()) or self.screen()
        screen = scr.availableGeometry() if scr else None
        x, y = g.left(), g.bottom() + 6
        if screen is not None and y + self.height() > screen.bottom():
            y = g.top() - self.height() - 6
            if y < screen.top():
                x, y = g.right() + 6, max(screen.top(), g.top())
                if x + self.width() > screen.right():
                    x = g.left() - self.width() - 6
        self.move(x, y)
