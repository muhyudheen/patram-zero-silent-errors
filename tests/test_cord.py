import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from evaluate_cord import DOCUMENT, WANTED, amount, judge, load_cord, truth_of
from pipeline import custom_type
from schemas import fields


def test_indonesian_amounts():
    for text, value in {"45.500": 45500, "45,500": 45500, "45500": 45500, "Rp 1.234.500": 1234500, "50,000.00": 50000, "Rp. 60.000,00": 60000,
                        "0": 0, ":9,000": 9000, "50. 000": 50000, "PB1 10% 4.136": 4136, "4.136 (10%)": 4136, "Rp.3.600": 3600, "70000.00": 70000}.items():
        assert amount(text) == value, text
    assert amount("cash") is None


def test_every_field_is_treated_as_a_number():
    spec = fields(custom_type(DOCUMENT, WANTED))
    assert [k for k, _ in spec.values()] == ["number"] * 6 and list(spec) == list(truth_of({"gt_parse": {}}))


def test_labels_and_scoring():
    truth = truth_of({"gt_parse": {"total": [{"total_price": "45.500", "cashprice": ["50.000", "1.000"]}], "sub_total": {"tax_price": None}}})
    assert truth["total_amount"] == [45500] and truth["cash_amount_paid"] == [50000, 1000] and truth["tax_amount"] == []
    assert judge("45,500", 45500.0, [45500]) == "correct" and judge("45.900", 45.9, [45500]) == "wrong"
    assert judge("1", 1.0, []) == "wrong" and judge(None, None, []) == "right_abstain" and judge(None, None, [1]) == "missed"


def test_answers_become_rows():
    say = lambda text: {"answer": text, "tokens": list(text), "p1": [0.999] * len(text)}
    a = {"json": say('{"subtotal_amount": null, "tax_amount": null, "service_charge": null, "total_amount": "45.500", "cash_amount_paid": "50.000", "change_amount": "4.500"}'),
         "list": say("1. 4.500\n2. 50.000\n3. 45.500\n4. UNREADABLE\n5. UNREADABLE\n6. UNREADABLE"), "style": "lines", "inspect": say("4 | OK | 45.500 | BOTTOM"), "zoom": {}}
    truth = truth_of({"gt_parse": {"total": {"total_price": "45.500", "changeprice": "4.000"}}})
    rows = {r["key"]: r for r in load_cord({"x": a}, {"x": truth})}
    assert rows["total_amount"]["both"][0]["result"] == "correct" and rows["change_amount"]["both"][0]["result"] == "wrong"
    assert rows["cash_amount_paid"]["both"][0]["result"] == "wrong" and rows["tax_amount"]["nothing"] == "right_abstain"
