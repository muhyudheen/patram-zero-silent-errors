import json
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import evaluate2
from pipeline import custom_type
from voting2 import FEATURES, amount, answer_lines, candidates2, receipt_sums, same_label

NAMES = ["subtotal amount", "tax amount", "service charge", "total amount", "cash amount paid", "change amount"]
say = lambda text: {"answer": text, "tokens": list(text), "p1": [0.999] * len(text)}


def test_labels():
    assert same_label("TOTAL (2 item)", "Total") and same_label("Tax 10%", "TAX") and not same_label("Sub Total", "Total")
    assert not same_label("", "Total") and not same_label("Invoice Number", "Invoice Details")


def test_answer_lines():
    assert answer_lines("1 | TOTAL\n2 | CASH; PAID", ["5", "9"]) == {0: ["TOTAL"], 1: ["CASH", "PAID"]}
    assert answer_lines("39,000 | SUBTOTAL\n39,000 | CASH", ["39,000"]) == {0: ["SUBTOTAL", "CASH"]}
    assert answer_lines("7 | TOTAL\nnonsense", ["1.000"]) == {}


def test_amounts_and_sums():
    assert amount("45.500") == amount("45,500") == 45500 and amount("50,000.00") == 50000 and amount("none") is None
    good = {"subtotal_amount": 20000.0, "tax_amount": 2000.0, "total_amount": 22000.0, "cash_amount_paid": 50000.0, "change_amount": 28000.0}
    assert set(receipt_sums(good).values()) == {True}
    assert receipt_sums({**good, "cash_amount_paid": 30000.0})["cash_amount_paid"] is False


def test_total_taken_as_subtotal_is_noticed():
    kind = custom_type("shop receipt", NAMES)
    a = {"json": say('{"subtotal_amount": "20.000", "total_amount": "20.000"}'), "list": say("3. 20.000\n6. 20.000"), "style": "lines", "inspect": say(""), "zoom": {}}
    check = {"labels": say("1 | NONE\n4 | TOTAL"), "asked": ["20.000"], "values": say("1 | TOTAL")}
    out = candidates2(kind, a, a, check)
    sub, total = out["subtotal_amount"][0], out["total_amount"][0]
    assert sub["label_missing"] == sub["label_of_other_field"] == sub["same_elsewhere"] == 1 and sub["label_match"] == 0
    assert total["label_match"] == total["label_names_field"] == 1 and total["label_of_other_field"] == 0
    assert set(FEATURES) <= set(sub)


def test_saved_settings_come_from_practice_pages_only():
    labels = evaluate2.read("cord_train_labels.json")
    practice = evaluate2.our_pages()[0] + evaluate2.cord_rows("practice")
    names = {r["image"] for r in practice}
    assert not any(n.startswith("sroie_test") for n in names) and all(labels[n]["split"] == "practice" for n in names if n in labels)
    assert evaluate2.fit(practice, FEATURES).settings() == json.loads((ROOT / "src/voter2_settings.json").read_text())
