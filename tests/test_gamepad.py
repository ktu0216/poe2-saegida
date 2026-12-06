from poe2_overlay.gamepad import DOUBLE_TAP, HOLD_SECONDS, IDLE_CLOSE, L3, MENU, R3, REPEAT_DELAY, Combos, Menu

BOTH = L3 | R3
FULL = 30000


def test_chord_fires_once_after_one_second_and_short_press_does_nothing():
    c = Combos()
    assert c.feed(BOTH, 0, 0, 0.0) == [] and c.feed(BOTH, 0, 0, 0.5) == [] and c.feed(0, 0, 0, 0.6) == []
    assert c.feed(BOTH, 0, 0, 1.0) == [] and c.feed(BOTH, 0, 0, 1.0 + HOLD_SECONDS) == ["chord"]
    assert c.feed(BOTH, 0, 0, 5.0) == []  # 계속 눌러도 한 번


def test_r3_double_tap_is_chord_but_slow_taps_and_l3_r3_are_not():
    c = Combos()
    assert c.feed(R3, 0, 0, 0.0) == [] and c.feed(0, 0, 0, 0.1) == []
    assert c.feed(R3, 0, 0, 0.25) == ["chord"] and c.feed(0, 0, 0, 0.3) == []
    assert c.feed(R3, 0, 0, 0.35) == []  # 세 번째는 새로 시작
    c.feed(0, 0, 0, 0.4)
    assert c.feed(R3, 0, 0, 0.4 + DOUBLE_TAP + 0.1) == []  # 느리게 두 번은 아님
    c = Combos()
    for t in (0.0, 0.1, 0.2, 0.3):  # L3 + R3 를 빠르게 연달아 눌러도 아님
        c.feed(BOTH if t in (0.0, 0.2) else 0, 0, 0, t)
    assert c.feed(0, 0, 0, 0.4) == []


def test_right_stick_directions_with_repeat_only_for_up_down():
    c = Combos()
    assert c.feed(0, 0, FULL, 0.0) == ["up"]
    assert c.feed(0, 0, FULL, 0.1) == []
    assert c.feed(0, 0, FULL, REPEAT_DELAY + 0.01) == ["up"]  # 밀고 있으면 반복
    assert c.feed(0, 0, 0, 1.0) == []
    assert c.feed(0, FULL, 0, 1.1) == ["right"] and c.feed(0, FULL, 0, 3.0) == []  # 실행은 한 번 밀 때 한 번
    assert c.feed(0, 15000, 0, 3.1) == []  # 덜 돌아와도 그대로 (흔들림)
    assert c.feed(0, 0, 0, 3.2) == [] and c.feed(0, FULL, 0, 3.3) == ["right"]
    assert c.feed(0, -FULL, 2000, 4.0) == ["left"]


def _menu(hidden=False):
    log = []
    m = Menu(lambda items, i: log.append(("show", items[i])), lambda: log.append(("hide",)),
             lambda item: log.append(("run", item)), lambda: hidden)
    return m, log


def test_menu_stays_open_to_run_the_same_item_many_times():
    m, log = _menu()
    m.handle(["chord"], 0.0)
    assert m.open and log[-1] == ("show", MENU[0]) == ("show", "next")
    m.handle(["right"], 0.5)
    m.handle(["right"], 0.9)  # 다음 단계를 연달아
    assert [e for e in log if e[0] == "run"] == [("run", "next"), ("run", "next")] and m.open
    m.handle(["down"], 1.0)
    assert log[-1] == ("show", "prev")
    m.handle(["up", "up"], 1.1)
    assert log[-1] == ("show", MENU[-1])  # 위로 돌면 맨 아래
    m.handle(["left"], 1.2)
    assert not m.open and log[-1] == ("hide",)


def test_menu_ignores_stick_while_closed_and_closes_when_idle_or_hidden():
    m, log = _menu()
    m.handle(["right", "down"], 0.0)
    assert log == []  # 메뉴가 닫혀 있으면 오른쪽 스틱은 게임 것
    m.handle(["chord"], 1.0)
    m.handle([], 1.0 + IDLE_CLOSE + 0.1)
    assert not m.open and log[-1] == ("hide",)
    m.handle(["chord"], 20.0)
    m.index = MENU.index("toggle")
    m.handle(["right"], 20.5)
    assert ("run", "toggle") in log and not m.open  # 숨기면 메뉴도 닫힌다
    m.handle(["chord"], 30.0)
    m.handle(["chord"], 31.0)
    assert not m.open  # 열린 상태에서 다시 길게 = 닫기


def test_hidden_panel_chord_shows_directly():
    m, log = _menu(hidden=True)
    m.handle(["chord"], 0.0)
    assert log == [("run", "show")] and not m.open


def test_app_controller_is_not_shadowed_by_gamepad():
    # 2026-12-06: app.py 의 Controller 클래스와 이름이 겹쳐 오버레이가 켜지자마자 멈췄다
    from poe2_overlay import app, gamepad
    assert app.Gamepad is gamepad.Controller and app.Controller is not gamepad.Controller
