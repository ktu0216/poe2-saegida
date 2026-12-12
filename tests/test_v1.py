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
        g = full.for_game(True)
        assert not any(s.zone.startswith("p") for s in g.steps), name
        assert not any("Mount Kriar" in s.text for s in g.steps), name
        assert not any(s.text.startswith("[") for s in g.steps), name  # 버전 표시는 화면에 안 보인다
        assert [s.index for s in g.steps] == list(range(len(g.steps)))  # 번호를 다시 매긴다
        # 액트 4 최종 보스 → 킹스마치 → 오리아스(액트 5) → 액트 6 → 지구라트 피난처
        acts = [s.act for s in g.steps]
        assert acts.index("액트 5") < acts.index("액트 6") and g.steps[-1].zone == "g_endgame_town", name
        i = acts.index("액트 5")
        assert g.steps[i - 1].zone == "g4_town" and g.steps[i].zone == "g5_1", name
        assert not any(s.zone == "g4_town" and ("특화의 서" in s.text or "Book of Specialisation" in s.text) for s in g.steps), name


def test_old_game_keeps_interludes_without_acts_5_6():
    for name in ("default_ko", "default_en"):
        old = Guide.load(G / f"{name}.csv").for_game(False)
        assert any(s.zone.startswith("p") for s in old.steps)
        assert not any(s.act in ("액트 5", "액트 6") for s in old.steps)
        assert not any(s.text.startswith("[") for s in old.steps)
        assert old.steps[-2].zone == "g4_town" and old.steps[-1].zone == "g_endgame_town"


def test_rewards_for_game():
    from poe2_overlay.rewards import passives_for_game
    for lang in ("ko", "en"):
        table = RewardTable.load(G / f"rewards_{lang}.json")
        passives = load_passive_sources(G / f"quest_passives_{lang}.json")
        v1 = table.for_game(True, passives)
        assert all(not s.act.startswith("막간") for s in v1.slots)
        assert [s.zone for s in v1.slots if s.act == "액트 5"] == ["g5_3_1", "g5_8_2"]
        # 퀘스트 패시브: 액트 1~4 의 8곳 (킹스마치 두건 쓴 자는 막간 뒤라 0.x 만) + 액트 5 두 곳
        assert len(passives_for_game(passives, True)) == 10 and v1.quest_passive_total == 20
        old = table.for_game(False, passives)
        assert not any(s.act == "액트 5" for s in old.slots) and old.quest_passive_total == 24
        assert len(passives_for_game(passives, False)) == 12


def test_season_league_when_game_config_is_blank():
    # 2026-12-12: 1.0 새 리그 캐릭터인데 poe2_production_Config.ini 의 league_selected= 가 비어 있음 → 패널에 리그가 안 보였다
    from poe2_overlay import config
    assert config.season_league("1.0.0") == "Conquerors of Wraeclast" == config.season_league("1.0")
    assert config.season_league("0.5.5") == "" and config.season_league("") == "" and config.season_league("1.01") == ""


def test_reward_list_short_labels_and_unverified():
    # 2026-12-12 UI 점검: 택1 보상은 목록에서 긴 선택지 대신 짧은 이름, 1.0 액트 5 수치는 확인 전 표시
    from poe2_overlay.rewards import RewardTable, load_passive_sources
    from poe2_overlay import config
    tbl = RewardTable.load(config.data_file("rewards", "ko")).for_game(True, load_passive_sources(config.data_file("quest_passives", "ko")))
    by = {s.source: s for s in tbl.slots}
    shark = next(s for s in tbl.slots if s.zone == "g4_3_1")
    assert shark.list_label == shark.short and "또는" in shark.label
    assert by["썩은 무리 베이라"].list_label == "냉기 저항 +10%"
    act5 = [s for s in tbl.slots if s.act == "액트 5"]  # 2026-12-13: 1.0 게임 데이터(QuestItems)로 수치 확인
    assert act5 and not any(s.unverified for s in act5)
    import dataclasses
    s = dataclasses.replace(act5[0], unverified=True)
    assert s.list_label.endswith("(확인 전)")
