"""컨트롤러 조합으로 오버레이 조작 (이슈 #1).

- Windows XInput 으로 컨트롤러 상태를 **읽기만** 한다. 게임에는 아무 입력도 보내지 않는다.
- 게임이 쓰지 않는 조합만: R3 누른 채 D-패드 (2026-12-06 한국어 클라이언트 컨트롤러 모드에서 게임 반응 없음 확인),
  L3 + R3 동시에 1초.
- 조합 판정(Combos)은 순수 로직이라 테스트할 수 있고, 읽기(XInput)는 ctypes 로 따로.
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from typing import Callable, Optional

UP, DOWN, LEFT, RIGHT = 0x0001, 0x0002, 0x0004, 0x0008
L3, R3 = 0x0040, 0x0080
HOLD_SECONDS = 1.0

# R3 를 누른 채 누르는 D-패드 → 동작 이름
DPAD_ACTIONS = {RIGHT: "next", LEFT: "prev", UP: "rewards", DOWN: "gems"}


class Combos:
    """버튼 상태(비트 마스크)를 시간 순서로 받아 조합이 완성되는 순간 동작 이름을 돌려준다."""

    def __init__(self) -> None:
        self.prev = 0
        self.both_since: Optional[float] = None
        self.both_fired = False

    def feed(self, buttons: int, now: float) -> list[str]:
        out = []
        pressed = buttons & ~self.prev  # 이번에 새로 눌린 버튼
        if buttons & R3 and not buttons & L3:
            for bit, action in DPAD_ACTIONS.items():
                if pressed & bit:
                    out.append(action)
        if buttons & L3 and buttons & R3:
            if self.both_since is None:
                self.both_since, self.both_fired = now, False
            elif not self.both_fired and now - self.both_since >= HOLD_SECONDS:
                self.both_fired = True
                out.append("toggle")
        else:
            self.both_since = None
        self.prev = buttons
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
    """읽기 + 조합 판정. poll() 을 30Hz 정도로 부르면 완성된 동작마다 on_action(이름)."""

    def __init__(self, on_action: Callable[[str], None], reader: Optional[Reader] = None) -> None:
        self.reader = reader or Reader()
        self.combos = Combos()
        self.on_action = on_action

    def poll(self) -> None:
        for action in self.combos.feed(self.reader.buttons(), time.monotonic()):
            self.on_action(action)
