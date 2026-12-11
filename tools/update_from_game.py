"""게임 설치 폴더의 Content.ggpk 에서 꺼낸 표(tools/ggpk_export.mjs 결과) → guides/ 데이터.

    node tools/ggpk_export.mjs "C:/Daum Games/Path of Exile2/Content.ggpk" <출력 폴더>   (게임을 끈 상태에서, 읽기 전용)
    python tools/update_from_game.py <출력 폴더>/tables

지금은 젬 이름(게임 내부 ID → 영어·한국어 표시 이름)만. 게임 원본 파일은 저장소에 넣지 않는다.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def rows(tables: Path, lang: str, name: str) -> list[dict]:
    return json.loads((tables / lang / f"{name}.json").read_text(encoding="utf-8"))


def main(tables: Path) -> None:
    en = {r["Id"]: r["Name"] for r in rows(tables, "English", "BaseItemTypes")}
    ko = {r["Id"]: r["Name"] for r in rows(tables, "Korean", "BaseItemTypes")}
    ids = {}
    for i, name in sorted(en.items()):
        if not i.startswith("Metadata/Items/Gem") or not name or "[DNT" in name:
            continue
        last = i.rsplit("/", 1)[-1]
        if ko.get(i) and ko[i] != name or last not in ids:
            ids[last] = {"en": name, "ko": ko.get(i) or name}
    out = ROOT / "guides" / "gem_names_game.json"
    out.write_text(json.dumps({"_comment": "게임 데이터(Content.ggpk BaseItemTypes)의 젬 이름. tools/update_from_game.py 로 만든다.",
                               "ids": ids}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"{out.name}: {len(ids)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
