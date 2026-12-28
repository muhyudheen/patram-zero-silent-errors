import json
import sys
from pathlib import Path
import numpy as np
import pytest
ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import evaluate
from voting import FEATURES, Voter, candidates, inspect_confidences


def fake(text, low=None):
    p = [0.99] * len(text)
    if low:
        i = text.index(low)
        p[i:i + len(low)] = [0.1] * len(low)
    return {"answer": text, "tokens": list(text), "p1": p}


FIRST = {"json": fake('{"company": "ABC", "date": "01/02/2020", "address": "12 Road", "total": "45.10"}'),
         "list": fake("1. 45.10\n2. 12 Road\n3. 01/02/2020\n4. ABD")}
SECOND = {"style": "lines", "inspect": fake("1 | OK | ABC | TOP\n2 | BLANK | - | TOP\n3 | OK | 12 Road | TOP\n4 | OK | 45.10 | BOTTOM", low="45.10"),
          "zoom": {"total": [{**fake("NOT HERE"), "part": "TOP"}, {**fake("46.10"), "part": "BOTTOM"}]}}


def test_every_different_value_is_a_candidate():
    c = candidates("receipt", FIRST, SECOND)
    assert [(r["raw"], r["said_by"]) for r in c["company"]] == [("ABC", "json+inspect"), ("ABD", "list")]
    assert [(r["value"], r["said_by"]) for r in c["total"]] == [(45.1, "json+list+inspect"), (46.1, "zoom")]
    total = c["total"][0]
    assert total["zoom_same"] == 0 and total["zoom_sure_other"] > 3 and total["inspect_sure_same"] < 0 < total["json_sure_same"]
    assert c["date"][0]["inspect_nothing"] == 1 and c["date"][0]["zoom_nothing"] == 0  # zoom was not asked, which is not a "no"
    assert inspect_confidences("receipt", SECOND["inspect"])["company"] == 0.99


def test_unusable_answers_do_not_crash():
    for text in ("", "Sorry", "{", "0" * 400, "1 | OK\n2 |"):
        c = candidates("receipt", {"json": fake(text), "list": fake(text)}, {"style": "lines", "inspect": fake(text), "zoom": {"total": [fake(text)]}})
        assert all(np.isfinite([r[f] for f in FEATURES]).all() for options in c.values() for r in options)


def test_voter_keeps_the_best_value_and_decides():
    weights = [1.0 if f == "json_same" else 0.0 for f in FEATURES]
    v = Voter([0] * len(FEATURES), [1] * len(FEATURES), weights, 2, accept_at=0.9)
    record, p = v.best(candidates("receipt", FIRST, SECOND)["total"])
    assert record["value"] == 45.1 and v.decide(record, p) == "accept" and v.decide(record, 0.7) == "review"
    assert v.decide(record, 0.2) == "abstain" and v.decide(*v.best([])) == "abstain"
    assert v.decide({"key": "total_amount", "check_failed": 1}, 0.99) == "review"


@pytest.mark.skipif(not (ROOT / "data/patram_second_look.jsonl").exists(), reason="no saved answers")
def test_the_final_test_cannot_influence_the_checker():
    rows = evaluate.load()
    practice, final = ([r for r in rows if r["part"] == p] for p in ("practice", "final"))
    assert not {r["doc"] for r in practice} & {r["doc"] for r in final}
    assert not {r["type"] for r in practice} & set(evaluate.UNSEEN) and {r["type"] for r in final} >= set(evaluate.UNSEEN)
    saved = json.loads((ROOT / "src/voter_settings.json").read_text())
    assert evaluate.fit_voter(practice, "both", 0.01).settings() == saved  # fitted without the final pages being passed in at all
    assert not set(FEATURES) & {"truth", "result", "level", "damage", "special", "part"}
