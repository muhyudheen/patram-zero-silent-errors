import csv
import json
import sys
from pathlib import Path
import pytest
from PIL import Image
ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pipeline import custom_type, field_name, guess_kind, load_settings, read_document
from report import render
from schemas import fields, prompt_json, prompt_list
from second_look import prompt_inspect, prompt_zoom

SAVED = ROOT / "results/final_decisions.csv"
# After the real run we started treating Patram's "<illegible>" mark as "no answer". On these two pages the demo would
# therefore zoom in on a different field than the real run did, so their saved answers cannot be replayed.
CHANGED = {"doc101_moderate.jpg", "doc127_moderate.jpg"}


def replay(kind, saved, unused):
    """Stands in for Patram: gives back the answer it gave to this very question in the real run."""
    answers = {prompt_json(kind): [saved["json"]], prompt_list(kind): [saved["list"]], prompt_inspect(kind, "lines"): [saved["inspect"]]}
    answers |= {prompt_zoom(kind, k): list(tries) for k, tries in saved["zoom"].items()}
    unused.append(answers)
    return lambda image, prompt, limit: answers[prompt].pop(0)


@pytest.mark.skipif(not SAVED.exists(), reason="run evaluate.py first")
def test_the_demo_decides_exactly_like_the_evaluation():
    want = {(r["image"], r["field"]): (r["decision"], r["final_value"]) for r in csv.DictReader(SAVED.open(encoding="utf-8-sig"))}
    kinds = {r["image"]: r["type"] for r in csv.DictReader(SAVED.open(encoding="utf-8-sig"))}
    want = {k: v for k, v in want.items() if k[0] not in CHANGED}
    pages, compared, page, settings = 0, 0, Image.new("RGB", (300, 420), "white"), load_settings()
    for line in (ROOT / "data/patram_second_look.jsonl").read_text(encoding="utf-8").splitlines():
        saved, unused = json.loads(line), []
        if saved["image"] not in kinds or saved["image"] in CHANGED:
            continue
        rows, _ = read_document(page, kinds[saved["image"]], replay(kinds[saved["image"]], saved, unused), settings)
        assert not [q for q, left in unused[0].items() if left], saved["image"]  # it asked every question of the real run
        pages += 1
        for r in rows:
            if (saved["image"], r["key"]) in want:
                assert (r["decision"], r["value"] or "") == want[saved["image"], r["key"]], (saved["image"], r["key"])
                compared += 1
    assert pages == 178 and compared == len(want)


def test_fields_typed_by_the_user():
    kind = custom_type(" school  certificate ", ["Student name", "Date of birth", "Total marks", "Roll number", "", "Student name", "Remarks"])
    assert {k: v[0] for k, v in fields(kind).items()} == {"student_name": "name", "date_of_birth": "date", "total_marks": "number", "roll_number": "id", "remarks": "text"}
    assert "school certificate" in prompt_json(kind) and guess_kind("account number") == "id" and guess_kind("bill amount") == "number"
    with pytest.raises(ValueError):
        custom_type("x", ["", "  "])

    def ask(image, prompt, limit):
        text = ('{"student_name": "<b>Asha</b>", "date_of_birth": null, "total_marks": "450", "roll_number": "77", "remarks": "Good"}' if "JSON" in prompt
                else "1. Good\n2. 77\n3. 450\n4. UNREADABLE\n5. <b>Asha</b>" if "numbered list" in prompt
                else "1 | OK | <b>Asha</b> | TOP" if "proofreader" in prompt else "BLANK")
        return {"answer": text, "tokens": list(text), "p1": [0.999] * len(text)}
    rows, _ = read_document(Image.new("RGB", (4000, 3000)), kind, ask)
    assert [r["decision"] for r in rows if r["key"] == "date_of_birth"] == ["abstain"]
    html = render(rows, "x.jpg")
    assert "<b>Asha" not in html and "&lt;b&gt;Asha" in html  # text from a document is never treated as HTML


def test_names():
    assert field_name("store_gstin") == "Store GSTIN" and field_name("pin_code") == "PIN code" and field_name("cgst") == "CGST"
