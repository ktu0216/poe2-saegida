import html

from poe2_overlay.ui import directions


def _marked(text: str) -> list[str]:
    out = directions(html.escape(text))
    return [part.split("</b>")[0].split(">", 1)[1] for part in out.split("<b ")[1:]]


def test_korean_direction_words_are_highlighted_but_not_inside_other_words():
    assert _marked("보통 아래/왼쪽, 출구는 입구 반대편 벽") == ["아래/왼쪽"]
    assert _marked("오른쪽 위 구석, 3시 방향") == ["오른쪽 위", "3시 방향"]
    assert _marked("위치는 주위 범위가 위험") == []  # 위치·주위·위험은 방향이 아니다


def test_english_direction_words_skip_idioms():
    assert _marked("Usually down/left, Una's Lute at 9 o'clock") == ["down/left", "9 o&#x27;clock"]
    assert _marked("a bridge right away; doors show up close; pick up the ring") == []
    assert _marked("top-right then bottom left") == ["top-right", "bottom left"]
