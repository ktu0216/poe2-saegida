import json

from poe2_overlay.builds import GemNames, families, pick_stage, plan, scan


def write(folder, fname, name, skills):
    (folder / f"{fname}.build").write_text(json.dumps({"name": name, "ascendancy": "Mercenary3",
                                                       "skills": skills}), encoding="utf-8")


def gem(gid, lo, hi=100, sup=()):
    return {"id": f"Metadata/Items/Gem/{gid}", "level_interval": [lo, hi],
            "support_skills": [{"id": f"Metadata/Items/Gems/{s}"} for s in sup]}


def test_stage_selection_and_plan(tmp_path):
    write(tmp_path, "a1", "Act 1 - [0.5.5] TWISTER GEMLING Legionna", [gem("SkillGemTwister", 1)])
    write(tmp_path, "a2", "Act 2 - [0.5.5] TWISTER GEMLING Legionna", [gem("SkillGemTwister", 1)])
    write(tmp_path, "i", "Interludes - [0.5.5] TWISTER GEMLING Leg", [gem("SkillGemTwister", 1)])
    write(tmp_path, "t", "Endgame Tankier - [0.5.5] TWISTER GEMLIN", [])
    write(tmp_path, "b", "Budget Endgame - [0.5.5] TWISTER GEMLING", [])
    write(tmp_path, "g", "LvL 1~42 - [POE2 0.5.5] 젬링 유탄",
          [gem("SkillGemExplosiveGrenade", 1, sup=["SupportGemScattershotTwo"]),
           gem("SkillGemHeraldOfAsh", 10), gem("SkillGemGasGrenade", 14)])
    fam = families(scan(tmp_path))
    assert len(fam) == 2
    tw = next(f for f in fam.values() if "TWISTER" in f[0].label)
    assert tw[0].label == "[0.5.5] TWISTER GEMLING Legionna"
    assert pick_stage(tw, "액트 2", 20).stage == "Act 2"
    assert pick_stage(tw, "막간 3", 50).stage == "Interludes"
    assert pick_stage(tw, "엔드게임", 70).stage == "Budget Endgame"
    gr = next(f for f in fam.values() if "유탄" in f[0].label)
    p = plan(pick_stage(gr, "액트 1", 10), 10)
    assert [g.id.rsplit("/", 1)[-1] for g in p.now] == ["SkillGemExplosiveGrenade", "SkillGemHeraldOfAsh"]
    assert [g.lo for g in p.upcoming] == [14] and [g.lo for g in p.unlocked_at] == [10]


def test_gem_names_korean_and_fallback(tmp_path):
    (tmp_path / "ko_names.json").write_text(json.dumps(
        {"gems": {"Explosive Grenade": "폭발 유탄", "Scattershot": "산탄"}}), encoding="utf-8")
    names = GemNames.load(tmp_path)
    assert names("Metadata/Items/Gem/SkillGemExplosiveGrenade") == "폭발 유탄"
    assert names("Metadata/Items/Gems/SupportGemScattershotTwo") == "산탄 II"
    assert names("Metadata/Items/Gem/SupportGemExpedite") == "Expedite (한글명 미확인)"


def test_numbered_names_group_and_pick(tmp_path):
    write(tmp_path, "a", "젬링 유탄 0. 액트 올인원", [gem("SkillGemExplosiveGrenade", 1)])
    write(tmp_path, "b", "젬링 유탄 1. Lv 1-42", [gem("SkillGemExplosiveGrenade", 1)])
    write(tmp_path, "c", "젬링 유탄 2. Lv 43-62", [gem("SkillGemExplosiveGrenade", 1)])
    write(tmp_path, "d", "젬링 유탄 3. 엔드 초기", [])
    write(tmp_path, "e", "젬링 유탄 4. 엔드 후기", [])
    fam = families(scan(tmp_path))
    assert list(fam) == ["젬링 유탄"] and len(fam["젬링 유탄"]) == 5
    files = fam["젬링 유탄"]
    assert pick_stage(files, "액트 3", 34).stage == "LvL 1~42"
    assert pick_stage(files, "막간 2", 50).stage == "LvL 43~62"
    assert pick_stage(files, "엔드게임", 70).stage == "Early Endgame"


def test_family_for_class_only_when_unique(tmp_path):
    from poe2_overlay.builds import family_for_class
    (tmp_path / "s.build").write_text(json.dumps({"name": "Act 1 - Navira", "ascendancy": "Sorceress3", "skills": []}),
                                      encoding="utf-8")
    write(tmp_path, "m1", "젬링 유탄 1. Lv 1-42", [])
    write(tmp_path, "m2", "Act 1 - TWISTER", [])
    b = scan(tmp_path)
    assert family_for_class(b, "소서리스") == "Navira"
    assert family_for_class(b, "머서너리") is None  # 두 묶음 → 모름
    assert family_for_class(b, "젬링 리저네어") is None
    assert family_for_class(b, "워리어") is None


def test_uncut_gem_parse_and_advice(tmp_path):
    from poe2_overlay.builds import parse_uncut, uncut_advice
    ko = "아이템 종류: 미가공 스킬 젬\n아이템 희귀도: 화폐\n미가공 스킬 젬\n--------\n레벨: 5\n--------\n아이템 레벨: 30\n"
    assert parse_uncut(ko) == ("skill", 5)
    assert parse_uncut("Item Class: Uncut Gems\nRarity: Currency\nUncut Support Gem (Level 2)\n") == ("support", 2)
    assert parse_uncut("아이템 종류: 반지\n") is None
    write(tmp_path, "g", "LvL 1~42 - 젬링 유탄",
          [gem("SkillGemExplosiveGrenade", 1, sup=["SupportGemScattershotTwo", "SupportGemExpedite"]),
           gem("SkillGemHeraldOfAsh", 10), gem("SkillGemGasGrenade", 14, sup=["SupportGemDeliberation"])])
    b = scan(tmp_path)[0]
    names = lambda i: i.rsplit("/", 1)[-1]
    skill = uncut_advice(b, "skill", 5, 12, names)
    assert "SkillGemExplosiveGrenade" in skill and "SkillGemGasGrenade (Lv 14)" in skill
    assert "HeraldOfAsh" not in skill  # 정신력 젬은 따로
    assert "SkillGemHeraldOfAsh" in uncut_advice(b, "spirit", 8, 12, names)
    sup = uncut_advice(b, "support", 1, 12, names)
    assert "SupportGemExpedite" in sup and "더 높은 등급 필요: SupportGemScattershotTwo" in sup


def test_numbered_act_split_by_level(tmp_path):
    for i, stage in enumerate(["액트 1", "액트 2 Lv 1-21", "액트 2 Lv 22+", "액트 3", "막간", "엔드 초기"], 1):
        (tmp_path / f"{i}.build").write_text(json.dumps(
            {"name": f"쉴드 스미스 {i}. {stage}", "ascendancy": "Warrior3", "skills": []}), encoding="utf-8")
    files = families(scan(tmp_path))["쉴드 스미스"]
    assert pick_stage(files, "액트 2", 18).name.endswith("Lv 1-21")
    assert pick_stage(files, "액트 2", 24).name.endswith("Lv 22+")
    assert pick_stage(files, "액트 1", 24).name.endswith("액트 1")
    assert pick_stage(files, "막간 1", 55).name.endswith("막간")


def test_numbered_full_and_low_life_endgame(tmp_path):
    stages = ["액트 1", "액트 2", "액트 3", "액트 4 이후", "엔드 풀라이프", "엔드 로우라이프"]
    for i, stage in enumerate(stages, 1):
        (tmp_path / f"{i}.build").write_text(json.dumps(
            {"name": f"전염 리치 {i}. {stage}", "ascendancy": "Witch3", "skills": []}), encoding="utf-8")
    files = families(scan(tmp_path))["전염 리치"]
    assert pick_stage(files, "막간 2", 50).name.endswith("액트 4 이후")
    assert pick_stage(files, "엔드게임", 70).name.endswith("엔드 풀라이프")  # 입문용(풀라이프)부터

def test_gem_names_pob_ids_and_spirit():
    from pathlib import Path
    from poe2_overlay.config import resource_dir
    g = resource_dir() / "guides"
    names = GemNames.load(None, g / "gem_names_ko.json", g / "gem_names_trade.json", g / "gem_ids_pob.json", g / "gem_names_game.json")
    assert names("Metadata/Items/Gems/SupportGemMartialTempo") == "빠른 공격 I"  # 내부 이름 → Rapid Attacks I
    assert names("Metadata/Items/Gem/SkillGemPlayerDefault2HMace") == "기본 공격: 철퇴 타격 (젬 아님)"
    assert names("Metadata/Items/Gem/SkillGemAscendancyVirtuousBarrier").startswith("전직 스킬")
    assert names("Metadata/Items/Gems/SupportGemScattershotTwo") == "다중 사격 II"
    assert names("Metadata/Items/Gems/SupportGemUulNetolsEmbrace") == "울네톨의 포옹"
    assert names.spirit("Metadata/Items/Gem/SkillGemHeraldOfAsh")
    assert not names.spirit("Metadata/Items/Gem/SkillGemExplosiveGrenade")


def test_pre_ascend_stage_until_first_ascension(tmp_path):
    for i, stage in enumerate(["액트 1-2 (전직 전)", "액트 2", "액트 3"], 1):
        (tmp_path / f"{i}.build").write_text(json.dumps(
            {"name": f"바라시타 {i}. {stage}", "ascendancy": "Sorceress3", "skills": []}), encoding="utf-8")
    files = families(scan(tmp_path))["바라시타"]
    assert pick_stage(files, "액트 2", 14, ascended=False).name.endswith("(전직 전)")
    assert pick_stage(files, "액트 2", 22, ascended=True).name.endswith("2. 액트 2")
    assert pick_stage(files, "액트 1", 5, ascended=False).name.endswith("(전직 전)")
    assert pick_stage(files, "액트 3", 30, ascended=False).name.endswith("액트 3")
    assert pick_stage(files, "액트 2", 14).name.endswith("2. 액트 2")  # 모르면 예전 방식


def _zip(path, title, variants):
    import zipfile
    with zipfile.ZipFile(path, "w") as z:
        for v in variants:
            name = f"{v} - {title}"[:40]
            z.writestr(f"{name}.build", json.dumps({"name": name, "ascendancy": "Monk1", "author": "A",
                                                    "link": "https://example.test/b", "skills": []}))
    return path


def test_import_zip_names_stages_in_order(tmp_path):
    from poe2_overlay.builds import apply_import, load_meta, name_plan, read_bundle, suggest_family
    title = "[0.5.5] Giga Bonk Martial Artist - Falling Thunder Monk - League Starter to Endgame"
    z = _zip(tmp_path / f"{title}.zip", title,
             ["Mirror Tier Investment", "Interludes", "Act 2", "Mid Endgame - Chaos Inoculation Swap", "Act 1",
              "Act 4 - Hollow Form Temp Swap", "Early Endgame - Ailiths Chimes", "Late Endgame Falling Thunder + Ailiths (Budget)"])
    p = read_bundle(z)
    assert p.version == "0.5.5" and suggest_family(p.title) == "Giga Bonk Martial Artist"
    name_plan(p, "낙뢰 몽크")
    assert p.names == ["낙뢰 몽크 01. 액트 1", "낙뢰 몽크 02. 액트 2", "낙뢰 몽크 03. 액트 4", "낙뢰 몽크 04. 막간",
                       "낙뢰 몽크 05. 엔드 초기", "낙뢰 몽크 06. 엔드 중기 (CI)", "낙뢰 몽크 07. 엔드 후기",
                       "낙뢰 몽크 08. 엔드 최상급"]
    folder = tmp_path / "BuildPlanner"
    folder.mkdir()
    written, moved = apply_import(p, folder, "t1")
    assert len(written) == 8 and not moved
    assert json.loads(written[0].read_text(encoding="utf-8"))["name"] == "낙뢰 몽크 01. 액트 1"
    assert load_meta(folder)["낙뢰 몽크"]["version"] == "0.5.5"
    files = families(scan(folder))["낙뢰 몽크"]
    assert {f.version for f in files} == {"0.5.5"}
    assert pick_stage(files, "액트 4", 45).name == "낙뢰 몽크 03. 액트 4"
    assert pick_stage(files, "막간 2", 55).name == "낙뢰 몽크 04. 막간"
    assert pick_stage(files, "엔드게임", 70).name == "낙뢰 몽크 05. 엔드 초기"


def test_import_append_and_replace_keeps_old_files(tmp_path):
    from poe2_overlay.builds import apply_import, name_plan, next_number, read_bundle
    folder = tmp_path / "BuildPlanner"
    folder.mkdir()
    lv = _zip(tmp_path / "[0.5.5] Twister Huntress Levelling.zip", "[0.5.5] Twister Huntress Levelling",
              ["Level 1-14 (Act 1)", "Level 15-28 (Act 2)", "Level 29-58+ (Act 3+)"])
    eg = _zip(tmp_path / "[0.5.5] Spirit Walker Twisters.zip", "[0.5.5] Spirit Walker Twisters",
              ["Crit Swap", "Early Endgame", "Taming Non-Crit"])
    apply_import(name_plan(read_bundle(lv), "트위스터"), folder, "t1")
    assert next_number(folder, "트위스터") == 4
    p = name_plan(read_bundle(eg), "트위스터", 4)
    assert p.names == ["트위스터 04. 엔드 초기", "트위스터 05. 엔드 비치명", "트위스터 06. 엔드 치명"]
    apply_import(p, folder, "t2", append=True)
    files = families(scan(folder))["트위스터"]
    assert len(files) == 6
    assert pick_stage(files, "액트 3", 62).name == "트위스터 03. Lv 29-58+"  # 58+ 는 끝까지
    assert pick_stage(files, "엔드게임", 70).name == "트위스터 04. 엔드 초기"
    # 바꾸기: 옛 파일은 지우지 않고 옆 백업 폴더로
    written, moved = apply_import(name_plan(read_bundle(lv), "트위스터"), folder, "t3")
    assert len(moved) == 6 and all(m.exists() for m in moved)
    assert moved[0].parent == tmp_path / "BuildPlanner 새기다 백업" / "t3"
    assert len(families(scan(folder))["트위스터"]) == 3


def test_import_english_labels_still_pick_stages(tmp_path):
    from poe2_overlay.builds import apply_import, name_plan, read_bundle
    z = _zip(tmp_path / "[0.5.5] Plants Oracle League Starter (Level 1 to Endgame).zip",
             "[0.5.5] Plants Oracle League Starter (Level 1 to Endgame)",
             ["ACT 1", "ACT 4", "Interludes", "Endgame", "Expensive Uber Endgame"])
    p = name_plan(read_bundle(z), "Plants", lang="en")
    assert p.names == ["Plants 01. Act 1", "Plants 02. Act 4", "Plants 03. Interludes", "Plants 04. Endgame",
                       "Plants 05. Uber Endgame"]
    folder = tmp_path / "BuildPlanner"
    folder.mkdir()
    apply_import(p, folder, "t")
    files = families(scan(folder))["Plants"]
    assert pick_stage(files, "액트 4", 45).name == "Plants 02. Act 4"
    assert pick_stage(files, "막간 1", 55).name == "Plants 03. Interludes"
    assert pick_stage(files, "엔드게임", 70).name == "Plants 04. Endgame"


def test_patch_version_and_outdated_builds():
    from poe2_overlay.builds import outdated, patch_version
    line = "2026/11/20 10:00:00 1 a [INFO Client 1] Web root: https://patch.poe2.kakaogames.com/production/patch/0.5.5.4.2/"
    assert patch_version(line) == "0.5.5"
    assert patch_version("Web root: https://x/patch/4.5.4.11/") == "0.5.4"  # 0.5.5 전 표기 (앞자리 4)
    assert patch_version("Web root: https://x/patch/1.0.0.3/") == "1.0.0"
    assert patch_version("Queue file to download: x") == ""
    assert outdated("0.5.5", "1.0.0") and not outdated("0.5", "0.5.5") and not outdated("0.5.5", "")


def test_1_0_mobalytics_files():
    # 2026-12-12 Mobalytics 1.0 빌드: Fubgun "lvl  6-14"(두 칸), Ronarray 는 전직을 'master-at-arms' 로
    from poe2_overlay.builds import game_ascendancy, stage_label
    assert stage_label("lvl  6-14") == ((0, 6, 1), "Lv 6-14")
    assert stage_label("Level 52-65 (Act 5, 6)")[1] == "Lv 52-65"

    assert game_ascendancy("master-at-arms") == "Duelist1" and game_ascendancy("Shadow2") == "Shadow2"
    assert game_ascendancy("infiltrator") == "Shadow2" and game_ascendancy("unknown-thing") == "unknown-thing"


def test_patch_note_gem_names_fill_new_skills_only():
    from pathlib import Path
    from poe2_overlay.builds import GemNames
    g = Path(__file__).resolve().parent.parent / "guides"
    gn = GemNames.load(None, g / "gem_names_ko.json", g / "gem_names_trade.json", g / "gem_ids_pob.json", g / "gem_names_game.json")
    assert gn("Metadata/Items/Gems/SkillGemCobraLash") == "코브라 채찍"
    assert gn("Metadata/Items/Gems/SkillGemShroud") == "연막"  # 게임 데이터 (2026-12-12 Content.ggpk)
    assert gn("Metadata/Items/Gems/SkillGemSummonBeast") != "반려수: {0}"  # 틀 이름은 쓰지 않음


def test_stage_label_korean_site_names():
    # Mobalytics 를 한국어로 보고 받은 1.0 파일 (2026-12-14): 40바이트에서 잘려 깨진 글자가 붙는다
    from poe2_overlay.builds import stage_label
    assert stage_label("1장 - 1.0 방패 벽 + 불의 화신 \ufffd\ufffd") == ((0, 1, 0), "액트 1")
    assert stage_label("4장 - 엔드게임")[1] == "액트 4 이후"
    assert stage_label("초반 엔드게임")[1] == "엔드 초기"
    assert stage_label("맵핑 시작 (1~5티어, SSF 친화적)")[1] == "엔드 초기"
    assert stage_label("엔드게임 (로우 라이프)")[1] == "엔드 로우라이프"
    assert stage_label("스릴스틸 버전 - 1.0 방패 벽 + \ufffd")[1] == "스릴스틸 버전"
    assert stage_label("1장")[0] < stage_label("초반 엔드게임")[0]


def test_maxroll_link_to_stages(tmp_path):
    """Maxroll 플래너 JSON (붙여넣은 링크 하나): 프로필 레벨부터 다음 프로필 전까지, 같은 레벨은 뒤엣것만."""
    import json as _json
    from poe2_overlay.builds import apply_import, load_build, maxroll_id, name_plan, pick_stage, read_maxroll

    def prof(lv, gems):
        return {"name": f"v{lv}", "level": lv, "skills": {"step": 0, "steps": [{"skills": [{"gems": [{"id": g} for g in grp]} for grp in gems]}]},
                "passives": {"active": 0, "variants": [{"history": [3251, {"id": 3041, "set": 2}, 99999999]}]}}
    data = {"profiles": [{"name": "empty", "level": 100, "skills": {"steps": [{"skills": []}]}},
                         prof(36, [["Metadata/Items/Gems/SkillGemEviscerate", "Metadata/Items/Gems/SupportGemBrutality"]]),
                         prof(15, [["Metadata/Items/Gem/SkillGemParry"]]),
                         prof(95, [["Metadata/Items/Gems/SkillGemSandblast"]]),
                         prof(95, [["Metadata/Items/Gems/SkillGemEngage"]])]}
    doc = {"name": "X Master at Arms", "class": "Duelist1", "data": _json.dumps(data),
           "metadata": _json.dumps({"author": {"contentCreator": "someone"}})}
    assert maxroll_id("https://maxroll.gg/poe2/planner/e8bz1g07#2") == "e8bz1g07" and maxroll_id("https://x.y/") == ""
    p = read_maxroll(doc, "https://maxroll.gg/poe2/planner/abc", {"3251": "attributes1", "3041": "attributes2"})
    # 패시브: 숫자 → 이름, 무기 세트 노드는 weapon_set, 모르는 번호는 뺀다
    assert p.items[0].data["passives"] == [{"id": "attributes1"}, {"id": "attributes2", "weapon_set": 2}]
    assert read_maxroll(doc).items[0].data["passives"] == []  # 표가 없으면 젬만
    assert [i.variant for i in p.items] == ["Lv 1-35", "Lv 36-94", "Lv 95+"]
    assert p.items[1].data["skills"][0] == {"id": "Metadata/Items/Gems/SkillGemEviscerate",
                                             "support_skills": [{"id": "Metadata/Items/Gems/SupportGemBrutality"}]}
    assert p.items[2].data["skills"][0]["id"].endswith("Engage")  # 같은 레벨은 뒤엣것
    assert p.items[0].data["ascendancy"] == "Duelist1" and p.items[0].data["author"] == "someone"
    name_plan(p, "테스트 듀얼")
    written, _ = apply_import(p, tmp_path, "now")
    files = [b for w in written if (b := load_build(w))]
    assert [b.name for b in files] == ["테스트 듀얼 01. Lv 1-35", "테스트 듀얼 02. Lv 36-94", "테스트 듀얼 03. Lv 95+"]
    assert pick_stage(files, "액트 3", 40).name.endswith("Lv 36-94")


def test_maxroll_leveling_guide_stages():
    """레벨링 공략 플래너 (2026-12-29 Shield Wall Smith): level 은 모두 100, 시작 레벨은 minLevel·단계 이름에. 되돌리기 기록."""
    from poe2_overlay.builds import read_maxroll

    def prof(lo, steps, variants, active=0):
        return {"level": 100, "buildMetadata": {"minLevel": lo},
                "skills": {"step": len(steps) - 1, "steps": [
                    {"name": n, "skills": [{"gems": [{"id": "Metadata/Items/Gems/SkillGem" + g}]}]} for n, g in steps]},
                "passives": {"active": active, "variants": [{"name": n, "history": h} for n, h in variants]}}
    data = {"profiles": [
        prof(0, [("Level 1-13", "MaceStrike"), ("Level 14+", "PerfectStrike")], [("Act 1", [1])]),
        prof(14, [("Level 16-21", "Boneshatter"), ("Level 22+", "ShieldWall")],
             [("Level 21 - Maces", [1, 2]), ("Level 22 - Shield Wall", [1, 2, {"id": 3, "set": 1}, {"remove": [2, 3]},
                                                                      {"add": [4, {"id": 5, "set": 2}]}])]),
        prof(67, [("Boss", "Sunder"), ("Clear", "ShieldCharge")], [("End", [1])])]}
    items = read_maxroll({"name": "X", "class": "Warrior3", "data": data}, "", {str(i): f"n{i}" for i in range(1, 6)}).items
    assert [(i.variant, i.data["skills"][0]["id"].split("SkillGem")[1]) for i in items] == [
        ("Lv 1-13", "MaceStrike"), ("Lv 14-21", "Boneshatter"), ("Lv 22-66", "ShieldWall"),  # 액트 1 의 14+ 는 액트 2 와 겹침
        ("Lv 67+", "ShieldCharge")]  # 레벨이 아닌 단계 이름은 제작자가 골라 둔 것 하나
    assert items[1].data["passives"] == [{"id": "n1"}, {"id": "n2"}]
    assert items[2].data["passives"] == [{"id": "n1"}, {"id": "n4"}, {"id": "n5", "weapon_set": 2}]


def test_passive_id_table_shipped():
    from pathlib import Path
    from poe2_overlay.builds import load_passive_ids
    ids = load_passive_ids(Path(__file__).parent.parent / "guides" / "passive_ids.json")
    assert len(ids) > 5000 and ids.get("3251") == "attributes1"


def test_asc_plan_styles_and_attributes(tmp_path):
    """🎓 전직 계획: 스타일 안 선택 노드는 '스타일 › 노드', 찍은 노드 표시. 💪 Maxroll 능력치 선택 수."""
    from pathlib import Path
    from poe2_overlay.builds import BuildFile, asc_plan, load_passive_names, maxroll_attributes
    names = load_passive_names(Path(__file__).parent.parent / "guides" / "passive_names.json")
    b = BuildFile(tmp_path / "x.build", "x", "Duelist1", "", "x", [],
                  asc_nodes=["AscendancyDuelist1StyleSelection3", "AscendancyDuelist1Style3Choice1Notable1",
                             "AscendancyDuelist1Style1Choice1Notable2"])
    got = asc_plan(b, ["AscendancyDuelist1StyleSelection3"], names, "ko")
    assert got == [("전투의 전통", True), ("전투의 전통 › 바알 유물", False), ("무기 숙련: 파탄", False)]
    assert asc_plan(b, [], names, "en")[1][0] == "Traditions of Combat › Vaal Artefacts"
    p = {"passives": {"active": 0, "variants": [{"history": [1, 2, {"id": 3, "set": 1}],
                                                  "attributes": {"1": 0, "2": 1, "3": 0, "9": 2}}]}}
    assert maxroll_attributes(p) == {"str": 2, "dex": 1}  # 안 찍은 9번은 뺀다


def test_weapon_set_labels(tmp_path):
    """무기 세트 전용 전직 노드의 번호, 스킬별 무기 세트 (지금 구간에 있는 젬만)."""
    import json as _json
    from pathlib import Path
    from poe2_overlay.builds import asc_plan, load_build, load_passive_names, plan, skill_sets
    names = load_passive_names(Path(__file__).parent.parent / "guides" / "passive_names.json")
    ruin, g = "AscendancyDuelist1Style1Choice1Notable2", "Metadata/Items/Gems/SkillGem"
    p = tmp_path / "x 01. 엔드.build"
    p.write_text(_json.dumps({"name": "x 01. 엔드", "ascendancy": "Duelist1", "skills": [{"id": g + "Eviscerate"}, {"id": g + "Engage"}],
                              "passives": [{"id": ruin, "weapon_set": 1}, {"id": ruin, "weapon_set": 3},
                                           {"id": "AscendancyDuelist1StyleSelection3"}, {"id": "melee57", "weapon_set": 2}]}), encoding="utf-8")
    b = load_build(p)
    assert b.asc_sets == {ruin: [1, 3]}
    assert [n for n, _ in asc_plan(b, [], names, "ko")] == ["무기 숙련: 파탄 (1·3번 세트)", "전투의 전통"]
    assert asc_plan(b, [], names, "en")[0][0].endswith("(set 1·3)")
    now, rows = plan(b, 60).now, {"SkillGemEngage": 3, "SkillGemRendingDash": 1, "SkillGemEviscerate": 2}
    assert skill_sets({"*": rows}, b.name, now) == [(g + "Engage", 3), (g + "Eviscerate", 2)]
    assert skill_sets({b.name: {"SkillGemEviscerate": 1}, "*": rows}, b.name, now) == [(g + "Eviscerate", 1)]
    assert skill_sets(None, b.name, now) == []


def test_asc_order_by_stage_and_start_node(tmp_path):
    """🎓 순서는 앞 구간에 먼저 나온 노드부터, 되돌린 노드는 빼고. 시작 노드는 계획에 넣지 않는다."""
    from poe2_overlay.builds import BuildFile, _asc_nodes, asc_order
    mk = lambda n, nodes: BuildFile(tmp_path / n, n, "Duelist1", "", "x", [], asc_nodes=nodes)
    s = [mk("x 10. c", ["S2", "Sel", "S3", "Three"]), mk("x 01. a", []), mk("x 02. b", ["S3", "Three", "Old"])]
    assert asc_order(s[0], s) == ["S3", "Three", "S2", "Sel"]
    assert asc_order(s[2], s) == ["S3", "Three", "Old"]
    d = {"passives": [{"id": "AscendancyDuelist1Start"}, {"id": "AscendancyDuelist1StyleSelection1"}, {"id": "spells18"}]}
    assert _asc_nodes(d) == ["AscendancyDuelist1StyleSelection1"]


def test_asc_card_only_claims_next_when_ordered():
    from poe2_overlay.ui import _asc_html
    asc = [("A", True), ("B", False), ("C", False)]
    assert "▶" in "".join(_asc_html(asc, {}, True))
    plain = "".join(_asc_html(asc, {}, False))
    assert "▶" not in plain and "B · C" in plain


def test_unique_item_gem_registered_as_craftable_gem(tmp_path):
    """고유 아이템용 전령은 미가공 젬 추천에 안 뜬다 → 등록할 때 일반 젬으로 (보조 젬은 그대로)."""
    import json as _json
    from poe2_overlay.builds import ImportItem, ImportPlan, apply_import, craftable_skills
    g = "Metadata/Items/Gems/"
    sup = [{"id": g + "SupportGemHerbalism"}]
    src = {"name": "x", "skills": [{"id": g + "UniqueSkillGemHeraldOfAsh", "support_skills": sup}, {"id": g + "SkillGemBoneshatter"}]}
    plan = ImportPlan("t", "", [ImportItem(src, "Lv 1+", "Lv 1+", (0, 0))])
    plan.family, plan.items[0].name = "t", "t 01. Lv 1+"
    written, _ = apply_import(plan, tmp_path, "now")
    assert _json.loads(written[0].read_text(encoding="utf-8"))["skills"] == [
        {"id": g + "SkillGemHeraldOfAsh", "support_skills": sup}, {"id": g + "SkillGemBoneshatter"}]
    both = [{"id": g + "UniqueSkillGemHeraldOfAsh"}, {"id": g + "SkillGemHeraldOfAsh"}]
    assert craftable_skills(both) == both  # 둘 다 있으면 그대로
    only = [{"id": g + "UniqueSkillGemWitheringPresence2"}]
    assert craftable_skills(only) == only  # 일반 판이 없는 젬
