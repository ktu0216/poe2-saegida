"""캠페인 영구 보상 체크리스트. 캐릭터가 로그에서 받은 보상 문구로 자동 체크한다."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class Slot:
    act: str
    zone: str
    source: str
    options: tuple[tuple[str, ...], ...]
    short: str = ""  # 패널 한 줄용 짧은 이름 (택1 보상의 긴 문구 대신)
    tip: str = ""  # 택1 추천 (빌드 무관 기본값)
    match: str = ""  # 이 말이 들어간 단계에만 🎁 표시 (마을처럼 같은 지역 단계가 여럿일 때)

    def on(self, zone: str, text: str) -> bool:
        return zone == self.zone and (not self.match or self.match in text)

    @property
    def label(self) -> str:
        from .i18n import t
        return t(" 또는 ").join(", ".join(o) for o in self.options)

    @property
    def brief(self) -> str:
        return self.short or self.label


@dataclass
class SlotState:
    slot: Slot
    got: list[str]  # 이 칸에 배정된 실제 받은 문구

    @property
    def done(self) -> bool:
        return bool(self.got)


@dataclass(frozen=True)
class PassiveSource:
    """퀘스트 패시브(+2)를 주는 곳. match 가 있으면 그 말이 들어간 단계에만 표시한다."""
    zone: str
    match: str
    label: str

    def on(self, zone: str, text: str) -> bool:
        return zone == self.zone and (not self.match or self.match in text)


def load_passive_sources(path: Path) -> list[PassiveSource]:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [PassiveSource(s["zone"].lower(), s.get("match", ""), s["label"]) for s in d.get("sources", [])]


def _norm(text: str) -> str:
    """보상 문구 비교용: 대소문자·"Global"·띄어쓰기 차이는 무시 (영어 클라이언트 문구가 조금 달라도 맞게)."""
    t = text.lower().replace("global ", "")
    return " ".join(t.split())


class RewardTable:
    def __init__(self, slots: list[Slot], quest_passive_total: int):
        self.slots = slots
        self.quest_passive_total = quest_passive_total
        self.alias: dict[str, str] = {}  # 게임(로그) 언어 문구 → 화면 언어 문구

    @staticmethod
    def _slots(path: Path) -> tuple[list[Slot], int]:
        d = json.loads(path.read_text(encoding="utf-8"))
        slots = [Slot(s["act"], s["zone"].lower(), s["source"],
                      tuple(tuple(o) for o in s["options"]), s.get("short", ""), s.get("tip", ""), s.get("match", ""))
                 for s in d["slots"]]
        return slots, int(d.get("quest_passive_total", 0))

    @classmethod
    def load(cls, path: Path, *other_langs: Path) -> "RewardTable":
        """path = 화면 언어 표. other_langs = 다른 언어 표들: 로그에 다른 언어로 찍힌 보상도 화면 언어 문구로 바꿔 맞춘다
        (게임 언어를 중간에 바꾸면 기록에 한국어·영어가 섞인다). 표들은 칸·선택지 순서가 같다."""
        table = cls(*cls._slots(path))
        for other_path in other_langs:
            if other_path == path or not other_path.is_file():
                continue
            other, _ = cls._slots(other_path)
            for a, b in zip(other, table.slots):
                if a.zone != b.zone:
                    continue
                for oa, ob in zip(a.options, b.options):
                    for xa, xb in zip(oa, ob):
                        table.alias[_norm(xa)] = xb
        return table

    def without_interludes(self, passive_sources: list["PassiveSource"]) -> "RewardTable":
        """1.0: 막간 보상 칸을 빼고, 막간 퀘스트 패시브(+2)만큼 전체 개수를 줄인다."""
        from .guide import is_interlude
        gone = sum(1 for p in passive_sources if is_interlude(p.zone))
        table = RewardTable([s for s in self.slots if not s.act.startswith("막간")],
                            max(0, self.quest_passive_total - 2 * gone))
        table.alias = self.alias
        return table

    def evaluate(self, received: list[str]) -> list[SlotState]:
        """받은 순서대로 아직 비어 있는 칸 중 문구가 맞는 첫 칸에 배정한다.
        같은 보상이 두 번 나오는 경우(정신력 +30)는 앞 칸부터 채워진다.
        여러 줄짜리 선택지(저항 3종)는 같은 칸에 이어서 모은다."""
        states = [SlotState(s, []) for s in self.slots]
        opts = {id(st): [[_norm(x) for x in o] for o in st.slot.options] for st in states}
        for text in received:
            text = self.alias.get(_norm(text), text)
            n = _norm(text)
            target = None
            for st in states:  # 이미 시작된 여러 줄 선택지를 먼저 채운다
                if st.got and any(n in o and _norm(st.got[0]) in o and text not in st.got
                                  for o in opts[id(st)]):
                    target = st
                    break
            if target is None:
                target = next((st for st in states if not st.got
                               and any(n in o for o in opts[id(st)])), None)
            if target is not None:
                target.got.append(text)
        return states
