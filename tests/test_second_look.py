import json
import sys
from pathlib import Path
import pytest
from PIL import Image
sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from schemas import SCHEMAS, fields
from second_look import is_not_here, needs_zoom, parse_inspect, parts_to_try, prompt_inspect, prompt_zoom, zoom


@pytest.mark.parametrize("kind", list(SCHEMAS))
def test_inspection_round_trip(kind):
    want = {k: (("OK", "CROSSED", "UNCLEAR")[i % 3], f"value, {i} | x", ("TOP", "MIDDLE", "BOTTOM")[i % 3]) for i, k in enumerate(fields(kind))}
    lines = "\n".join(f"{i} | {s} | {t} | {p}" for i, (s, t, p) in enumerate(want.values(), 1))
    assert parse_inspect(kind, "lines", lines) == want
    assert parse_inspect(kind, "lines", lines.replace(" | ", "|", 1)) == want
    data = json.dumps({str(i): v for i, v in enumerate(want.values(), 1)})
    assert parse_inspect(kind, "json", f"```json\n{data}\n```") == want
    assert parse_inspect(kind, "json", data[:-1]) == want  # cut off before the last bracket
    for style in ("lines", "json"):
        assert all(d in prompt_inspect(kind, style) for _, d in fields(kind).values())


def test_messy_inspections():
    p = lambda style, text: parse_inspect("receipt", style, text)
    assert p("lines", "1. BLANK | - | TOP\n2 | ok | 01/02/2020 | top\n3 | MAYBE | x | TOP") == {"company": ("BLANK", "-", "TOP"), "date": ("OK", "01/02/2020", "TOP")}
    assert p("lines", "| 4 | OK | 45.10 |") == {"total": ("OK", "45.10", None)}
    for text in ("", "Sorry", "{", "[1, 2]", '{"1": "OK"}', "0" * 500):
        assert p("lines", text) == p("json", text) == {}


def test_when_to_zoom():
    rec = lambda v: {"key": "total", "value": v}
    ok = ("OK", "RM 45.10", "TOP")
    z = lambda v, p, seen: needs_zoom("receipt", rec(v), p, seen)
    assert z(45.1, 0.5, ok) and not z(45.1, 0.99, ok) and not z(45.1, 0.01, ok) and not z(45.1, 0.99, None)
    assert z(45.1, 0.99, ("OK", "46.10", "TOP")) and z(45.1, 0.99, ("BLANK", "-", "TOP")) and z(45.1, 0.99, ("CROSSED", "45.10", "TOP"))
    assert z(None, 0.5, ok) and not z(None, 0.5, ("BLANK", "-", "TOP")) and not z(None, 0.5, None)


def test_zoom_shows_the_right_half_larger():
    page = Image.new("RGB", (1240, 1754), "white")
    page.paste("red", (0, 1500, 1240, 1754))
    red = lambda part: (255, 0, 0) in {c for _, c in zoom(page, part).getcolors(99999)}
    assert red("BOTTOM") and not red("TOP") and not red("MIDDLE")
    assert zoom(page, "TOP").width > 1.9 * 1240 and max(zoom(Image.new("RGB", (463, 894)), "TOP").size) <= 2400
    assert parts_to_try(None) == ["TOP", "BOTTOM"] and parts_to_try("BOTTOM")[0] == "BOTTOM"
    assert is_not_here("Not here.") and not is_not_here("Nothere Road") and "NOT HERE" in prompt_zoom("receipt", "total")
