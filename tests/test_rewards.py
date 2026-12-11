from poe2_overlay.config import resource_dir
from poe2_overlay.rewards import RewardTable

TABLE = RewardTable.load(resource_dir() / "guides" / "rewards_ko.json")


def by_source(states, source):
    return [s for s in states if s.slot.source == source]


def test_duplicate_spirit_fills_two_slots():
    st = TABLE.evaluate(["정신력 +30", "정신력 +30"])
    assert by_source(st, "연무 속의 왕")[0].done
    assert by_source(st, "아자크 습지대")[0].done


def test_choice_and_multi_line_option():
    st = TABLE.evaluate(["마나 재생 속도 25% 증가", "힘 +5", "민첩 +5", "지능 +5"])
    assert by_source(st, "지구라트 야영지 (택1)")[0].got == ["마나 재생 속도 25% 증가"]
    trial = by_source(st, "죽음의 전당 (택1)")[0]
    assert trial.got == ["힘 +5", "민첩 +5", "지능 +5"]
    assert sum(s.done for s in st) == 2


def test_resist_plus_five_does_not_steal_other_slots():
    st = TABLE.evaluate(["냉기 저항 +5%", "냉기 저항 +10%"])
    assert by_source(st, "썩은 무리 베이라")[0].got == ["냉기 저항 +10%"]
    assert by_source(st, "죽음의 전당 (택1)")[0].got == ["냉기 저항 +5%"]


def test_passive_sources_cover_24_points_and_match_guide_steps():
    from poe2_overlay.config import resource_dir
    from poe2_overlay.guide import Guide
    from poe2_overlay.rewards import load_passive_sources
    for lang in ("ko", "en"):  # 동봉 가이드마다 각 출처가 가이드 단계 하나 이상에 붙는다
        from poe2_overlay.rewards import passives_for_game
        srcs = load_passive_sources(resource_dir() / "guides" / f"quest_passives_{lang}.json")
        for v1, points in ((False, 24), (True, 20)):  # 1.0: 막간·킹스마치 두건 쓴 자 빠지고 액트 5 두 곳
            kept = passives_for_game(srcs, v1)
            assert len(kept) * 2 == points
            steps = Guide.load(resource_dir() / "guides" / f"default_{lang}.csv").for_game(v1).steps
            for s in kept:
                assert any(s.on(st.zone, st.text) for st in steps), (lang, v1, s)


def test_town_choice_reward_shows_on_its_own_step():
    # 지구라트 야영지 택1 보상이 액트 3 첫 마을 단계("대화 → 밀림 유적")부터 보이던 문제 (2026-10-19)
    from poe2_overlay.config import resource_dir
    from poe2_overlay.guide import Guide, parse_csv
    from poe2_overlay.rewards import RewardTable
    for lang in ("ko", "en"):
        table = RewardTable.load(resource_dir() / "guides" / f"rewards_{lang}.json")
        slot = next(s for s in table.slots if s.zone == "g3_town")
        for kind in ("default", "speedrun"):
            g = Guide(parse_csv((resource_dir() / "guides" / f"{kind}_{lang}.csv").read_text(encoding="utf-8")), "t")
            hits = [s.text for s in g.steps if slot.on(s.zone, s.text)]
            assert len(hits) == 1, (lang, kind, hits)
