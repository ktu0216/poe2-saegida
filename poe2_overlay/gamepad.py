"""컨트롤러로 오버레이 조작 (이슈 #1).

- Windows XInput 으로 컨트롤러 상태를 **읽기만** 한다. 게임에는 아무 입력도 보내지 않는다.
  그래서 게임도 같은 입력을 받는다 — 게임에 해가 없는 입력만 쓸 수 있다.
- 2026-12-06 한국어 클라이언트 컨트롤러 모드 확인 (8BitDo Ultimate 2, X-input):
  - D-패드: 게임 화면 물약, 소지품창 커서 이동 → 쓰지 않는다.
  - L3: 바닥 아이템 이름 표시. R3: 게임 화면 경험치 툴팁, 소지품창 살펴보기 모드.
  - L3 + R3 를 1초 누르고 있기: 게임 반응 없음 (빠르게 한 번 = 아이템 설명창, R3 = 경험치 툴팁).
  - 오른쪽 스틱: 게임 화면에서는 캐릭터가 바라보는 방향만 바뀜 (소지품창에서는 커서가 끝으로).
- 그래서: L3 + R3 를 1초 누르면 메뉴가 **열린 채로 남고**, 오른쪽 스틱 ↑↓ 로 고르고 → 로 실행(메뉴는 그대로 —
  같은 동작을 여러 번), ← 또는 L3 + R3 1초로 닫는다. 아무것도 안 하면 몇 초 뒤 닫힌다.
  패널을 숨긴 동안은 L3 + R3 1초 = 바로 보이기.
- R3 를 빠르게 두 번 눌러도 L3 + R3 1초와 같다 (2026-12-06 확인: 게임 화면은 경험치 툴팁만,
  소지품창은 살펴보기 모드가 켜졌다 꺼짐 → 결국 그대로).
  (처음엔 누르고 있는 시간으로 항목을 고르게 했는데, 여러 번 해야 하는 동작마다 1초씩 눌러야 해 쓰기 나빴다.)
- 입력 판정(Combos)은 순수 로직이라 테스트할 수 있고, 읽기(XInput)는 ctypes 로 따로.
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from typing import Callable, Optional

L3, R3 = 0x0040, 0x0080
HOLD_SECONDS = 1.0  # L3 + R3 를 이만큼 누르면 열기/닫기
DOUBLE_TAP = 0.4  # R3 를 이 안에 두 번 누르면 열기/닫기
PUSH, RELEASE = 20000, 12000  # 오른쪽 스틱을 '민' 것으로 보는 값 / 다시 가운데로 돌아온 것으로 보는 값 (최대 32767)
REPEAT_DELAY, REPEAT_EVERY = 0.45, 0.18  # ↑↓ 를 밀고 있으면 이만큼 뒤부터 반복
IDLE_CLOSE = 8.0  # 메뉴를 열어 두고 아무것도 안 하면 닫는다
MENU = ("next", "prev", "gems", "rewards", "toggle")  # 단계 이동을 가장 자주 쓴다 → 위에


class Combos:
    """(버튼, 오른쪽 스틱 x, y, 시각)을 받아 이벤트를 돌려준다.
    "chord": L3 + R3 를 1초 (한 번 누르는 동안 한 번) 또는 R3 빠르게 두 번 / "up"·"down": 스틱 ↑↓ (밀고 있으면 반복) /
    "right"·"left": 스틱 →← (한 번 밀 때 한 번)."""

    def __init__(self) -> None:
        self.since: Optional[float] = None
        self.fired = False
        self.dir = ""  # 지금 밀고 있는 방향
        self.next_repeat = 0.0
        self.r3 = False  # 지난번에 R3 가 눌려 있었나
        self.tap = -1.0  # 마지막으로 R3 만 누르기 시작한 시각

    def feed(self, buttons: int, rx: int, ry: int, now: float) -> list[str]:
        out = []
        if buttons & L3 and buttons & R3:
            if self.since is None:
                self.since, self.fired = now, False
            elif not self.fired and now - self.since >= HOLD_SECONDS:
                self.fired = True
                out.append("chord")
        else:
            self.since = None
        r3 = bool(buttons & R3)
        if r3 and not self.r3 and not buttons & L3:  # R3 만 새로 눌림
            if self.tap >= 0 and now - self.tap <= DOUBLE_TAP:
                out.append("chord")
                self.tap = -1.0
            else:
                self.tap = now
        self.r3 = r3
        d = self._direction(rx, ry)
        if d and d != self.dir:
            out.append(d)
            self.next_repeat = now + REPEAT_DELAY
        elif d and d in ("up", "down") and now >= self.next_repeat:
            out.append(d)
            self.next_repeat = now + REPEAT_EVERY
        self.dir = d
        return out

    def _direction(self, x: int, y: int) -> str:
        """크게 민 축 하나. 이미 밀고 있던 방향은 RELEASE 까지 유지 (흔들림 방지)."""
        if self.dir:
            held = {"up": y, "down": -y, "right": x, "left": -x}[self.dir]
            if held > RELEASE:
                return self.dir
        if max(abs(x), abs(y)) < PUSH:
            return ""
        if abs(y) >= abs(x):
            return "up" if y > 0 else "down"
        return "right" if x > 0 else "left"


class Menu:
    """열어 두는 메뉴의 상태. 이벤트 → 화면 갱신(on_show(항목들, 번호) / on_hide()) · 실행(on_run(항목))."""

    def __init__(self, on_show: Callable[[tuple, int], None], on_hide: Callable[[], None],
                 on_run: Callable[[str], None], hidden: Callable[[], bool] = lambda: False) -> None:
        self.on_show, self.on_hide, self.on_run, self.hidden = on_show, on_hide, on_run, hidden
        self.open = False
        self.index = 0
        self.last = 0.0

    def handle(self, events: list[str], now: float) -> None:
        for ev in events:
            if ev == "chord":
                if self.open:
                    self.close()
                elif self.hidden():
                    self.on_run("show")  # 숨긴 동안은 바로 보이기
                else:
                    self.open, self.index = True, 0
                    self.on_show(MENU, self.index)
            elif self.open and ev in ("up", "down"):
                self.index = (self.index + (-1 if ev == "up" else 1)) % len(MENU)
                self.on_show(MENU, self.index)
            elif self.open and ev == "right":
                item = MENU[self.index]
                self.on_run(item)
                if item == "toggle":  # 숨기면 메뉴도 닫는다
                    self.close()
                    continue
                self.on_show(MENU, self.index)
            elif self.open and ev == "left":
                self.close()
            if self.open:
                self.last = now
        if self.open and now - self.last > IDLE_CLOSE:
            self.close()

    def close(self) -> None:
        if self.open:
            self.open = False
            self.on_hide()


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
    """연결된 XInput 컨트롤러(0~3번)를 읽는다: (버튼 합, 오른쪽 스틱 x, y — 가장 크게 민 컨트롤러). 없으면 0.
    연결이 없을 때는 2초에 한 번만 다시 찾는다 (빈 칸 확인이 느려서)."""

    RESCAN = 2.0

    def __init__(self) -> None:
        self._get = _load_xinput()
        self._slots: list[int] = []
        self._scanned = 0.0
        self.available = self._get is not None

    def state(self) -> tuple[int, int, int]:
        if self._get is None:
            return 0, 0, 0
        now = time.monotonic()
        if not self._slots and now - self._scanned < self.RESCAN:
            return 0, 0, 0
        slots = self._slots if self._slots else range(4)
        if not self._slots:
            self._scanned = now
        st, total, rx, ry, live = _State(), 0, 0, 0, []
        for i in slots:
            if self._get(i, ctypes.byref(st)) == 0:
                live.append(i)
                g = st.Gamepad
                total |= g.wButtons
                if abs(g.sThumbRX) + abs(g.sThumbRY) > abs(rx) + abs(ry):
                    rx, ry = g.sThumbRX, g.sThumbRY
        self._slots = live
        return total, rx, ry

    def buttons(self) -> int:
        return self.state()[0]

    @property
    def connected(self) -> bool:
        return bool(self._slots)


class Controller:
    """읽기 + 입력 판정 + 메뉴. poll() 을 30Hz 정도로 부른다."""

    def __init__(self, on_show: Callable[[tuple, int], None], on_hide: Callable[[], None],
                 on_run: Callable[[str], None], reader: Optional[Reader] = None,
                 hidden: Callable[[], bool] = lambda: False) -> None:
        self.reader = reader or Reader()
        self.combos = Combos()
        self.menu = Menu(on_show, on_hide, on_run, hidden)

    def poll(self) -> None:
        now = time.monotonic()
        self.menu.handle(self.combos.feed(*self.reader.state(), now), now)
