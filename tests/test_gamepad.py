from poe2_overlay.gamepad import DOWN, L3, LEFT, R3, RIGHT, UP, Combos, Controller


def test_r3_plus_dpad_fires_once_per_press():
    c = Combos()
    assert c.feed(RIGHT, 0.0) == []  # R3 없이 D-패드는 게임 조작 → 무시
    assert c.feed(0, 0.1) == []
    assert c.feed(R3, 0.2) == []
    assert c.feed(R3 | RIGHT, 0.3) == ["next"]
    assert c.feed(R3 | RIGHT, 0.4) == []  # 누르고 있는 동안 반복하지 않는다
    assert c.feed(R3, 0.5) == [] and c.feed(R3 | LEFT, 0.6) == ["prev"]
    assert c.feed(R3 | UP, 0.7) == ["rewards"] and c.feed(R3 | DOWN, 0.8) == ["gems"]


def test_l3_r3_hold_toggles_after_one_second_once():
    c = Combos()
    assert c.feed(L3 | R3, 0.0) == []
    assert c.feed(L3 | R3 | RIGHT, 0.5) == []  # 둘 다 누른 동안 D-패드는 단계 이동 아님
    assert c.feed(L3 | R3, 1.0) == ["toggle"]
    assert c.feed(L3 | R3, 2.5) == []  # 계속 누르고 있어도 한 번
    assert c.feed(0, 2.6) == [] and c.feed(L3 | R3, 3.0) == [] and c.feed(L3 | R3, 4.1) == ["toggle"]
    assert c.feed(L3 | R3, 4.2) == [] and c.feed(L3, 4.3) == [] and c.feed(L3 | R3, 4.4) == []  # 떼면 다시 1초


def test_controller_reads_and_dispatches():
    class Fake:
        seq = [0, R3, R3 | RIGHT]
        def buttons(self):
            return self.seq.pop(0)
    got = []
    ctl = Controller(got.append, Fake())
    for _ in range(3):
        ctl.poll()
    assert got == ["next"]
