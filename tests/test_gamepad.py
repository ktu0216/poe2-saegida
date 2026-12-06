from poe2_overlay.gamepad import CYCLE_SECONDS, HOLD_SECONDS, L3, MENU, R3, Combos, Controller

BOTH = L3 | R3
RIGHT = 0x0008


def test_short_press_does_nothing():
    # 빠르게 같이 누르기는 게임의 '아이템 설명창' — 오버레이는 아무것도 하지 않는다
    c = Combos()
    assert c.feed(BOTH, 0.0) == [] and c.feed(BOTH, 0.5) == [] and c.feed(0, 0.6) == []
    assert c.feed(R3 | RIGHT, 0.7) == [] and c.feed(RIGHT, 0.8) == []  # R3 + D-패드는 물약·커서 → 쓰지 않음


def test_hold_opens_menu_cycles_and_picks_on_release():
    c = Combos()
    assert c.feed(BOTH, 0.0) == []
    assert c.feed(BOTH, HOLD_SECONDS) == [("menu", 0)]
    assert c.feed(BOTH, HOLD_SECONDS + 0.1) == []  # 같은 항목이면 다시 알리지 않는다
    assert c.feed(BOTH, HOLD_SECONDS + CYCLE_SECONDS) == [("menu", 1)]
    assert c.feed(R3, HOLD_SECONDS + CYCLE_SECONDS + 0.1) == [("pick", 1)]  # 하나만 떼도 선택
    assert c.feed(0, 5.0) == []
    # 한 바퀴 돌면 처음으로
    c.feed(BOTH, 10.0)
    assert c.feed(BOTH, 10.0 + HOLD_SECONDS + CYCLE_SECONDS * len(MENU)) == [("menu", 0)]


def test_one_second_hold_still_toggles_visibility():
    c = Combos()
    c.feed(BOTH, 0.0)
    c.feed(BOTH, 1.0)
    assert c.feed(0, 1.2) == [("pick", 0)] and MENU[0] == "toggle"


def test_controller_reads_and_dispatches():
    class Fake:
        seq = [0, BOTH, BOTH, 0]
        def buttons(self):
            return self.seq.pop(0)
    menu, pick = [], []
    ctl = Controller(lambda items, i: menu.append((items, i)), pick.append, Fake())
    import poe2_overlay.gamepad as gp
    times = iter([0.0, 0.1, 1.2, 1.3])
    real = gp.time.monotonic
    gp.time.monotonic = lambda: next(times)
    try:
        for _ in range(4):
            ctl.poll()
    finally:
        gp.time.monotonic = real
    assert menu == [(MENU, 0)] and pick == ["toggle"]


def test_hidden_panel_menu_is_show_only_however_long_you_hold():
    # 2026-12-06: 숨긴 뒤 길게 누르면 메뉴가 안 보여 '젬 카드'가 골라져 다시 보이지 않았다
    class Fake:
        seq = [0, BOTH, BOTH, BOTH, 0]
        def buttons(self):
            return self.seq.pop(0)
    menu, pick = [], []
    ctl = Controller(lambda items, i: menu.append(items[i]), pick.append, Fake(), items=lambda: ("show",))
    import poe2_overlay.gamepad as gp
    times = iter([0.0, 0.1, 1.2, 3.5, 3.6])
    real = gp.time.monotonic
    gp.time.monotonic = lambda: next(times)
    try:
        for _ in range(5):
            ctl.poll()
    finally:
        gp.time.monotonic = real
    assert set(menu) == {"show"} and pick == ["show"]


def test_app_controller_is_not_shadowed_by_gamepad():
    # 2026-12-06: app.py 의 Controller 클래스와 이름이 겹쳐 오버레이가 켜지자마자 멈췄다
    from poe2_overlay import app, gamepad
    assert app.Gamepad is gamepad.Controller and app.Controller is not gamepad.Controller
