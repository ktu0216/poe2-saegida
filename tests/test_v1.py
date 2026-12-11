"""게임 1.0: 막간이 없어졌다."""
from pathlib import Path

from poe2_overlay.guide import Guide, interludes_removed
from poe2_overlay.rewards import RewardTable, load_passive_sources

G = Path(__file__).resolve().parent.parent / "guides"


def test_version_gate():
    assert interludes_removed("1.0.0") and interludes_removed("1.1.2")
    assert not interludes_removed("0.5.5") and not interludes_removed("")


def test_guides_drop_interlude_steps_and_the_kriar_step():
    for name in ("default_ko", "default_en", "speedrun_ko", "speedrun_en"):
        full = Guide.load(G / f"{name}.csv")
        g = full.without_interludes()
        assert not any(s.zone.startswith("p") for s in g.steps), name
        assert not any("Mount Kriar" in s.text for s in g.steps), name
        assert [s.index for s in g.steps] == list(range(len(g.steps)))  # 번호를 다시 매긴다
        assert g.steps[-1].act == "액트 4" and len(g) < len(full)


def test_rewards_drop_interlude_slots_and_passives():
    for lang in ("ko", "en"):
        table = RewardTable.load(G / f"rewards_{lang}.json")
        passives = load_passive_sources(G / f"quest_passives_{lang}.json")
        v1 = table.without_interludes(passives)
        assert all(not s.act.startswith("막간") for s in v1.slots)
        assert len(v1.slots) == 12 and v1.quest_passive_total == 18
