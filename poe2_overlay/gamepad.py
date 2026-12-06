"""컨트롤러 조합으로 오버레이 조작 (이슈 #1).

- Windows XInput 으로 컨트롤러 상태를 **읽기만** 한다. 게임에는 아무 입력도 보내지 않는다.
  그래서 게임도 같은 입력을 받는다 — 게임이 무시하는 조합만 쓸 수 있다.
- 2026-12-06 한국어 클라이언트 컨트롤러 모드 확인 (8BitDo Ultimate 2, X-input):
  - D-패드는 게임 화면에서 물약, 소지품창에서 커서 이동 → R3 + D-패드 조합은 뺐다.
  - L3 + R3 를 1초 누르고 있는 것은 게임 반응 없음 (빠르게 한 번 = 아이템 설명창, R3 = 경험치 툴팁 정도).
- 그래서 L3 + R3 하나로: 1초 누르면 메뉴가 뜨고, 누르고 있는 동안 0.8초마다 다음 항목, 떼면 그 항목 실행.
  1초 전에 떼면 아무것도 하지 않는다.
- 조합 판정(Combos)은 순수 로직이라 테스트할 수 있고, 읽기(XInput)는 ctypes 로 따로.
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from typing import Callable, Optional

L3, R3 = 0x0040, 0x0080
HOLD_SECONDS = 1.0  # 이만큼 누르면 메뉴
CYCLE_SECONDS = 0.8  # 누르고 있는 동안 다음 항목으로 넘어가는 간격
# 메뉴 항목 (자주 쓰는 순): 숨기기/보이기가 첫 항목이라 1초 누르고 떼면 지금처럼 숨기기/보이기
MENU = ("toggle", "gems", "rewards", "next", "prev")


class Combos:
    """버튼 상태(비트 마스크)를 시간 순서로 받아 이벤트를 돌려준다.
    ("menu", i): 메뉴를 열거나 i 번째 항목으로 넘어감 / ("pick", i): 손을 떼서 i 번째 항목 선택."""

    def __init__(self, size: int = len(MENU)) -> None:
        self.size = size
        self.since: Optional[float] = None
        self.index = -1  # -1 = 아직 메뉴 전

    def feed(self, buttons: int, now: float) -> list[tuple[str, int]]:
        both = bool(buttons & L3 and buttons & R3)
        if both:
            if self.since is None:
                self.since, self.index = now, -1
            held = now - self.since
            if held >= HOLD_SECONDS:
                i = int((held - HOLD_SECONDS) / CYCLE_SECONDS) % self.size
                if i != self.index:
                    self.index = i
                    return [("menu", i)]
            return []
        out = [("pick", self.index)] if self.since is not None and self.index >= 0 else []
        self.since, self.index = None, -1
        return out


class _Gamepad(ctypes.Structure):
    _fields_ = [("wButtons", wintypes.WORD), ("bLeftTrigger", ctypes.c_ubyte), ("bRightTrigger", ctypes.c_ubyte),
                ("sThumbLX", ctypes.c_short), ("sThumbLY", ctypes.c_short),
                ("sThumbRX", ctypes.c_short), ("sThumbRY", ctypes.c_short)]


class _State(ctypes.Structure):
    _fields_ = [("dwPacketNumber", wintypes.DWORD), ("Gamepad", _Gamepad)]


def _load_xinput():
    for name in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
        try:
            dll = ctypes.WinDLL(name)
            fn = dll.XInputGetState
            fn.argtypes = (wintypes.DWORD, ctypes.POINTER(_State))
            fn.restype = wintypes.DWORD
            return fn
        except (OSError, AttributeError):
            continue
    return None


class Reader:
    """연결된 XInput 컨트롤러(0~3번)의 버튼을 합쳐 읽는다. 없으면 0.
    연결이 없을 때는 2초에 한 번만 다시 찾는다 (빈 칸 확인이 느려서)."""

    RESCAN = 2.0

    def __init__(self) -> None:
        self._get = _load_xinput()
        self._slots: list[int] = []
        self._scanned = 0.0
        self.available = self._get is not None

    def buttons(self) -> int:
        if self._get is None:
            return 0
        now = time.monotonic()
        if not self._slots and now - self._scanned < self.RESCAN:
            return 0
        slots = self._slots if self._slots else range(4)
        if not self._slots:
            self._scanned = now
        st, total, live = _State(), 0, []
        for i in slots:
            if self._get(i, ctypes.byref(st)) == 0:
                live.append(i)
                total |= st.Gamepad.wButtons
        self._slots = live
        return total

    @property
    def connected(self) -> bool:
        return bool(self._slots)


class Controller:
    """읽기 + 조합 판정. poll() 을 30Hz 정도로 부르면
    on_menu(항목들, 고른 번호) — 메뉴가 열리거나 항목이 넘어갈 때, on_pick(항목 이름) — 손을 뗐을 때.
    items(): 지금 메뉴 항목 (메뉴를 열 때 정한다 — 패널을 숨긴 동안은 '보이기' 하나만)."""

    def __init__(self, on_menu: Callable[[tuple, int], None], on_pick: Callable[[str], None],
                 reader: Optional[Reader] = None, items: Callable[[], tuple] = lambda: MENU) -> None:
        self.reader = reader or Reader()
        self.combos = Combos()
        self.on_menu, self.on_pick, self.items = on_menu, on_pick, items
        self._menu: tuple = MENU

    def poll(self) -> None:
        buttons = self.reader.buttons()
        if self.combos.index < 0 and self.combos.since is not None:  # 메뉴가 열리기 전: 항목을 지금 상태로 정해 둔다
            self._menu = self.items()
            self.combos.size = len(self._menu)
        for kind, i in self.combos.feed(buttons, time.monotonic()):
            if kind == "menu":
                self.on_menu(self._menu, i)
            else:
                self.on_pick(self._menu[i])
