import json
from pathlib import Path

import pytest

from poe2_overlay.items import parse_item
from poe2_overlay.trade import (Filter, q20_defence, Query, RateLimited, RateLimiter, TradeClient, TradeData, bait, build_query, ex_text,
                                price_text, summary)
from test_items import BOOTS_EQUIPPED_KO, CROSSBOW, RING

# 카카오 거래소 /data/stats·static·items 에서 테스트 아이템에 필요한 것만 뽑은 것 (2026-10-17)
DATA = TradeData.from_json(json.loads((Path(__file__).parent / "fixtures" / "trade_ko_min.json").read_text(encoding="utf-8")))

SLIVERTONGUE = """아이템 종류: 활
아이템 희귀도: 고유
슬리버텅
맹신자 활
--------
물리 피해: 78-113 (augmented)
화염 피해: 13-16 (fire)
치명타 명중 확률: 10.20% (augmented)
초당 공격 횟수: 1.20
--------
요구 사항: 레벨 39, 70 민첩
--------
홈: S S
--------
아이템 레벨: 81
--------
화염 피해 13~16 추가 (rune)
민첩 +12 (rune)
--------
{ 고유 속성 부여 — 피해, 물리, 공격 }
물리 피해 47(40-48)~66(65-72) 추가
{ 고유 속성 부여 — 공격, 치명타 }
치명타 확률 +5.2(4-6)%
{ 고유 속성 부여 — 공격 }
화살이 갈라짐 — 변경이 불가능한 값
--------
백 개의 눈먼 머리가 공기 속 사냥감의 냄새를 맡다.
"""


def on(q: Query) -> dict:
    return {f.key: (f.min, f.max) for f in q.filters if f.enabled and f.kind not in ("opt", "rarity")}


def test_boots_search_uses_pseudo_totals_and_level():
    q = build_query(BOOTS_EQUIPPED_KO, DATA, char_level=45)
    assert q.category == "armour.boots" and q.rarity == "rare" and q.base == "도마뱀비늘 장화"
    assert on(q) == {"ev": (141.0, None),  # 회피 118 · 품질 0% → 품질 20% 기준
                      "pseudo.pseudo_increased_movement_speed": (20.0, None),  # 끼고 있는 수치 그대로
                     "pseudo.pseudo_total_attributes": (19.0, None), "lvl": (None, 45.0)}
    body = q.body()["query"]
    assert "name" not in body and "type" not in body  # 희귀는 이름이 아니라 카테고리·옵션으로
    assert body["filters"]["type_filters"]["filters"]["rarity"] == {"option": "nonunique"}
    assert body["filters"]["req_filters"]["filters"]["lvl"] == {"max": 45.0}
    assert {"id": "pseudo.pseudo_increased_movement_speed", "value": {"min": 20.0}} in body["stats"][0]["filters"]


def test_magic_weapon_base_and_dps_filter():
    q = build_query(CROSSBOW, DATA)
    assert q.base == "팽팽한 석궁" and q.category == "weapon.crossbow"
    # 마법: 베이스 이름 + DPS (냉기 피해·공격 속도 옵션은 DPS 에 들어 있어 끔), 아이템 레벨은 꺼 둠
    assert on(q) == {"type": (None, None), "dps": (26.0, None)}
    assert q.body()["query"]["type"] == "팽팽한 석궁"
    labels = {f.label: f.enabled for f in q.filters}
    assert labels["공격 속도 5% 증가"] is False and labels["냉기 피해 3~5 추가"] is False
    assert labels["아이템 레벨"] is False


def test_normal_base_uses_item_level_not_dps():
    white = CROSSBOW.replace("아이템 희귀도: 마법", "아이템 희귀도: 일반").replace("서리 내린 팽팽한 석궁 - 스킬", "팽팽한 석궁")
    q = build_query(white, DATA)
    assert on(q) == {"type": (None, None), "ilvl": (6.0, None)}  # 제작 베이스: 베이스 + 아이템 레벨
    assert q.body()["query"]["filters"]["type_filters"]["filters"]["ilvl"] == {"min": 6.0}


def test_toggling_filters_changes_body():
    q = build_query(BOOTS_EQUIPPED_KO, DATA, char_level=45)
    next(f for f in q.filters if f.key == "pseudo.pseudo_increased_movement_speed").enabled = False  # 이동 속도 끄기
    q.status, q.indexed = "available", ""
    body = q.body()["query"]
    ids = [f["id"] for f in body["stats"][0]["filters"]]
    assert "pseudo.pseudo_increased_movement_speed" not in ids
    assert body["status"] == {"option": "available"} and "indexed" not in body["filters"]["trade_filters"]["filters"]


def test_ring_resist_line_maps_to_total_resistance():
    q = build_query(RING, DATA)
    assert on(q) == {"type": (None, None), "pseudo.pseudo_total_resistance": (7.0, None)}
    assert any(f.label == "화염 저항 +7%" and not f.enabled for f in q.filters)


def test_unique_searches_by_name_with_mods_listed_off():
    q = build_query(SLIVERTONGUE, DATA, char_level=45, profile="attack")
    body = q.body()["query"]
    assert body["name"] == "슬리버텅" and body["type"] == "맹신자 활"
    assert body["filters"]["type_filters"]["filters"]["rarity"] == {"option": "unique"}
    assert on(q) == {}
    groups = {f.label: f.ids[0].split(".")[0] for f in q.filters if f.kind == "stat"}
    assert groups["민첩 +12"] == "rune" and groups["화살이 갈라짐"] == "explicit"


def test_currency_goes_to_exchange_and_gems_by_level():
    q = build_query("아이템 종류: 화폐\n아이템 희귀도: 화폐\n신성한 오브\n--------\n", DATA)
    assert q.exchange == "divine" and not q.unsupported
    gem = "아이템 종류: 스킬 젬\n아이템 희귀도: 젬\n얼음 화살\n--------\n레벨: 18\n품질: +20%\n"
    g = build_query(gem, DATA)
    assert on(g) == {"type": (None, None), "gem_level": (18.0, None), "quality": (20.0, None)}
    body = g.body()["query"]
    assert body["type"] == "얼음 화살" and body["filters"]["misc_filters"]["filters"]["gem_level"] == {"min": 18.0}
    assert build_query("아이템 종류: 퀘스트 아이템\n아이템 희귀도: 퀘스트\n무언가\n--------\n", DATA).unsupported


def test_english_text_on_kakao_translates_names():
    ko = {"items": {"result": [{"id": "weapon", "entries": [{"type": "맹신자 활"}, {"type": "맹신자 활", "name": "슬리버텅"}]}]}}
    en = {"items": {"result": [{"id": "weapon", "entries": [{"type": "Zealot Bow"}, {"type": "Zealot Bow", "name": "Slivertongue"}]}]},
          "stats": {"result": []}}
    d = TradeData.from_json(ko, en)
    assert d.name("Slivertongue") == "슬리버텅" and d.name("Zealot Bow") == "맹신자 활" and "Zealot Bow" in d.bases


def test_rate_limiter_follows_headers():
    rl = RateLimiter()
    assert rl.wait_time("search", now=0) == 0
    rl.record("search", now=0)
    assert rl.wait_time("search", now=1) == pytest.approx(4)  # 규칙을 모를 때: 5초에 1번
    rl.update("search", {"X-Rate-Limit-Rules": "Ip", "X-Rate-Limit-Ip": "5:10:60,15:60:300",
                         "X-Rate-Limit-Ip-State": "5:10:0,5:60:0"}, now=1)
    assert rl.wait_time("search", now=2) > 5  # 서버가 센 5번이 10초 창을 채움
    rl.update("search", {"X-Rate-Limit-Rules": "Ip", "X-Rate-Limit-Ip": "5:10:60",
                         "X-Rate-Limit-Ip-State": "6:10:60"}, now=3)
    assert rl.wait_time("search", now=4) >= 59  # 차단 중


def test_client_search_fetch_cache_and_limit():
    calls = []

    def opener(url, data):
        calls.append(url)
        head = {"X-Rate-Limit-Rules": "Ip", "X-Rate-Limit-Ip": "5:10:60", "X-Rate-Limit-Ip-State": "1:10:0"}
        if "/search/" in url:
            return 200, head, json.dumps({"id": "Q1", "total": 3, "result": ["a", "b", "c"]}).encode()
        listing = lambda amt, cur: {"listing": {"price": {"amount": amt, "currency": cur}, "indexed": "2026-10-16T00:00:00Z",
                                                "account": {"name": "x"}}}
        return 200, head, json.dumps({"result": [listing(1, "chaos"), listing(4, "chaos"), listing(4, "chaos")]}).encode()

    client = TradeClient("kakao", opener=opener)
    q = build_query(BOOTS_EQUIPPED_KO, DATA, char_level=45)
    res = client.search("HC Forbidden Rites", q)
    assert res.total == 3 and [l.amount for l in res.listings] == [1, 4, 4]
    assert calls[0].endswith("/api/trade2/search/poe2/HC%20Forbidden%20Rites")
    assert calls[1].endswith("/api/trade2/fetch/a,b,c?query=Q1")
    assert res.url == "https://poe.kakaogames.com/trade2/search/poe2/HC%20Forbidden%20Rites/Q1"
    low, mid, groups = summary(res)
    assert (low.amount, mid.amount) == (1, 4) and groups == [("chaos", 1, 4, 3)]
    assert price_text(4, "chaos") == "4 카오스" and price_text(1, "exalted", lang="en") == "1 ex"
    assert client.search("HC Forbidden Rites", q) is res and len(calls) == 2  # 같은 검색은 캐시
    q.filters[0].min = 10
    with pytest.raises(RateLimited):  # 방금 보낸 검색 뒤 바로 또 → 기다려야 하면 보내지 않음
        client.limiter.policies["search"] = client.limiter.policies["search"][:0] or []
        client.limiter.blocked_until = 10 ** 9
        client.search("HC Forbidden Rites", q)


def test_exchange_works_when_the_trade_site_refuses():
    """교환소 API 는 로그인 없이는 401 Unauthorized (2026-12-30, 바알 오브): poe.ninja 시세로 답한다."""
    calls = []

    def opener(url, data):
        calls.append(url)
        if "type=Currency" in url:
            return 200, {}, json.dumps({"core": {"rates": {"exalted": 370}}, "lines": [{"id": "vaal", "primaryValue": 0.01}]}).encode()
        if "type=SoulCores" in url:  # 거래소 묶음 이름은 Vaal
            return 200, {}, json.dumps({"core": {"rates": {"exalted": 370}}, "lines": [{"id": "core", "primaryValue": 1}]}).encode()
        return 401, {}, json.dumps({"error": {"code": 8, "message": "Unauthorized"}}).encode()

    client = TradeClient("kakao", opener=opener)
    res = client.exchange("L", "vaal")
    assert abs(res.unit_ex - 3.7) < 1e-9 and res.url.endswith("/trade2/exchange/poe2/L")
    assert not any("/exchange/poe2/" in c for c in calls)  # ninja 에 있으면 거래소는 부르지 않는다
    assert client.exchange("L", "core", "Vaal").unit_ex == 370
    assert client.exchange("L", "unknown").unit_ex is None  # 둘 다 없으면 오류 대신 '시세 없음'


def test_exchange_unit_price_and_rates_on_listings():
    def offer(pay, get):
        return {"listing": {"offers": [{"exchange": {"currency": "exalted", "amount": pay},
                                        "item": {"currency": "x", "amount": get}}]}}
    calls, sent = [], []

    def opener(url, data):
        calls.append(url)
        head = {"X-Rate-Limit-Rules": "Ip", "X-Rate-Limit-Ip": "5:15:60", "X-Rate-Limit-Ip-State": "1:15:0"}
        if "poe.ninja" in url:
            if "type=Runes" in url:
                return 200, {}, json.dumps({"core": {"rates": {"exalted": 300}}, "lines": [{"id": "rune_x", "primaryValue": 0.1}]}).encode()
            return 500, {}, b""  # Currency: 실패 → 교환소 중간값으로
        if "/api/trade2/exchange/" in url:
            sent.append(data)
            want = json.loads(data)["query"]["want"][0]
            pays = {"divine": [(300, 1), (320, 1), (400, 1)], "chaos": [(1, 1), (2, 1), (2, 1)]}.get(want, [])
            return 200, head, json.dumps({"id": "E1", "total": 3, "result": {str(i): offer(*o) for i, o in enumerate(pays)}}).encode()
        if "/search/" in url:
            return 200, head, json.dumps({"id": "Q1", "total": 3, "result": ["a", "b", "c"]}).encode()
        l = lambda amt, cur: {"listing": {"price": {"amount": amt, "currency": cur}, "indexed": "", "account": {"name": "x"}}}
        return 200, head, json.dumps({"result": [l(2, "chaos"), l(10, "exalted"), l(1, "divine")]}).encode()

    client = TradeClient("kakao", opener=opener)
    ex = client.exchange("L", "divine")
    assert ex.unit_ex == 320 and ex.url.endswith("/trade2/exchange/poe2/L/E1")
    assert json.loads(sent[0])["query"]["status"] == {"option": "online"}  # 거래소에서 열기는 온라인 매물만
    res = client.search("L", build_query(BOOTS_EQUIPPED_KO, DATA))
    client.add_rates("L", res)
    assert [l.ex for l in res.listings] == [4, 10, 320]  # 카오스 1 = 2 엑잘(중간값), 신성은 위에서 받은 환율 그대로
    assert sum("/api/trade2/exchange/" in c for c in calls) == 2  # 신성 환율은 캐시
    assert client.exchange("L", "rune_x", "Runes").unit_ex == 30  # ninja: 0.1 신성 × 300
    assert bait(res) is False and ex_text(320) == "320 엑잘" and ex_text(1.25) == "1.2 엑잘"
    res.listings[0].ex = 0.5
    assert bait(res) is True
    res.listings = [res.listings[2], res.listings[0], res.listings[1]]  # 신성 1개가 맨 앞이어도
    client.add_rates("L", res)
    assert [l.currency for l in res.listings] == ["chaos", "exalted", "divine"]  # 엑잘 환산 순


def test_wheel_nudges_value_and_turns_filter_on():
    q = build_query(BOOTS_EQUIPPED_KO, DATA, char_level=45)
    move = next(f for f in q.filters if f.key == "pseudo.pseudo_increased_movement_speed")
    dex = next(f for f in q.filters if f.label == "민첩 +19")
    assert move.nudge(+2) and move.min == 30 and move.orig == 20  # 이동 속도는 5 단위
    dex.enabled = False
    assert dex.nudge(-1) and dex.min == 18 and dex.enabled  # 옵션 한 줄: 19 의 약 5% = 1, 휠로 바꾸면 켠다
    lvl = next(f for f in q.filters if f.key == "lvl")
    assert lvl.nudge(+1) and lvl.max == 46  # 레벨은 1 단위
    assert Filter("x", "x", "stat", min=0.5).nudge(+1) and Filter("x", "x", "stat", min=0.5).nudge(-9)
    assert not Filter("type", "베이스", "type").nudge(1)  # 수치 없는 조건


def test_wheel_steps_per_filter():
    q = build_query(BOOTS_EQUIPPED_KO, DATA)
    attrs = next(f for f in q.filters if f.key == "pseudo.pseudo_total_attributes")
    assert attrs.nudge(+1) and attrs.min == 20  # 합계는 1 단위 (사용자 요청)
    dps = next(f for f in build_query(CROSSBOW, DATA).filters if f.key == "dps")
    assert dps.nudge(-1) and dps.min == 25


def test_reset_and_average_label():
    q = build_query(CROSSBOW, DATA)
    cold = next(f for f in q.filters if f.label == "냉기 피해 3~5 추가")
    assert cold.avg and cold.min == 4  # 두 값은 평균으로 비교
    cold.nudge(+3)
    assert cold.min == 7 and cold.enabled and cold.changed
    cold.reset()
    assert cold.min == 4 and not cold.enabled and not cold.changed


def test_sockets_level_and_corrupted_filters():
    q = build_query(SLIVERTONGUE + "--------" + chr(10) + "타락" + chr(10), DATA)
    f = {x.key: x for x in q.filters}
    assert f["rune_sockets"].min == 2 and not f["rune_sockets"].enabled  # 홈: S S
    assert f["lvl"].max == 39 and not f["lvl"].enabled  # 레벨링이 아니면 꺼 둠
    cor = f["corrupted"]
    assert cor.text == "true"  # 타락한 아이템은 타락만으로 시작
    assert q.body()["query"]["filters"]["misc_filters"]["filters"]["corrupted"] == {"option": "true"}
    cor.cycle()
    assert cor.text == "" and "misc_filters" not in q.body()["query"]["filters"] and cor.changed
    cor.cycle()
    assert cor.text == "false"
    cor.reset()
    assert cor.text == "true"


def test_socketless_armour_still_offers_socket_filter():
    f = next(x for x in build_query(BOOTS_EQUIPPED_KO, DATA).filters if x.key == "rune_sockets")
    assert f.min == 0 and not f.enabled
    assert f.nudge(+1) and f.min == 1 and f.enabled  # 휠로 1개 이상
    assert not any(x.key == "rune_sockets" for x in build_query(RING, DATA).filters)  # 장신구는 홈이 있을 때만
    holed = RING.replace("아이템 레벨: 7", chr(10).join(["홈: S", "--------", "아이템 레벨: 7"]))
    assert any(x.key == "rune_sockets" and x.min == 1 for x in build_query(holed, DATA).filters)


def test_league_display_names():
    d = TradeData.from_json({"leagues": {"result": [{"id": "Forbidden Rites", "text": "금단의 의식"},
                                                    {"id": "HC Forbidden Rites", "text": "HC Forbidden Rites"}]}})
    assert d.leagues["Forbidden Rites"] == "금단의 의식" and d.leagues["HC Forbidden Rites"] == "HC Forbidden Rites"


def test_ssf_leagues_use_trade_league():
    from poe2_overlay.trade import trade_league
    assert trade_league("HC Forbidden Rites") == ("HC Forbidden Rites", False)
    assert trade_league("SSF Forbidden Rites") == ("Forbidden Rites", True)
    assert trade_league("HC SSF Forbidden Rites") == ("HC Forbidden Rites", True)
    assert trade_league("SSF Hardcore") == ("Hardcore", True) and trade_league("SSF Standard") == ("Standard", True)


def test_search_url_reflects_current_filters():
    import json as _json
    import urllib.parse as _up
    from poe2_overlay.trade import search_url
    q = build_query(BOOTS_EQUIPPED_KO, DATA, char_level=28)
    next(f for f in q.filters if f.key == "lvl").enabled = False  # 착용 레벨 끄기
    url = search_url("kakao", "HC Forbidden Rites", q)
    assert url.startswith("https://poe.kakaogames.com/trade2/search/poe2/HC%20Forbidden%20Rites?q=")
    body = _json.loads(_up.unquote(url.split("?q=", 1)[1]))
    assert "req_filters" not in body["query"]["filters"] and body["sort"] == {"price": "asc"}


def test_trade_data_cache_refetched_after_patch(tmp_path):
    # 2026-12-12 1.0: 패치 직전에 받은 거래소 데이터(옵션·젬 목록)를 하루 동안 쓰지 않게
    import os, time
    from poe2_overlay.trade import DATA_KINDS, TradeData
    for kind in DATA_KINDS:
        p = tmp_path / f"kakao_{kind}.json"
        p.write_text('{"result": []}', encoding="utf-8")
        os.utime(p, (time.time() - 3600, time.time() - 3600))  # 한 시간 전 (하루 안)
    calls = []
    fetch = lambda url: calls.append(url) or b'{"result": []}'
    TradeData.load(tmp_path, "kakao", fetch=fetch)
    assert calls == []  # 패치 전이면 캐시 그대로
    TradeData.load(tmp_path, "kakao", fetch=fetch, since=time.time() - 60)
    assert len(calls) == len(DATA_KINDS)  # 패치를 본 뒤면 다시 받는다


def test_current_league_when_game_config_is_blank():
    # 2026-12-12 1.0: 새 리그(레이클라스트의 정복자들) 캐릭터를 만들었는데 league_selected= 가 비어 있음
    from poe2_overlay.trade import current_league
    from poe2_overlay.tracker import league_for_mode
    leagues = {"Conquerors of Wraeclast": "레이클라스트의 정복자들", "HC Conquerors of Wraeclast": "하드코어",
               "Standard": "스탠다드", "Hardcore": "하드코어"}
    assert current_league(leagues) == "Conquerors of Wraeclast"
    assert league_for_mode(current_league(leagues), "하드코어") == "HC Conquerors of Wraeclast"
    assert current_league({"Standard": "", "Hardcore": ""}) == ""


def test_rarity_filter_cycles_and_starts_magic_for_magic_items():
    """희귀도: 마법 아이템은 '마법만'으로 시작, 누를 때마다 고유 아님 → 일반 → 마법 → 희귀 (2026-12-22)."""
    def rarity(q):
        return q.body()["query"]["filters"]["type_filters"]["filters"]["rarity"]["option"]

    q = build_query(CROSSBOW, DATA)
    f = next(f for f in q.filters if f.kind == "rarity")
    assert rarity(q) == "magic" and not f.changed
    seen = []
    for _ in range(4):
        f.cycle()
        seen.append(rarity(q))
    assert seen == ["rare", "nonunique", "normal", "magic"]
    f.cycle()
    f.reset()
    assert rarity(q) == "magic"
    rare = build_query(BOOTS_EQUIPPED_KO, DATA, char_level=45)  # 희귀는 예전 그대로 '고유 아님'에서 시작
    assert rarity(rare) == "nonunique"
    assert not any(f.kind == "rarity" for f in build_query(SLIVERTONGUE, DATA).filters)  # 고유는 이름으로 찾으므로 없음


def test_armour_defences_are_filters_like_weapon_dps():
    """방어구: 표시된 방어도·회피·에너지 보호막 이상 (희귀·마법은 켬, 일반 베이스는 끔, 고유는 없음). 휠 한 칸 10."""
    gloves = ("아이템 종류: 장갑\n아이템 희귀도: 희귀\n공포 손\n주조한 미트\n--------\n품질: +20% (augmented)\n"
              "방어도: 1,204 (augmented)\n에너지 보호막: 85 (augmented)\n--------\n아이템 레벨: 70\n--------\n"
              "최대 생명력 +60\n")
    q = build_query(gloves, DATA)
    assert on(q)["ar"] == (1204.0, None) and on(q)["es"] == (85.0, None) and "ev" not in on(q)
    eq = q.body()["query"]["filters"]["equipment_filters"]["filters"]
    assert eq["ar"] == {"min": 1204.0} and eq["es"] == {"min": 85.0}
    ar = next(f for f in q.filters if f.key == "ar")
    ar.nudge(-1)
    assert ar.min == 1194.0
    white = gloves.replace("희귀도: 희귀\n공포 손\n", "희귀도: 일반\n")
    assert "ar" not in on(build_query(white, DATA))  # 제작 베이스: 꺼 둠
    assert not any(f.key in ("ar", "ev", "es") for f in build_query(white.replace("일반", "고유"), DATA).filters)
    assert not any(f.key in ("ar", "ev", "es") for f in build_query(RING, DATA).filters)  # 장신구는 아님


TARGE_KO = """아이템 종류: 타지
아이템 희귀도: 희귀
지옥 상징
조각된 타지
--------
막기 확률: 28% (augmented)
방어도: 154 (augmented)
회피: 140 (augmented)
--------
요구 사항: 레벨 56, 24 (augmented) 힘, 24 (augmented) 민첩
--------
아이템 레벨: 81
--------
스킬 부여: 흘려보내기
--------
{ 접두어 속성 부여 "듀얼리스트의" (등급: 4) — 방어도, 회피 }
방어도 및 회피 73(68-79)% 증가
{ 접두어 속성 부여 "정정한" (등급: 11) — 생명력 }
생명력 최대치 +19(10-19)
{ 접미어 속성 부여 "- 화산" (등급: 3) — 원소, 화염, 저항 }
화염 저항 +34(31-35)%
{ 접미어 속성 부여 "- 번개" (등급: 2) — 원소, 번개, 저항 }
번개 저항 +40(36-40)%
"""


@pytest.mark.parametrize("cls,cat", [("타지", "armour.targe"), ("문양 방패", "armour.crestshield"),
                                     ("거대 방패", "armour.towershield"), ("Targes", "armour.targe"),
                                     ("Crest Shields", "armour.crestshield")])
def test_shield_kinds_since_1_0(cls, cat):
    """1.0 방패는 거대 방패·타지·문양 방패로 나뉜다 — 타지는 '이 종류는 시세를 찾지 못합니다'였다 (2026-12-22)."""
    text = TARGE_KO.replace("아이템 종류: 타지", ("아이템 종류: " if "방패" in cls or cls == "타지" else "Item Class: ") + cls)
    q = build_query(text, DATA)
    assert not q.unsupported and q.category == cat
    assert on(q)["ar"] == (171.0, None) and on(q)["ev"] == (156.0, None)  # 품질 0% · 방어도 및 회피 73% 증가 → 품질 20% 기준
    assert parse_item(text).hand == "off"


CHEST_Q6 = """아이템 종류: 갑옷
아이템 희귀도: 희귀
혼란스러운 대피소
정복자 판금 갑옷
--------
퀄리티: +6% (augmented)
방어도: 1193 (augmented)
--------
요구 사항: 레벨 67, 78 (augmented) 힘
--------
아이템 레벨: 70
--------
화염 저항 +18% (rune)
--------
방어도 +40(30-41)
방어도 22(21-26)% 증가
방어도 +240(222-248)
방어도 23(15-26)% 증가
냉기 저항 +17(16-20)%
"""


def test_defences_compare_at_20_quality_like_the_trade_site():
    """거래소는 방어 수치를 품질 20% 로 바꿔 비교한다: '1193 이상'에 표시 1018~1224 매물이 나왔다 (2026-12-22 카카오).
    퀄리티 6% · 방어도 증가 45% 갑옷 → 1193 × 165/151 = 1303. 카카오 한국어는 '품질'이 아니라 '퀄리티'."""
    q = build_query(CHEST_Q6, DATA)
    ar = next(f for f in q.filters if f.key == "ar")
    assert ar.min == 1303.0 and ar.label == "방어도 (품질 20%)"
    assert q20_defence(500, 50, 20) == 500 and q20_defence(100, 0, 0) == 120
    en = "Item Class: Gloves\nRarity: Rare\nX\nY\n--------\nQuality: +10% (augmented)\nEnergy Shield: 130 (augmented)\n" \
         "--------\nItem Level: 70\n--------\n30% increased Energy Shield\n+20 to maximum Energy Shield\n"
    assert next(f for f in build_query(en, DATA).filters if f.key == "es").min == 139.0  # 130 × 150/140


AMULET = """아이템 종류: 목걸이
아이템 희귀도: 희귀
시험용 펜던트
태양의 목걸이
--------
요구 사항: 레벨 30
--------
아이템 레벨: 48
--------
{ 고정 속성 부여 }
정신력 +11(10-15)
--------
{ 접두어 속성 부여 "여자작의" (등급: 3) }
정신력 +38(38-42)
{ 접미어 속성 부여 "- 위험" (등급: 6) — 치명타 }
치명타 확률 11(10-14)% 증가
"""
AMULET_DATA = TradeData.from_json({"stats": {"result": [
    {"id": "explicit", "entries": [
        {"id": "explicit.stat_3981240776", "text": "정신력 #"}, {"id": "explicit.stat_2704225257", "text": "정신력 #"},
        {"id": "explicit.stat_587431675", "text": "치명타 확률 #% 증가"},
        {"id": "explicit.stat_2375316951", "text": "치명타 확률 #% 증가"}]},
    {"id": "implicit", "entries": [{"id": "implicit.stat_3981240776", "text": "정신력 #"}]}]}})
COMPLEX = "쿼리가 너무 복잡합니다. 사용하는 필터 개수를 줄이십시오.\n로그인 시, 이 제한 수치가 증가합니다."


def test_amulet_duplicate_stat_ids_do_not_make_count_groups():
    q = build_query(AMULET, AMULET_DATA, char_level=44)
    mods = [(f.ids, f.value, f.enabled) for f in q.filters if f.kind == "stat"]
    assert mods == [(("implicit.stat_3981240776",), 11.0, False),  # 베이스에 원래 붙은 것은 꺼 둔다
                    (("explicit.stat_3981240776",), 38.0, True), (("explicit.stat_587431675",), 11.0, True)]
    assert [s["type"] for s in q.body()["query"]["stats"]] == ["and"]


def test_too_complex_search_keeps_the_filters_on_the_card():
    from types import SimpleNamespace
    from poe2_overlay import app as A
    from poe2_overlay.trade import TooComplex
    client = TradeClient("kakao", opener=lambda u, d: (400, {}, json.dumps({"error": {"code": 2, "message": COMPLEX}}).encode()))
    q = build_query(AMULET, AMULET_DATA, char_level=44)
    with pytest.raises(TooComplex):
        client.search("L", q)
    shown, redo = [], []
    s = SimpleNamespace(_price_result=("complex", (q, AMULET_DATA), None), _price_busy=True, _price_league="L", _price_ssf=False,
                        _price_dirty=True, lang="ko", realm="kakao", price_head="",
                        _show_price=lambda body, color, *a, **k: shown.append((body, k.get("tools"))), _redo_price=lambda: redo.append(1))
    s._render_price = lambda: A.Controller._render_price(s)
    A.Controller._handle_price_result(s)
    (top, rows, bottom), tools = shown[-1]
    assert "거래소가 거절" in top and len(rows) == 5 and "s:go" in bottom and not s._price_busy
    assert any(link.startswith("http") for _, link, _ in tools)  # ↗ 거래소에서 직접 보기
    i = next(i for i, f in enumerate(q.filters) if f.ids == ("explicit.stat_587431675",))
    A.Controller.on_price_link(s, f"f:{i}")  # 치명타를 끄고
    assert not q.filters[i].enabled and "s:go" in shown[-1][0][2]
    A.Controller.on_price_link(s, "s:go")  # 다시 검색
    assert redo == [1]
    s._price_result = ("error", (None, None), "no network")  # 데이터도 못 받았으면 고칠 조건이 없다: 문구만
    A.Controller._handle_price_result(s)
    assert "no network" in shown[-1][0]
