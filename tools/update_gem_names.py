"""거래소 공개 데이터로 젬 영어→한국어 이름표(guides/gem_names_trade.json)를 만든다.

해외 거래소(영어)와 카카오 거래소(한국어)의 /api/trade2/data/items 는 같은 순서로 같은 목록을 준다.
패치 직후에는 한쪽에만 있는 젬이 있어 개수가 다를 수 있다(1.0: en 903 / ko 902) → 이미 아는 이름 쌍을
기준점으로 맞추고, 기준점 사이 새 이름은 개수가 같을 때만 짝짓는다. 예전 이름도 남긴다(옛 빌드용).
새 리그·패치로 젬이 바뀌면 다시 실행: .venv\\Scripts\\python.exe tools\\update_gem_names.py
"""
import json
import sys
import urllib.request
from pathlib import Path

URLS = {
    "en": "https://www.pathofexile.com/api/trade2/data/items",
    "ko": "https://poe.kakaogames.com/api/trade2/data/items",
}
UA = "poe2-saegida/0.1 (personal leveling overlay)"
OUT = Path(__file__).resolve().parent.parent / "guides" / "gem_names_trade.json"
CHECK = {"Explosive Grenade": "폭발 유탄", "Deliberation": "신중"}  # 순서가 맞는지 확인용


def gems(lang: str) -> list[str]:
    req = urllib.request.Request(URLS[lang], headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8"))
    cat = next(c for c in data["result"] if c["id"] == "gem")
    return [e["type"] for e in cat["entries"]]


def align(en: list[str], ko: list[str], known: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """같은 순서의 두 목록을 짝짓는다. known(예전 표)의 쌍이 두 목록에 다 있으면 기준점.
    기준점 사이 구간의 개수가 같으면 차례로 짝짓고, 다르면 그 구간 영어 이름은 남긴다(못 짝지음)."""
    if len(en) == len(ko):
        return dict(zip(en, ko)), []
    ko_pos = {k: i for i, k in enumerate(ko)}
    anchors, last = [], -1
    for i, e in enumerate(en):
        j = ko_pos.get(known.get(e, ""), -1)
        if j > last:  # 순서가 뒤집힌 기준점은 버린다
            anchors.append((i, j))
            last = j
    table, left = {}, []
    prev = (-1, -1)
    for i, j in anchors + [(len(en), len(ko))]:
        ge, gk = en[prev[0] + 1:i], ko[prev[1] + 1:j]
        if len(ge) == len(gk):
            table.update(zip(ge, gk))
        else:
            left += ge
        if i < len(en):
            table[en[i]] = ko[j]
        prev = (i, j)
    return table, left


def main() -> int:
    en, ko = gems("en"), gems("ko")
    old = json.loads(OUT.read_text(encoding="utf-8"))["names"] if OUT.exists() else {}
    table, left = align(en, ko, old)
    if left:
        print(f"짝을 못 찾은 영어 이름 {len(left)}개 (en={len(en)} ko={len(ko)}):", ", ".join(left))
    table = {**old, **table}  # 패치로 바뀐 예전 이름도 남긴다 (예전 빌드 파일이 쓴다)
    bad = {k: table.get(k) for k, v in CHECK.items() if table.get(k) != v}
    if bad:
        print("순서가 맞지 않습니다:", bad)
        return 1
    OUT.write_text(json.dumps({"_comment": "거래소 공개 데이터(영어/카카오)로 생성 — tools/update_gem_names.py",
                               "names": table}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(table)}개 → {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
