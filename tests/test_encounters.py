import pytest
from poe2_overlay.config import resource_dir
from poe2_overlay.encounters import Encounters
from poe2_overlay.guide import Guide, parse_csv
from poe2_overlay.logparse import AreaEntered, Death, LevelUp, NpcLine, parse_line
from poe2_overlay.tracker import Character, Tracker

ENC = Encounters.load(resource_dir() / "guides" / "encounters_ko.json")
GUIDE = Guide(parse_csv("""
g1_4,그렐우드,붉은 계곡 찾기
g1_5,붉은 계곡,오벨리스크 3개 찾고 녹왕 처치 → 마을
g1_town,클리어펠 야영지,렌리에게 보상 받고 그렐우드로 이동
g1_4,그렐우드,봉인 해제
"""), "t")


def feed(t, *events):
    for e in events:
        t.feed(e)


def _shown(flags):
    """표시 상태만 (마지막 보스 대사 시각 last_line 은 뺀다)."""
    return {k: v for k, v in flags.items() if k != "last_line"}


def start():
    t = Tracker(GUIDE, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G1_4", 4), LevelUp("t", "1", "me", "머서너리", 4),
         AreaEntered("t", "1", "G1_5", 5))
    return t


def test_parse_npc_line():
    ln = "2026/09/27 12:00:57 1 a [INFO Client 1240] 녹왕: 일족을 위하여!"
    assert parse_line(ln) == NpcLine("2026/09/27 12:00:57", "1240", "녹왕", "일족을 위하여!")
    assert parse_line("2026/09/27 12:00:57 1 a [INFO Client 1240] Tile hash: 2124826808") is None


def test_town_before_boss_keeps_step_and_markers():
    t = start()
    feed(t, NpcLine("t", "1", "귀신의 목소리", "우리 의지는 굳건하다..."),
         AreaEntered("t", "1", "G1_town", 15))  # 정비하러 마을
    s = t.snapshot()
    assert s.step.zone == "g1_5" and s.flags["marker"] == "오벨리스크 2/3"


def test_boss_kill_then_town_advances():
    t = start()
    feed(t, AreaEntered("t", "1", "G1_town", 15), AreaEntered("t", "1", "G1_5", 5),
         NpcLine("t", "1", "귀신의 목소리", "여긴 우리 땅이다. 우린 하나 되어 싸운다!"),
         NpcLine("t", "1", "녹왕", "일족을 위하여!"))
    assert t.snapshot().flags["boss"] == "engaged"
    feed(t, AreaEntered("t", "1", "G1_town", 15))
    s = t.snapshot()
    assert s.step.zone == "g1_town" and t.chars["me"].step_flags["1"]["boss"] == "killed"


def test_death_to_boss_does_not_advance():
    t = start()
    feed(t, NpcLine("t", "1", "녹왕", "침입자!"), Death("t", "1", "me"),
         AreaEntered("t", "1", "G1_town", 15))
    s = t.snapshot()
    assert s.step.zone == "g1_5"
    assert t.chars["me"].step_flags["1"]["boss"] == "died"

GUIDE7 = Guide(parse_csv("""
g1_6,으스스한 덩굴,공동묘지 입구 찾기
g1_7,영원한 자의 공동묘지,배우자와 집정관 처치 → 사냥터
g1_11,사냥터,까마귀 종 처치
"""), "t")


def test_subzone_bosses_under_parent_step():
    t = Tracker(GUIDE7, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G1_6", 6), LevelUp("t", "1", "me", "머서너리", 6),
         AreaEntered("t", "1", "G1_7", 7), AreaEntered("t", "1", "G1_8", 8))
    s = t.snapshot()
    assert s.step.zone == "g1_7" and not s.off_route
    feed(t, NpcLine("t", "1", "영원의 집정관 드레이븐", "무릎 꿇어라!"))
    assert t.snapshot().flags["sub"] == {"집정관": "engaged"}
    feed(t, AreaEntered("t", "1", "G1_7", 7), AreaEntered("t", "1", "G1_9", 8),
         NpcLine("t", "1", "집정관의 배우자 아시니아", "..."), Death("t", "1", "me"))
    assert t.snapshot().flags["sub"] == {"집정관": "killed", "배우자": "died"}


GUIDE12 = Guide(parse_csv("""
g1_11,사냥터,까마귀 종 처치
g1_12,프레이쏜,의식 3개 진행 후 연무 속의 왕 처치 → 마을 복귀
g1_town,클리어펠 야영지,핀과 대화
"""), "t")


def test_ritual_lines_are_progress_not_fight():
    t = Tracker(GUIDE12, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G1_11", 10), LevelUp("t", "1", "me", "머서너리", 8),
         AreaEntered("t", "1", "G1_12", 11),
         NpcLine("t", "1", "연무 속의 왕", "<i>{코 로르}... 나그네여."))
    s = t.snapshot()
    assert _shown(s.flags) == {"marker": "의식 1/3"}
    feed(t, AreaEntered("t", "1", "G1_town", 15))  # 의식 중 정비 → 단계 유지
    assert t.snapshot().step.zone == "g1_12"
    feed(t, AreaEntered("t", "1", "G1_12", 11), NpcLine("t", "1", "연무 속의 왕", "사라져라!"),
         NpcLine("t", "1", "연무 속의 왕", "들어줄 테니 말해 봐라, 나그네여!"),
         NpcLine("t", "1", "연무 속의 왕", "사라져라!"))
    assert _shown(t.snapshot().flags) == {"marker": "의식 3/3", "boss": "engaged"}


def test_kill_line_marks_killed_immediately():
    t = Tracker(GUIDE12, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G1_11", 10), LevelUp("t", "1", "me", "머서너리", 8),
         AreaEntered("t", "1", "G1_12", 11),
         NpcLine("t", "1", "연무 속의 왕", "들어줄 테니 말해 봐라, 나그네여!"),
         NpcLine("t", "1", "연무 속의 왕", "야생림의 힘은... 내 것이다!"))
    assert _shown(t.snapshot().flags) == {"marker": "2페이즈", "boss": "engaged"}
    feed(t, NpcLine("t", "1", "연무 속의 왕", "우리는 다시 만나게 될 것이다..."))
    assert t.snapshot().flags["boss"] == "killed"


def test_soon_marker_before_rust_king():
    t = start()
    feed(t, NpcLine("t", "1", "귀신의 목소리", "여긴 우리 땅이다. 우린 하나 되어 싸운다!"))
    s = t.snapshot()
    assert s.flags.get("soon") and s.in_step_zone and s.boss == "녹왕"
    feed(t, AreaEntered("t", "1", "G1_town", 15))
    assert not t.snapshot().in_step_zone  # 마을로 나가면 간단 모드 조건에서 빠진다


def test_no_revert_to_step_whose_boss_is_killed():
    t = Tracker(GUIDE12, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G1_11", 10), LevelUp("t", "1", "me", "머서너리", 10),
         AreaEntered("t", "1", "G1_12", 11),
         NpcLine("t", "1", "연무 속의 왕", "들어줄 테니 말해 봐라, 나그네여!"),
         NpcLine("t", "1", "연무 속의 왕", "우리는 다시 만나게 될 것이다..."),
         AreaEntered("t", "1", "G1_town", 15), AreaEntered("t", "1", "G1_12", 11))
    assert t.snapshot().step.zone == "g1_town"


GUIDE15 = Guide(parse_csv("""
g1_14,저택 성벽,오검 저택으로 이동
g1_15,오검 저택,양초 덩어리 → 지오너 백작 처치 → 마을
g1_town,클리어펠 야영지,액트 2
"""), "t")


def test_geonor_phase1_counts_only_after_countess():
    t = Tracker(GUIDE15, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G1_14", 14), LevelUp("t", "1", "me", "머서너리", 12),
         AreaEntered("t", "1", "G1_15", 15),
         NpcLine("t", "1", "지오너 백작", "쉬는 건 죽은 다음에 하면 되지. 계속 파라!"))
    assert t.snapshot().flags.get("boss") is None
    feed(t, NpcLine("t", "1", "백작 부인", "여보, 이 침입자에겐 …"),
         NpcLine("t", "1", "지오너 백작", "이번엔 생포할 생각이 없다. 내가 직접 머리를 베어 주마!"))
    assert t.snapshot().flags["boss"] == "engaged"
    # 1.0 실제 로그 (2026-12-12): 1페이즈 끝 → 늑대 변신(2페이즈)은 백작이 말한다 — 늑대 이름 대사보다 먼저
    feed(t, NpcLine("t", "1", "지오너 백작", "오리아나! 우리를 열어라. 짐승을 풀어줘라! 네가 약속한 걸 내놓아라!"))
    assert t.snapshot().flags["marker"] == "1페이즈 끝"
    feed(t, NpcLine("t", "1", "지오너 백작", "내가! 지금껏! 모든! 걸! 줬는데!"))
    f = t.snapshot().flags
    assert f["marker"] == "2페이즈 (늑대)" and f["boss"] == "engaged"


GUIDE2 = Guide(parse_csv("""
g2_town,아르듀라 카라반,케스로 이동
g2_4_1,케스,카발라 처치 후 잃어버린 도시로 이동
g2_town,아르듀라 카라반,자르카 대화
"""), "t")


def test_book_counts_as_kill_only_during_fight():
    from poe2_overlay.logparse import PassivePoints
    t = Tracker(GUIDE2, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G2_town", 32), LevelUp("t", "1", "me", "머서너리", 19),
         AreaEntered("t", "1", "G2_4_1", 23), PassivePoints("t", "1", 2, False))  # 예전 책을 보스 전에 사용
    assert t.snapshot().flags.get("boss") is None
    feed(t, NpcLine("t", "1", "위압자 여왕 카발라", "깨어난다!"), PassivePoints("t", "1", 2, False))
    assert t.snapshot().flags["boss"] == "killed"


def test_reward_while_boss_engaged_counts_as_kill():
    from poe2_overlay.logparse import Reward
    g = Guide(parse_csv("id,area_name,quest\ng3_6_1,지콰니의 기계실,검은 턱 처치\ng3_6_2,지콰니의 지성소,다음"), "t")
    t = Tracker(g, encounters=ENC)
    t.feed(AreaEntered("t", "9", "G3_6_1", 37))
    t.feed(LevelUp("t", "9", "hc", "머서너리", 32))
    t.feed(NpcLine("t", "9", "검은턱", "감히... 날 방해하느냐?"))
    assert t.chars["hc"].step_flags["0"]["boss"] == "engaged"
    t.feed(Reward("t", "9", "hc", "화염 저항 +10%"))
    assert t.chars["hc"].step_flags["0"]["boss"] == "killed"


def test_jiquani_sanctum_markers():
    g = Guide(parse_csv("id,area_name,quest\ng3_6_2,지콰니의 지성소,지코아틀\ng3_3,밀림 유적,다음"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G3_6_2", 38), LevelUp("t", "9", "a", "머서너리", 32))
    t.feed(NpcLine("t", "9", "알바", "이건 내가 지금껏 본 것 중에서 가장 큰 영혼 핵인데!"))
    assert t.chars["a"].step_flags["0"]["marker"] == "영혼 핵 발견"
    t.feed(NpcLine("t", "9", "알바", "영혼 핵이 충전됐어! 네가 가서 가져오지 않겠어?"))
    t.feed(NpcLine("t", "9", "알바", "이런. 이제 저 거대한 구조물에서 제거하기만 하면 되는데... 행운을 빌게!"))
    f = t.chars["a"].step_flags["0"]
    assert f["marker"] == "발전기 완료" and f["soon"]


def test_riverbank_mortimer_signals():
    g = Guide(parse_csv("id,area_name,quest\ng1_1,강둑,방아꾼 처치\ng1_town,클리어펠 야영지,렌리"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G1_1", 1), LevelUp("t", "9", "n", "소서리스", 2))
    t.feed(NpcLine("t", "9", "모티머", "거기 너! 도와다오!"))
    assert t.chars["n"].step_flags["0"].get("soon")
    t.feed(NpcLine("t", "9", "불어 터진 방아꾼", "반으로 잘라 주마!"))
    assert t.chars["n"].step_flags["0"]["boss"] == "engaged"
    t.feed(NpcLine("t", "9", "모티머", "잘했다! 안으로 들어와."))
    assert t.chars["n"].step_flags["0"]["boss"] == "killed"


def test_passive_points_mark_step():
    from poe2_overlay.logparse import PassivePoints
    from poe2_overlay.rewards import PassiveSource
    g = Guide(parse_csv("id,area_name,quest\ng1_11,사냥터,까마귀 종 처치"), "t")
    t = Tracker(g, encounters=ENC)
    t.passive_sources = [PassiveSource("g1_11", "", "까마귀 종")]
    feed(t, AreaEntered("t", "9", "G1_11", 10), LevelUp("t", "9", "a", "소서리스", 8))
    t.feed(PassivePoints("t", "9", 2, False))
    f = t.chars["a"].step_flags["0"]
    assert f["passive"] and f["boss"] == "killed"


def test_passive_in_town_marks_reward_step():
    from poe2_overlay.logparse import PassivePoints
    from poe2_overlay.rewards import PassiveSource
    g = Guide(parse_csv("id,area_name,quest\ng1_13_1,오검 농지,우나의 류트 찾기\ng1_13_2,오검 마을,도구\n"
                        "g1_town,클리어펠 야영지,우나와 렌리에게 보상 받기"), "t")
    t = Tracker(g, encounters=ENC)
    t.passive_sources = [PassiveSource("g1_town", "우나와 렌리", "우나의 류트")]
    feed(t, AreaEntered("t", "9", "G1_13_1", 12), LevelUp("t", "9", "a", "소서리스", 10),
         AreaEntered("t", "9", "G1_town", 15))  # 오검 마을 전에 마을로 가서 류트 전달
    t.feed(PassivePoints("t", "9", 2, False))
    c = t.chars["a"]
    assert c.cursor == 0 and c.step_flags["2"]["passive"] and "passive" not in c.step_flags.get("0", {})


def test_dialogue_after_kill_does_not_reengage():
    g = Guide(parse_csv("id,area_name,quest\ng1_15,오검 저택,지오너 처치\ng1_town,클리어펠 야영지,렌리"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G1_15", 15), LevelUp("t", "9", "a", "소서리스", 15))
    t.feed(NpcLine("t", "9", "악취 나는 늑대 지오너", "네 맥박이 빨라진다..."))
    t.feed(NpcLine("t", "9", "두건 쓴 자", "잠시나마 정신을 맑게 해 주지."))
    f = t.chars["a"].step_flags["0"]
    assert f["boss"] == "killed"
    for who, text in (("악취 나는 늑대 지오너", "광기가... 나의 존재를 삼켰다."), ("두건 쓴 자", "그 여자가 짐승을 어디로 데려갔지?"),
                      ("악취 나는 늑대 지오너", "그래... 그 여자를 찾아라.")):
        t.feed(NpcLine("t", "9", who, text))
        assert f["boss"] == "killed"


def test_rudja_kill_by_lisu_thanks():
    g = Guide(parse_csv("id,area_name,quest\ng2_10_2,모둔 광산,룻자 처치\ng2_town,아르듀라 카라반,마을"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G2_10_2", 18), LevelUp("t", "9", "a", "소서리스", 16))
    t.feed(NpcLine("t", "9", "공포의 기술자 룻자", "미쳤다고? 미친 게 뭔지 보여주지!"))
    t.feed(NpcLine("t", "9", "파리둔 탈주자 리수", "바람이 그대를 축복하길!"))
    assert t.chars["a"].step_flags["0"]["boss"] == "killed"


def test_silent_boss_killed_when_leaving_after_soon():
    g = Guide(parse_csv("id,area_name,quest\ng3_6_2,지콰니의 지성소,지코아틀\ng3_3,밀림 유적,다음"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G3_6_2", 38), LevelUp("t", "9", "a", "소서리스", 33))
    t.feed(NpcLine("t", "9", "알바", "이런. 이제 저 거대한 구조물에서 제거하기만 하면 되는데... 행운을 빌게!"))
    t.feed(AreaEntered("t", "9", "G3_town", 44))
    assert t.chars["a"].step_flags["0"]["boss"] == "killed"


def test_book_used_in_town_after_late_field_kill():
    from poe2_overlay.logparse import PassivePoints
    from poe2_overlay.rewards import PassiveSource
    g = Guide(parse_csv("id,area_name,quest\ng3_3,밀림 유적,은빛 주먹 처치\ng3_town,지구라트 야영지,정비\n"
                        "g3_16,아고라트,희생의 심장"), "t")
    t = Tracker(g, encounters=ENC)
    t.passive_sources = [PassiveSource("g3_3", "은빛 주먹", "은빛 주먹"), PassiveSource("g3_16", "", "희생의 심장")]
    feed(t, AreaEntered("t", "9", "G3_3", 34), LevelUp("t", "9", "a", "소서리스", 40))
    c = t.chars["a"]
    c.cursor = 2  # 이미 아고라트 단계까지 진행
    feed(t, AreaEntered("t", "9", "G3_3", 34), AreaEntered("t", "9", "G3_town", 44))
    t.feed(PassivePoints("t", "9", 2, False))
    assert c.step_flags["0"].get("passive") and not c.step_flags.get("2", {}).get("passive")


def test_doryani_signals():
    g = Guide(parse_csv("id,area_name,quest\ng3_17,검은 내실,도리아니 처치\ng3_town,지구라트 야영지,마을"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G3_17", 45), LevelUp("t", "9", "a", "소서리스", 42))
    t.feed(NpcLine("t", "9", "도리아니", "여기에 침입자가? 나푸앗지는...?"))
    f = t.chars["a"].step_flags["0"]
    assert "boss" not in f  # 입장 직후 대사는 전투가 아님
    t.feed(NpcLine("t", "9", "도리아니", "그래... 최후의 전야에 앗조아틀의 악마가 마침내 나를 찾아왔구나!"))
    assert f["boss"] == "engaged"
    t.feed(NpcLine("t", "9", "도리아니", "으윽... 어떻게 이런 일이... 그렇게 애썼는데. 그렇게 희생했는데..."))
    assert f["boss"] == "killed"



def test_doryani_signals_with_1_0_title():
    """1.0 로그 화자는 칭호가 붙는다: '왕실 마석학자 도리아니' (2026-12-12 tu_cw_i)."""
    from poe2_overlay.tracker import same_speaker
    assert same_speaker("왕실 마석학자 도리아니", "도리아니") and same_speaker("Doryani, Royal Thaumaturge", "Doryani")
    assert not same_speaker("도리아니2", "도리아니") and not same_speaker("알바", "바")
    g = Guide(parse_csv("id,area_name,quest\ng3_17,검은 내실,도리아니 처치\ng3_town,지구라트 야영지,마을"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G3_17", 45), LevelUp("t", "9", "a", "듀얼리스트", 44))
    who = "왕실 마석학자 도리아니"
    t.feed(NpcLine("t", "9", who, "그래... 최후의 전야에 앗조아틀의 악마가 마침내 나를 찾아왔구나!"))
    f = t.chars["a"].step_flags["0"]
    assert f["boss"] == "engaged"
    t.feed(NpcLine("t", "9", who, "아직 끝이 아니다."))
    assert f["marker"] == "2페이즈"
    t.feed(NpcLine("t", "9", who, "으윽... 어떻게 이런 일이... 그렇게 애썼는데. 그렇게 희생했는데..."))
    assert f["boss"] == "killed"

def test_tasks_count_trials_in_any_order():
    g = Guide(parse_csv("g4_4_1,히네코라의 눈,시험 3개\ng4_4_2,죽음의 전당,하얀 야마\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G4_4_1", 51), LevelUp("t", "1", "me", "머서너리", 47),
         NpcLine("t", "1", "마아타", "숲이 네 기개에 미소를 보낸다."),
         NpcLine("t", "1", "카옴", "나마후가 네 힘에 미소를 보낸다."),
         NpcLine("t", "1", "카옴", "나마후가 네 힘에 미소를 보낸다."))
    assert t.snapshot().flags["marker"] == "시험 2/3 (마아타 · 카옴)"
    feed(t, NpcLine("t", "1", "라키아타", "타살리오가 네 유연함에 미소를 보낸다."))
    assert t.snapshot().flags["marker"] == "시험 3/3 (마아타 · 카옴 · 라키아타)"
    assert "boss" not in t.snapshot().flags


def test_boss_line_after_death_does_not_reengage():
    g = Guide(parse_csv("g4_11_2,부족의 심장부,타바카이 처치\ng4_town,킹스마치,마을\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G4_11_2", 53), LevelUp("t", "1", "me", "머서너리", 51),
         NpcLine("t", "1", "타바카이", "또 네가 이해하지 못하는 일에 끼여드는군!"))
    assert t.snapshot().flags["boss"] == "engaged"
    feed(t, Death("t", "1", "me"), NpcLine("t", "1", "타바카이", "무로 돌아가라... 외지인..."))
    assert t.snapshot().flags["boss"] == "died"
    feed(t, AreaEntered("t", "1", "G4_town", 53), AreaEntered("t", "1", "G4_11_2", 53))
    assert t.snapshot().step.zone == "g4_11_2"  # 보스 전 마을 정비는 단계를 넘기지 않는다
    feed(t, NpcLine("t", "1", "타바카이", "또 네가 이해하지 못하는 일에 끼여드는군!"))
    assert t.snapshot().flags["boss"] == "engaged"  # 다시 들어와 싸우면 다시 전투 중


def test_unverified_boss_does_not_block_town_step():
    # 막간 보스(gate=false)는 말을 안 해도 마을에 가면 다음 단계로 넘어간다
    g = Guide(parse_csv("p2_1,카리 교차로,아크티 처치 후 마을\np2_town,카리 장터,리수 대화\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "P2_1", 54), LevelUp("t", "1", "me", "머서너리", 54),
         AreaEntered("t", "1", "P2_town", 64))
    assert t.snapshot().step.zone == "p2_town"


def test_interlude_kill_line_and_death_taunt():
    g = Guide(parse_csv("p2_7,키마 저수지,아즈마디 처치\np2_town,카리 장터,마을\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "P2_7", 56), LevelUp("t", "1", "me", "머서너리", 56),
         NpcLine("t", "1", "파리둔 왕자 아즈마디", "파리둔을 부흥시키리라!"),
         Death("t", "1", "me"), NpcLine("t", "1", "파리둔 왕자 아즈마디", "이렇게 내 유산이 시작한다."))
    assert t.snapshot().flags["boss"] == "died"
    feed(t, AreaEntered("t", "1", "P2_7", 56), NpcLine("t", "1", "파리둔 왕자 아즈마디", "나는 군단이다!"),
         NpcLine("t", "1", "파리둔 왕자 아즈마디", "왕위를 거부당한 왕자..."))
    assert t.snapshot().flags["boss"] == "killed"


def test_boss_outside_guide_step_tracked_for_compact():
    # 막간 단계 캐릭터가 액트 4 노래하는 암굴에 다시 가서 디아모라와 싸움 → 단계 상태는 그대로, 임시 상태로 전투 표시
    g = Guide(parse_csv("p3_town,풀숲,대화\np3_1,잿빛 수림,크리아 마을로\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "P3_town", 50), LevelUp("t", "1", "me", "머서너리", 52),
         AreaEntered("t", "1", "G4_3_2", 52),
         NpcLine("t", "1", "죽음의 노래 디아모라", "내가 사랑하는 이들과 함께하러 왔니? 함께하게 될 거야!"))
    s = t.snapshot()
    assert s.step.zone == "p3_town" and not s.in_step_zone
    assert s.roam_flags.get("boss") == "engaged" and s.roam_boss == "죽음의 노래 디아모라"
    assert "boss" not in s.flags  # 가이드 단계의 상태는 건드리지 않는다
    feed(t, NpcLine("t", "1", "죽음의 노래 디아모라", "이렇게 끝날 우리가... 아니었는데."))
    assert t.snapshot().roam_flags.get("boss") == "killed"  # 디아모라의 마지막 대사 = 처치 (마티키 대사는 다시 잡을 때 안 나옴)
    feed(t, AreaEntered("t", "1", "G4_3_1", 52))
    assert t.snapshot().roam_flags == {}  # 지역을 옮기면 버린다


def test_english_boss_lines_parse_and_engage():
    # 영어 클라이언트: 화자 이름이 ASCII → 제목처럼 쓴 이름만 대사로 (기술 로그는 제외)
    p = "2026/10/05 19:13:47 1 a [INFO Client 1] "
    assert parse_line(p + "Beira of the Rotten Pack: Invader!") == NpcLine(
        "2026/10/05 19:13:47", "1", "Beira of the Rotten Pack", "Invader!")
    for tech in ("Tile hash: 1", "Queue file to download: x", "Abnormal disconnect: x", "Backup Web root: x"):
        assert parse_line(p + tech) is None
    enc = Encounters.load(resource_dir() / "guides" / "encounters_en.json")
    g = Guide(parse_csv("g1_2,Clearfell,Kill Beira\ng1_4,The Grelwood,next\n"), "t")
    t = Tracker(g, encounters=enc)
    feed(t, AreaEntered("t", "1", "G1_2", 2), LevelUp("t", "1", "me", "Mercenary", 2),
         parse_line(p + "Beira of the Rotten Pack: Invader!"))
    assert t.snapshot().flags["boss"] == "engaged"


def test_english_red_vale_obelisk_marker():
    enc = Encounters.load(resource_dir() / "guides" / "encounters_en.json")
    g = Guide(parse_csv("g1_5,The Red Vale,obelisks\ng1_town,Clearfell Encampment,town\n"), "t")
    t = Tracker(g, encounters=enc)
    feed(t, AreaEntered("t", "1", "G1_5", 5), LevelUp("t", "1", "me", "Mercenary", 5),
         parse_line("2026/10/05 19:23:17 1 a [INFO Client 1] Ghostly Voice: Our will persists..."))
    assert t.snapshot().flags.get("marker") == "Obelisk 2/3" and "boss" not in t.snapshot().flags
    feed(t, parse_line("2026/10/05 19:24:16 1 a [INFO Client 1] Ghostly Voice: This is our land. We stand united!"))
    f = t.snapshot().flags
    assert f.get("marker") == "Obelisk 3/3" and f.get("soon") and "boss" not in f
    feed(t, parse_line("2026/10/05 19:24:43 1 a [INFO Client 1] The Rust King: Usurper!"))
    assert t.snapshot().flags["boss"] == "engaged"


def test_english_diamora_off_guide_engage_and_kill():
    # 영어 로그의 화자 이름은 "Diamora, the Song of Death" (the 포함), 마지막 대사 = 처치
    enc = Encounters.load(resource_dir() / "guides" / "encounters_en.json")
    g = Guide(parse_csv("p3_town,The Glade,talk\np3_1,Ashen Forest,next\n"), "t")
    t = Tracker(g, encounters=enc)
    p = "2026/10/05 19:38:16 1 a [INFO Client 1] "
    feed(t, AreaEntered("t", "1", "P3_town", 50), LevelUp("t", "1", "me", "Mercenary", 52),
         AreaEntered("t", "1", "G4_3_2", 52),
         parse_line(p + "Diamora, the Song of Death: Have you come to join my beloved? You will join them!"))
    assert t.snapshot().roam_flags.get("boss") == "engaged"
    feed(t, parse_line(p + "Diamora, the Song of Death: We could have been... so much more."))
    assert t.snapshot().roam_flags.get("boss") == "killed"


# 영어 클라이언트 실제 로그 (2026-10-08 위치 캐릭터): 지역, [(화자, 대사, 기대 상태)]
EN_LOG = {
    "g1_1": [("Mortimer: Dark one! Assist us!", "soon"),
             ("The Bloated Miller: Saw you in half!", "engaged"),
             ("Mortimer: Well done! Please come inside.", "killed")],
    "g1_2": [("Beira of the Rotten Pack: Sleep in ice, wake in snow. Sleep my pretties as you grow...", "soon"),
             ("Beira of the Rotten Pack: Invader!", "engaged"),
             (": tu_fr_xxxiii has received +10% to [Resistances|Cold Resistance].", "killed")],
    "g1_7": [("Lachlann the Lost: Quickly! My family has been abducted!", "soon"),
             ("Lachlann the Lost: At last! It's open! Praise the First Ones!", "soon"),
             ("Lachlann of Endless Lament: My rage burns!", "engaged"),
             ("Lachlann of Endless Lament: Together... at last...", "killed")],
    "g1_11": [("Delwyn: Ready? Go on, then.", "soon"),
              (": You have received 2 Passive Skill Points.", "killed")],
    "g1_12": [("The King in the Mists: <i>{Ko leor}... traveler.", None),  # 의식은 전투가 아님
              ("The King in the Mists: Begone!", None),
              ("The King in the Mists: You have your audience, traveller!", "engaged"),
              ("The King in the Mists: The Wildwood's power... is mine!", "engaged"),
              ("The King in the Mists: We will meet again...", "killed")],
    "g1_13_2": [("Leitis: Help us!", "soon"),
                ("The Executioner: You should've been burned at the stake, witch.", "engaged")],
    "g1_15": [("Count Geonor: Yes, another one. He's under there.", None),  # 일꾼에게 하는 말 = 전투 아님
              ("The Countess: Husband, this interloper has the power we need!", "soon"),
              ("Count Geonor: No noose this time. I'll remove your head myself!", "engaged"),
              ("Geonor, the Putrid Wolf: I smell your blood... And I am ravenous.", "engaged"),
              ("The Hooded One: Allow me to clear your mind, if only for a moment.", "killed"),
              ("Geonor, the Putrid Wolf: The madness... It consumed my being.", "killed")],
    "g2_10_2": [("Rudja, Dread Engineer: Insane? Perhaps that is true!", "engaged"),  # 로그 화자는 "the" 없음
                ("Risu, Faridun Defector: Run!", "engaged"),
                ("Risu, Faridun Defector: Quickly, break the lock!", "killed")],
    "g2_2": [("Balbala: Now <i>{jingakh}, I prove myself!", "engaged")],  # 로그 화자는 그냥 "Balbala"
    "g2_3": [("Sekhema Asala: Advance with me! There are two more gates we must open!", None),
             ("Sekhema Asala: If we can allow the caravan through all three gates, my warriors will swarm them under.", None),
             ("Sekhema Asala: The final gate is broken! We must continue our advance!", "soon"),
             ("Jamanra, the Risen King: Noxious <i>{Sekhema}... ", "engaged"),
             ("Jamanra, the Risen King: We will finish this, but not today.", "killed")],
    "g2_5_2": [("Iktab, the Deathlord: <i>{Dagok}!", "engaged")],  # 말하는 건 기수 이크탑
    "g2_4_1": [("Kabala, Constrictor Queen: Kabala...", "engaged"),
               (": You have received 2 Passive Skill Points.", "killed")],  # 전투 중 특화의 서 = 처치
    "g2_4_3": [("Azarian, the Forsaken Son: You left a child to die. He holds a new loyalty now.", "engaged"),
               ("The Water Goddess: I was mortal then... I was weak...", "engaged"),
               ("Azarian, the Forsaken Son: She didn't... want me...", "killed"),
               ("The Water Goddess: At last... death... Thank you...", "killed")],
    "g2_12": [("The Countess: You again! The fool under the Hooded One's sway.", "soon"),
              ("Jamanra, the Abomination: Ahh... the <i>{Sekhema} of the Ardura. Bow before your King!", "engaged"),
              ("Jamanra, the Abomination: I don't have time for this. Sands, bend to my will! Impede my enemies!", "engaged"),
              ("Jamanra, the Abomination: Die... foolish <i>{Sekhema}!", "engaged"),
              ("Jamanra, the Abomination: You have accomplished... nothing. Oriana will prevail...", "killed")],
    "g3_3": [(": You have received 2 Passive Skill Points.", "killed")],  # 은빛 주먹은 말하지 않음: 책 사용 = 처치
    "g3_6_1": [("BlackJaw: You dare disturb me?", "engaged"),  # 로그 화자는 "BlackJaw"
               (": tu_fr_xxxiii has received +10% to [Resistances|Fire Resistance].", "killed")],
    "g3_6_2": [("Alva: This is the largest Soul Core I've ever seen!", None),
               ("Alva: The Soul Core is charged! Why don't you do the honours?", None),
               ("Alva: Oh dear. Now we just have to remove it from the giant construct... Good luck!", "soon")],
    "g3_11": [("Queen of Filth: Cleanskin wench! Does my family disgust you?", "engaged")],  # 로그 화자에 The 없음
    "g3_12": [("Ketzuli, High Priest of the Sun: Welcome, honoured guest!", "engaged"),
              ("Alva: The apex - it's opening! Goodness me!", "killed")],  # 케출리 처치 뒤 단상 조사 = 처치 (2026-12-12 1.0 로그)
    "g3_14": [("Viper Napuatzi: Halt! Your rampage ends here!", "soon"),  # 알바와의 대화는 전투 전
              ("Viper Napuatzi: Bring her to Doryani!", "soon"),
              ("Viper Napuatzi: As for you, I will pay back every drop of Vaal blood you have spilled.", "engaged")],
    "g3_17": [("Doryani: The intruder is <i>{here?} What of Napuatzi...? I see. No mercy then!", None),  # 입장 직후 대사
              ("Doryani: Fool! There's no time for this! Atziri will soon commune with the Beast!", None),
              ("Doryani: So... at the eve of the end, the demon of Atzoatl has finally come for me!", "engaged"),
              ("Doryani: This is not over yet.", "engaged"),  # 2페이즈
              ("Doryani: Ugh... how could this happen...? All I have done. All that I sacrificed...", "killed")],
    "g4_2_2": [("Captain Hartlin: None may leave this accursed island!", None),  # 하틀린은 진행 표시만
               ("Captain Hartlin: Do not... believe his lies...", None),
               ("Freya Hartlin: Heh heh... thank you kindly... I am finally free!", None),
               ("The Raven: I hope you enjoy my parting gift. I'll see you soon...", "engaged")],
    "g4_3_2": [("Matiki: You there! Save me from this seductive fiend, will you!", "soon"),
               ("Diamora, the Song of Death: Have you come to join my beloved? You will join them!", "engaged"),
               ("Matiki: Look out for the waves!", "engaged"),
               ("Matiki: Good work! Come over here.", "killed")],  # 디아모라 마지막 대사가 안 나온 판
    "g4_5_2": [("The Prisoner: Izaro... You traitor... Where are you!?", "engaged"),
               ("The Hooded One: Now, we must find the others. Make haste.", "killed")],
    "g4_1_2": [("Krutog, Lord of Kin: You don't bring sulphite?", "engaged"),
               ("The Hooded One: Look for the last piece.", "killed")],
    "g4_7": [("The Hooded One: This is the final piece. We have succeeded.", "killed")],  # 보스는 말하지 않음
    "g4_11_2": [("Tavakai: Another interfering with things they don't understand!", "engaged"),  # 로그 화자는 그냥 "Tavakai"
                ("Tavakai: This outsider challenges our Way! Aid me Ancestors, let them know the might of the Karui!", "engaged"),
                ("Tukohama: This... is not the Way.", "engaged"),
                ("Tavakai: What... what have I done?", "killed"),
                ("Tavakai: Please... can you heal her?", "killed")],  # 처치 뒤 대화는 전투로 되돌리지 않음
    "p3_6": [("Stormgore: You dare disturb me?", "engaged")],  # 로그 화자는 그냥 "Stormgore"
    "p1_6": [("Thane Wulfric: Soon you will serve our master...", "engaged"),
             ("Lady Elswyth: Yes! I shall dance! With their corpse...", "engaged")],
    "p1_5": [("Oswin, The Dread Warden: Fresh meat for the cages!", "engaged"),  # 대문자 The
             ("Oswin, The Dread Warden: He'll flay you slow...", "killed")],
    "p1_2": [("Siora, Blade of the Mists: The King in the Mists claims this wood. I guard what is His.", "engaged"),
             ("Siora, Blade of the Mists: The Mists remain...", "killed")],
    "p1_1": [("Heldra of the Black Pyre: Hah! Let us deal with this worm first.", "engaged"),
             ("Isolde of the White Shroud: So be it!", "engaged")],
    "p2_7": [("Azmadi, the Faridun Prince: Hold fast, Rashi. Soon your gift will quench the sands.", "engaged"),
             ("Azmadi, the Faridun Prince: My empire... unborn...", "killed")],
    "p2_3": [("Elzarah, the Cobra Lord: The Serpent Clan rises once more!", "engaged"),  # 첫 대사 (처치 아님)
             ("Jado: Vile serpent!", "engaged"),
             ("Elzarah, the Cobra Lord: The Serpent Clan shall rise again...", "killed")],
    "p3_2": [("Lythara, The Wayward Spear: My kin died by the Spirit's will. You'll die by mine.", "engaged"),  # 대문자 The
             ("Lythara, The Wayward Spear: Argh... was I...?", "killed")],
    "g4_10": [("The Countess: You really are becoming quite a nuisance...", None),
              ("The Countess: You and your shade cannot stop us. First Herald... deal with them.", "soon"),
              ("Benedictus, First Herald of Utopia: As you wish!", "engaged"),
              ("Benedictus, First Herald of Utopia: My lady... you must take your leave! I will bury it all! For the Saviourrr!", "killed")],
    "g4_8b": [("Benedictus, First Herald of Utopia: Ahh... the meddler. In the flesh.", None),  # 이벤트 대사
              ("Missionary Lorandis: Why did it come to this? We were trying to... save you...", None),
              ("Vel Anxa, of the Order: Torvian! Crush the intruder!", "engaged")],
    "g4_4_2": [("Hinekora: The cycle of life continues. The lone traveller journeys on.", None),  # 시련 1/3
               ("Navali: Hinekora has seen you. But now... one final challenge.", "soon"),
               ("Yama The White: A challenger! Haha! Old Yama see if worthy of Hinekora! Haha! Come!", "engaged"),
               ("Yama The White: You are not worthy!", "engaged"),  # 처치 아님
               ("Yama The White: Ahhh! Okay, okay. Yama sees you. You are worthy.", "killed")],
}


@pytest.mark.parametrize("zone", sorted(EN_LOG))
def test_english_real_log_signals(zone):
    enc = Encounters.load(resource_dir() / "guides" / "encounters_en.json")
    g = Guide(parse_csv(f"{zone},here,step\ng1_town,town,next\n"), "t")
    t = Tracker(g, encounters=enc)
    feed(t, AreaEntered("t", "1", zone.upper(), 2), LevelUp("t", "1", "tu_fr_xxxiii", "Witch", 2))
    for line, want in EN_LOG[zone]:
        feed(t, parse_line(f"2026/10/08 01:56:38 1 a [INFO Client 1] {line}"))
        f = t.snapshot().flags
        assert (f.get("boss") or ("soon" if f.get("soon") else None)) == want, (line, f)

def test_yeti_then_hilda_in_town_advances():
    # 설인 처치 뒤 포탈로 마을 → 힐다(특화의 서) 단계로 넘어가고, 빙하 호수로 가면 다음 단계
    g = Guide.load(resource_dir() / "guides" / "default_ko.csv")
    i = next(s.index for s in g.steps if s.zone == "p3_4")
    assert g.steps[i + 1].zone == "p3_town" and "힐다" in g.steps[i + 1].text
    assert g.next_position(i, "P3_Town") == i + 1
    assert g.next_position(i + 1, "P3_3") == i + 2


def test_cuachic_vault_chant_is_marker_not_fight():
    # 쿠아식 금고실: 입장 직후 바알어 의식 주문은 전투 전 → 표시만 (보스방 한참 전부터 들려 한 줄 패널은 띄우지 않음),
    # 일반 대사부터 전투, 항복 = 처치
    g = Guide(parse_csv("p3_7,쿠아식 금고실,보스 처치\np3_town,풀숲,마을\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "P3_7", 56), LevelUp("t", "1", "me", "머서너리", 54),
         NpcLine("t", "1", "피의 여사제 젤리나", "<i>{쿡스테 키이밀!}"),
         NpcLine("t", "1", "피의 사제 졸린", "<i>{틀락시에 레 바알!}"))
    f = t.snapshot().flags
    assert f.get("marker") == "의식 영창 — 보스 가까움" and not f.get("soon") and "boss" not in f
    feed(t, NpcLine("t", "1", "피의 사제 졸린", "말도 안 되는 소리를 하는군."))
    assert t.snapshot().flags["boss"] == "engaged"
    feed(t, NpcLine("t", "1", "피의 사제 졸린", "그만, 항복하겠다!"))
    assert t.snapshot().flags["boss"] == "killed"


def test_interlude2_sanctuary_then_galai_and_qimah():
    # 막간 2: 성역(엘자라) 뒤 갈라이 문 → 키마 (봉인된 문은 자도 소환). 성역에서 바로 키마로 가도 따라간다
    g = Guide.load(resource_dir() / "guides" / "default_ko.csv")
    z = [s.zone for s in g.steps]
    i3 = z.index("p2_3")
    assert z[i3:i3 + 5] == ["p2_3", "p2_1", "p2_5", "p2_6", "p2_7"]
    assert g.next_position(i3, "P2_1") == i3 + 1   # 성역 → 카리 교차로
    assert g.next_position(i3, "P2_6") == i3 + 3   # 성역 → 웨이포인트로 바로 키마


def test_azmadi_second_death_line():
    # 아즈마디 마지막 대사는 판마다 다르다: '왕위를 거부당한 왕자...' / '오늘은... 내 대관식이어야 했는데...' (2026-10-06)
    g = Guide(parse_csv("p2_7,키마 저수지,아즈마디 처치\np2_town,카리 장터,마을\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "P2_7", 60), LevelUp("t", "1", "me", "머서너리", 56),
         NpcLine("t", "1", "파리둔 왕자 아즈마디", "지금은 우리의 시간이다!"),
         NpcLine("t", "1", "파리둔 왕자 아즈마디", "오늘은... 내 대관식이어야 했는데..."))
    assert t.snapshot().flags["boss"] == "killed"


def test_quiet_fight_after_last_boss_line():
    # 처치 대사가 없는 보스(헬드라·이졸데): 마지막 대사 뒤 30초 넘게 조용하면 화면은 일반 패널로
    from datetime import datetime
    from poe2_overlay.tracker import fight_quiet
    g = Guide(parse_csv("p1_1,그을린 농지,헬드라·이졸데\np1_2,세를의 두름돌,다음\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("2026/10/07 01:05:44", "1", "P1_1", 62), LevelUp("2026/10/07 01:05:45", "1", "me", "머서너리", 57),
         NpcLine("2026/10/07 01:08:08", "1", "검은 화염의 헬드라", "좋다. 이놈이 먼저 죽는다!"),
         NpcLine("2026/10/07 01:08:47", "1", "검은 화염의 헬드라", "쪼개져라!"))
    f = t.snapshot().flags
    assert f["boss"] == "engaged" and f["last_line"] == "2026/10/07 01:08:47"
    assert not fight_quiet(f, datetime(2026, 10, 7, 1, 9, 10))   # 23초: 아직 전투
    assert fight_quiet(f, datetime(2026, 10, 7, 1, 9, 20))       # 33초: 조용 → 일반 패널
    assert f["boss"] == "engaged"  # 기록상 처치는 지역을 떠날 때


def test_oswin_second_death_line():
    # 오스윈 마지막 대사도 판마다 다르다: '테인이 네 목을 취할 것이다...' / '그분이 네 가죽을 천천히 벗기실 거다...' (2026-10-07)
    g = Guide(parse_csv("p1_5,울븐홀드,오스윈 처치\np1_4,홀튼,다음\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "P1_5", 64), LevelUp("t", "1", "me", "머서너리", 58),
         NpcLine("t", "1", "죽음의 간수 오스윈", "죄수들에게 먹일 신선한 고기군!"),
         NpcLine("t", "1", "죽음의 간수 오스윈", "그분이 네 가죽을 천천히 벗기실 거다..."))
    assert t.snapshot().flags["boss"] == "killed"


def test_oswin_ledger_counts_as_kill():
    # 오스윈이 떨군 간수의 장부(패시브 +2)를 전투 중에 쓰면 처치 (처치 대사가 새로 바뀌어도)
    g = Guide(parse_csv("p1_5,울븐홀드,오스윈 처치\np1_4,홀튼,다음\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "P1_5", 64), LevelUp("t", "1", "me", "머서너리", 58),
         NpcLine("t", "1", "죽음의 간수 오스윈", "죄수들에게 먹일 신선한 고기군!"),
         parse_line("2026/10/07 01:27:00 1 a [INFO Client 1] : 패시브 스킬 포인트 2포인트를 획득했습니다."))
    assert t.snapshot().flags["boss"] == "killed"


def test_hooded_one_passive_after_interludes():
    # 12번째 퀘스트 패시브: 막간을 끝내고 킹스마치 두건 쓴 자 → 특화의 서 (죽음의 전당 하얀 야마가 아님)
    from poe2_overlay import config
    from poe2_overlay.logparse import PassivePoints
    from poe2_overlay.rewards import load_passive_sources
    g = Guide.load(resource_dir() / "guides" / "default_ko.csv")
    t = Tracker(g, encounters=ENC)
    t.passive_sources = load_passive_sources(config.data_file("quest_passives", "ko"))
    assert not any(s.zone == "g4_4_2" for s in t.passive_sources)
    feed(t, AreaEntered("t", "1", "P1_6", 64), LevelUp("t", "1", "me", "머서너리", 59),
         NpcLine("t", "1", "테인 울프릭", "곧 너도 우리의 주인을 섬기게 될 거다..."),
         AreaEntered("t", "1", "P1_Town", 64), AreaEntered("t", "1", "G4_town", 53))
    t.feed(PassivePoints("t", "1", 2, False))
    c = t.chars["me"]
    step = g.steps[c.cursor]
    assert step.zone == "g4_town" and "두건 쓴 자" in step.text and c.step_flags[str(c.cursor)]["passive"]


def test_step_flags_follow_guide_edits():
    # 가이드에 단계를 넣으면(힐다 단계) 뒤 단계의 처치·패시브 기록도 같이 밀려야 한다
    from poe2_overlay.tracker import Character
    old = Guide(parse_csv("p3_4,울부짖는 동굴,설인\np3_3,빙하 호수,라카르\np3_5,크리아 봉우리,매덕스\n"), "t")
    new = Guide(parse_csv("p3_4,울부짖는 동굴,설인\np3_town,풀숲,힐다\np3_3,빙하 호수,라카르\np3_5,크리아 봉우리,매덕스\n"), "t")
    c = Character("me", cursor=2, cursor_zone="p3_5",
                  step_flags={"0": {"passive": True}, "1": {"boss": "killed"}})  # 예전 저장본 (flag_zones 없음)
    t = Tracker(old, {"me": c}, "me", ENC)
    assert c.flag_zones == {"0": "p3_4", "1": "p3_3"}
    t.set_guide(new)
    assert c.cursor == 3 and c.step_flags == {"0": {"passive": True}, "2": {"boss": "killed"}}
    t.set_guide(old)  # 되돌려도 다시 맞는다
    assert c.step_flags == {"0": {"passive": True}, "1": {"boss": "killed"}}


def test_interlude_order_swap_returns_to_skipped_steps():
    # 막간 2를 갈라이 문·키마부터 갔다가 카리 교차로로 돌아오면, 건너뛴 카탈의 웅덩이·성역 단계로 되돌아간다
    g = Guide.load(resource_dir() / "guides" / "default_ko.csv")
    z = [s.zone for s in g.steps]
    i0 = z.index("p2_town")
    from poe2_overlay.tracker import Character
    me = Character("me", cursor=i0, cursor_zone="p2_town")  # 막간 3을 끝내고 카리 장터에 온 캐릭터
    t = Tracker(g, {"me": me}, "me", ENC)
    feed(t, AreaEntered("t", "1", "P2_Town", 64), LevelUp("t", "1", "me", "머서너리", 54))
    pos = lambda: t.chars["me"].cursor
    assert pos() == i0
    feed(t, AreaEntered("t", "1", "P2_1", 58), AreaEntered("t", "1", "P2_Town", 64), AreaEntered("t", "1", "P2_1", 58))
    crossing = pos()
    assert z[crossing] == "p2_1" and z[crossing + 1] == "p2_2"          # '카탈의 웅덩이로' 단계
    feed(t, AreaEntered("t", "1", "P2_5", 60), AreaEntered("t", "1", "P2_6", 60))
    assert z[pos()] == "p2_6"                                           # 순서를 바꿔 키마까지
    feed(t, AreaEntered("t", "1", "P2_1", 58))
    assert pos() == crossing                                            # 건너뛴 단계로 돌아온다
    for code in ("P2_2", "P2_3", "P2_1", "P2_5", "P2_6", "P2_7"):
        feed(t, AreaEntered("t", "1", code, 60))
    assert z[pos()] == "p2_7"


def test_act_revisit_does_not_jump_back():
    # 액트에서는 예전처럼: 건너뛰고 한 칸 더 간 뒤 지난 지역에 들러도 되돌리지 않는다
    g = Guide(parse_csv("g1_town,야영지,렌리\ng1_2,클리어펠,베이라\ng1_4,그렐우드,붉은 계곡\ng1_5,붉은 계곡,녹왕\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G1_town", 15), LevelUp("t", "1", "me", "머서너리", 3),
         AreaEntered("t", "1", "G1_4", 4), AreaEntered("t", "1", "G1_5", 5), AreaEntered("t", "1", "G1_2", 2))
    assert t.chars["me"].cursor == 3


def test_marker_only_zone_gates_town_visit():
    # 도리아니처럼 이름 대신 전투·처치 대사로 잡는 곳도, 잡기 전 마을 방문은 단계를 넘기지 않는다 (2026-10-11 Talk → Act 4 로 넘어감)
    enc = Encounters.load(resource_dir() / "guides" / "encounters_en.json")
    g = Guide(parse_csv("g3_16,Aggorat,sacrifice\ng3_17,The Black Chambers,Kill Doryani\ng3_town,Ziggurat Encampment,Act 4\n"), "t")
    t = Tracker(g, encounters=enc)
    feed(t, AreaEntered("t", "1", "G3_16", 44), LevelUp("t", "1", "me", "Lich", 44), AreaEntered("t", "1", "G3_17", 45),
         parse_line("2026/10/11 02:11:36 1 a [INFO Client 1] Doryani: The intruder is here? No mercy then!"),
         AreaEntered("t", "1", "G3_town", 44))
    assert t.snapshot().step.zone == "g3_17"  # 마을에 다녀와도 도리아니 단계
    feed(t, AreaEntered("t", "1", "G3_17", 45),
         parse_line("2026/10/11 02:33:18 1 a [INFO Client 1] Doryani: So... at the eve of the end, the demon of Atzoatl has finally come for me!"),
         parse_line("2026/10/11 02:36:21 1 a [INFO Client 1] Doryani: Ugh... All I have done. All that I sacrificed..."),
         AreaEntered("t", "1", "G3_town", 44))
    assert t.snapshot().step.zone == "g3_town"


def test_english_eye_of_hinekora_trial_task():
    enc = Encounters.load(resource_dir() / "guides" / "encounters_en.json")
    g = Guide(parse_csv("g4_4_1,Eye of Hinekora,trials\ng4_4_2,Halls of the Dead,next\n"), "t")
    t = Tracker(g, encounters=enc)
    feed(t, AreaEntered("t", "1", "G4_4_1", 51), LevelUp("t", "1", "me", "Lich", 47),
         parse_line("2026/10/11 12:19:14 1 a [INFO Client 1] Kaom: Now we test your mettle... Rise, warriors of Ngamahu!"),
         parse_line("2026/10/11 12:19:46 1 a [INFO Client 1] Kaom: Ngamahu smiles upon your strength."))
    f = t.snapshot().flags
    assert f["marker"] == "Trial 1/3 (Kaom)" and "boss" not in f


def test_book_in_town_does_not_jump_to_far_future_source():
    # 액트 4 마을에서 투옌의 책 사용 → 막간 뒤 두건 쓴 자 단계(멀리 앞)가 아니라 지나온 투옌 단계에 (2026-10-11)
    from poe2_overlay.logparse import PassivePoints
    from poe2_overlay.rewards import load_passive_sources
    g = Guide.load(resource_dir() / "guides" / "default_en.csv")
    t = Tracker(g, encounters=Encounters.load(resource_dir() / "guides" / "encounters_en.json"))
    t.passive_sources = load_passive_sources(resource_dir() / "guides" / "quest_passives_en.json")
    tujen = next(s.index for s in g.steps if s.zone == "g4_town" and "Tujen" in s.text)
    hooded = next(s.index for s in g.steps if s.zone == "g4_town" and "Hooded One" in s.text)
    prison = next(s.index for s in g.steps if s.zone == "g4_5_2")
    c = Character(name="me", cursor=prison, zone="g4_5_2")
    t.chars["me"], t.current, t.confirmed = c, "me", True
    feed(t, AreaEntered("t", "1", "G4_town", 53), PassivePoints("t", "1", 2, False))
    assert c.step_flags[str(tujen)].get("passive") and "passive" not in c.step_flags.get(str(hooded), {})


def test_halls_of_the_dead_trial_progress_both_languages():
    for lang, lines, want in (
            ("en", ["Hinekora: The cycle of life continues.", "Hinekora: The sea holds many secrets for those who seek.",
                    "Hinekora: The warrior emerges from the caldera, born anew."], "Trial 3/3"),
            ("ko", ["히네코라: 생명의 순환이 계속되듯, 고독한 나그네의 여정도 이어진다.", "히네코라: 바다는 많은 비밀을 간직하고 있으니",
                    "히네코라: 칼데라로부터 새로 태어난 전사가 나타난다."], "시련 3/3")):
        enc = Encounters.load(resource_dir() / "guides" / f"encounters_{lang}.json")
        t = Tracker(Guide(parse_csv("g4_4_2,halls,trials\ng4_4_3,next,x\n"), "t"), encounters=enc)
        feed(t, AreaEntered("t", "1", "G4_4_2", 52), LevelUp("t", "1", "me", "Lich", 48))
        for ln in lines:
            feed(t, parse_line(f"2026/10/11 12:33:30 1 a [INFO Client 1] {ln}"))
        assert t.snapshot().flags["marker"] == want and "boss" not in t.snapshot().flags


def test_korean_balbala_death_line():
    g = Guide(parse_csv("g2_2,배신자의 길,발바라 처치\ng2_town,카라반,마을\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G2_2", 19), LevelUp("t", "1", "me", "레인저", 18),
         NpcLine("t", "1", "발바라", "이제 내 실력을 증명하겠다, <i>{진가크}!"))
    assert t.snapshot().flags["boss"] == "engaged"
    feed(t, NpcLine("t", "1", "발바라", "너는... 가치 있는 적이구나..."))
    assert t.snapshot().flags["boss"] == "killed"


def test_buried_shrines_town_visit_waits_for_goddess():
    # 묻힌 성소: 아자리안 처치 뒤 여신에게 불을 붙이기 전에 마을에 다녀오면 단계가 넘어가던 문제 (2026-10-12)
    g = Guide(parse_csv("g2_4_3,묻힌 성소,아자리안 처치 → 물의 정수 → 마을\ng2_town,카라반,대화 → 거신의 계곡\n"
                        "g2_6,거신의 계곡,거신 석굴\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G2_4_3", 25), LevelUp("t", "1", "me", "데드아이", 23),
         NpcLine("t", "1", "버림받은 아들 아자리안", "당신은 어린아이를 죽도록 내버려 두었다."),
         NpcLine("t", "1", "버림받은 아들 아자리안", "그녀는... 날 원하지 않았어..."),
         AreaEntered("t", "1", "G2_town", 32))
    assert t.snapshot().step.zone == "g2_4_3"  # 아자리안은 잡았지만 여신이 남음
    feed(t, AreaEntered("t", "1", "G2_4_3", 25), NpcLine("t", "1", "물의 여신", "드디어... 죽는구나... 고맙다..."),
         AreaEntered("t", "1", "G2_town", 32))
    assert t.snapshot().step.zone == "g2_town"


def test_journeys_end_first_visit_goes_to_town_before_omniphobia():
    # 여정의 끝: 하틀린 → 마을 대닉(베리시움 가시) → 다시 와서 옴니포비아 → 마을 투젠 (2026-10-17 한국어 플레이)
    g = Guide(parse_csv("g4_2_2,여정의 끝,하틀린 → 마을\ng4_town,킹스마치,대닉 → 여정의 끝\n"
                        "g4_2_2,여정의 끝,옴니포비아 → 마을\ng4_town,킹스마치,투젠 → 와카파누 섬\n"
                        "g4_3_1,와카파누 섬,노래하는 암굴\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G4_2_2", 40), LevelUp("t", "1", "me", "데드아이", 40),
         NpcLine("t", "1", "하틀린 선장", "거짓말을... 믿지 마라"), AreaEntered("t", "1", "G4_town", 40))
    assert t.snapshot().step.index == 1  # 첫 방문은 옴니포비아 전이라도 마을 단계로
    feed(t, AreaEntered("t", "1", "G4_2_2", 40))
    assert t.snapshot().step.index == 2
    feed(t, AreaEntered("t", "1", "G4_town", 40))
    assert t.snapshot().step.index == 2  # 두 번째 방문은 옴니포비아 처치 전 마을 정비 = 단계 유지
    feed(t, AreaEntered("t", "1", "G4_2_2", 40), NpcLine("t", "1", "큰까마귀", "작별 선물은 마음에 드나?"),
         AreaEntered("t", "1", "G4_town", 40))
    assert t.snapshot().step.index == 3


def test_rudja_intro_line_is_not_the_fight():
    # 룻자 첫 대사(다가갈 때)를 듣고 바로 마을에 다녀오면 처치로 잡혀 단계가 넘어가던 문제 (2026-10-18 한국어 플레이)
    g = Guide(parse_csv("g2_10_2,모둔 광산,룻자 → 마을\ng2_town,아르디우라 카라반,대화\n"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "1", "G2_10_2", 16), LevelUp("t", "1", "me", "레인저", 16),
         NpcLine("t", "1", "공포의 기술자 룻자", "모래와 강철... 불과 무쇠... 육신과 뼈... 차이가 무엇이냐?"),
         AreaEntered("t", "1", "G2_town", 16))
    assert t.snapshot().step.index == 0
    feed(t, AreaEntered("t", "1", "G2_10_2", 16), NpcLine("t", "1", "공포의 기술자 룻자", "폭발해라!"),
         NpcLine("t", "1", "파리둔 탈주자 리수", "바람이 그대를 축복하길!"), AreaEntered("t", "1", "G2_town", 16))
    assert t.snapshot().step.index == 1


def test_krutog_kill_by_caged_matiki():
    """크루톡은 처치 대사가 없다: 우리에 갇힌 마티키 '우리를 열어 주게' = 처치 (1.0 로그 2026-12-13)."""
    g = Guide(parse_csv("id,area_name,quest\ng4_1_2,화산 땅굴,크루톡 처치\ng4_7,때까치 섬,하늘의 재앙"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G4_1_2", 50), LevelUp("t", "9", "a", "듀얼리스트", 50))
    t.feed(NpcLine("t", "9", "마티키", "이보게! 이 빌어먹을 짐승에게서 구해 주게나!"))
    t.feed(NpcLine("t", "9", "혈족의 군주 크루톡", "박살 내주마!"))
    f = t.chars["a"].step_flags["0"]
    assert f["boss"] == "engaged"
    t.feed(NpcLine("t", "9", "마티키", "이 빌어먹을 우리를 열어 주게!"))
    assert f["boss"] == "killed"


def test_odyg_kill_by_cedrus():
    """1.0 액트 5 오디그: 처치 대사가 없고 세드루스 '이렇게 될 필요는 없었다, 오디그' = 처치 (2026-12-13 로그)."""
    g = Guide(parse_csv("id,area_name,quest\ng5_1,오리아스 항구,오디그 처치\ng5_town,은신처,마을"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G5_1", 54), LevelUp("t", "9", "a", "듀얼리스트", 54))
    t.feed(NpcLine("t", "9", "세드루스", "이보게! 투사여... 날 좀 내려 주겠나?"))
    t.feed(NpcLine("t", "9", "경계 담당관 오디그", "둘 다 살아서 나가진 못한다!"))
    f = t.chars["a"].step_flags["0"]
    assert f["boss"] == "engaged"
    t.feed(NpcLine("t", "9", "세드루스", "이렇게 될 필요는 없었다, 오디그... 하지만 네가 선택한 길이지."))
    assert f["boss"] == "killed"


def test_paulius_by_essie_lines():
    """1.0 아홉의 요람: 파울리우스는 말이 없고 엣시 대사로 전투·처치 (2026-12-13 로그)."""
    g = Guide(parse_csv("id,area_name,quest\ng5_13,아홉의 요람,파울리우스\ng5_14,행진의 전당,네로"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G5_13", 59), LevelUp("t", "9", "a", "듀얼리스트", 56))
    t.feed(NpcLine("t", "9", "사라진 아이 엣시", "믿을 수가 없어..."))
    t.feed(NpcLine("t", "9", "사라진 아이 엣시", "네... 네 짓이구나! 네가 그런 거야! 파울리우스! 이 이단자를 죽여야 해!"))
    f = t.chars["a"].step_flags["0"]
    assert f["boss"] == "engaged"
    t.feed(NpcLine("t", "9", "사라진 아이 엣시", "뭐야!? 죽으면 안 돼! 나를 지켜야지! 일어나! 이 바보야!"))
    assert f["boss"] == "killed"


def test_nero_phase_and_kill():
    """1.0 행진의 전당 네로: 입장 연설은 전투 아님, 등장·2페이즈·처치 (2026-12-13 로그)."""
    g = Guide(parse_csv("id,area_name,quest\ng5_14,행진의 전당,네로\ng5_15,고귀한 테라스,마그누스"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G5_14", 59), LevelUp("t", "9", "a", "듀얼리스트", 56))
    who = "유토피아의 대제사장 네로"
    t.feed(NpcLine("t", "9", who, "선택받은 구원자를 보아라! 광장에서 그분이 우리의 운명을 선포하신다"))
    f = t.chars["a"].step_flags.setdefault("0", {})
    assert f.get("boss") != "engaged"
    t.feed(NpcLine("t", "9", who, "어리석은 자... 우리는 <i>{네가} 상상도 못 할 위대한 대의를 위해 싸운다!"))
    f = t.chars["a"].step_flags["0"]
    assert f["boss"] == "engaged"
    t.feed(NpcLine("t", "9", who, "으윽... 저 너머에 호소하노니..."))
    assert f["marker"] == "2페이즈"
    t.feed(NpcLine("t", "9", who, "으윽! 안 돼! <i>{안 돼!} 굴복하지 않겠다!"))
    assert f["boss"] == "killed"


def test_asala_dream_kill_by_hooded_one():
    """1.0 아살라의 꿈: 사망 대사 없이 두건 쓴 자 '수고했다. 제때 왔군' 으로 처치 (2026-12-13 로그)."""
    g = Guide(parse_csv("id,area_name,quest\ng6_2,아살라의 꿈,아살라\ng6_1,타락한 광야,광야"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G6_2", 61), LevelUp("t", "9", "a", "듀얼리스트", 63))
    t.feed(NpcLine("t", "9", "신성의 세케마 아살라", "두려워 마라! 내게 모든 것을 바쳐라! 그것이... 네 의무다!"))
    f = t.chars["a"].step_flags["0"]
    assert f["boss"] == "engaged"
    t.feed(NpcLine("t", "9", "두건 쓴 자", "수고했다. 제때 왔군."))
    assert f["boss"] == "killed"


def test_beast_by_hooded_one_english_lines_on_korean_client():
    """1.0 악몽의 연결부 짐승: 한국어 클라이언트에 영어로 찍힌 두건 쓴 자 대사 (2026-12-13 로그)."""
    g = Guide(parse_csv("id,area_name,quest\ng6_6_2,악몽의 연결부,짐승\ng_endgame_town,지구라트 피난처,도리아니"), "t")
    t = Tracker(g, encounters=ENC)
    feed(t, AreaEntered("t", "9", "G6_6_2", 64), LevelUp("t", "9", "a", "듀얼리스트", 64))
    t.feed(NpcLine("t", "9", "두건 쓴 자", "You must subdue it. Alone!"))
    f = t.chars["a"].step_flags["0"]
    assert f["marker"] == "혼자 제압" and f.get("boss") != "killed"
    t.feed(NpcLine("t", "9", "두건 쓴 자", "And so at last... it is done!"))
    assert f["boss"] == "killed"
