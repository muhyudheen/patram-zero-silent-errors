import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import evaluate2
from evaluate import read_lines, vote
from label_check import prompt_labels
from pipeline2 import load_settings2, read_answers2, read_document2
from schemas import prompt_json, prompt_list


def test_the_demo_decides_exactly_like_the_evaluation():
    settings = load_settings2()
    second, checks = (read_lines(ROOT / "data" / n) for n in ("patram_second_look.jsonl", "patram_label_check.jsonl"))
    final = evaluate2.our_pages()[1]
    want = {(r["image"], r["key"]): d[0] for r, d in zip(final, vote(settings[1], final, "both"))}
    got = {(n, r["key"]): r["decision"] for n, kind in {r["image"]: r["type"] for r in final}.items()
           for r in read_answers2(kind, {**second[n], "check": checks[n]["check"]}, settings[1])}
    assert all(got[k] == d for k, d in want.items()) and len(want) == 1710


def test_one_page_from_start_to_end():
    def ask(image, prompt, limit):
        text = ('{"company": "ABC", "date": "01/02/2020", "address": "12 Road", "total": "45.10"}' if prompt == prompt_json("receipt")
                else "1. 45.10\n2. 12 Road\n3. 01/02/2020\n4. ABC" if prompt == prompt_list("receipt")
                else "1 | NONE\n2 | Date\n3 | NONE\n4 | Total" if prompt == prompt_labels("receipt")
                else "1 | Date\n4 | Total" if "Find each of these" in prompt else "4 | OK | 45.10 | BOTTOM" if "proofreader" in prompt else "BLANK")
        return {"answer": text, "tokens": list(text), "p1": [0.999] * len(text)}
    rows, answers = read_document2(Image.new("RGB", (900, 1200)), "receipt", ask)
    assert {r["key"]: r["decision"] for r in rows}["total"] == "accept" and set(answers) >= {"json", "list", "inspect", "zoom", "check"}
    json.dumps(answers)
