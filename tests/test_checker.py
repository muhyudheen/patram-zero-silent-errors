import json
import random
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))
from checker import FEATURES, Checker, bad_format, confidences, read_page, rule_checks, words_to_number
from schemas import fields
from templates import rupee_words


def fake(text, low=None):
    """An answer made of one-character tokens. Characters of `low` get probability 0.1."""
    p = [0.99] * len(text)
    if low:
        i = text.index(low)
        p[i:i + len(low)] = [0.1] * len(low)
    return {"answer": text, "tokens": list(text), "p1": p}


def test_words_to_number_undoes_rupee_words():
    r = random.Random(0)
    for _ in range(2000):
        n = round(r.choice([r.randint(1, 99), r.randint(1, 10**7)]) + r.choice([0, r.randint(1, 99) / 100]), 2)
        assert words_to_number(rupee_words(n)) == n
    assert words_to_number("Prakash Kumar") is None


def test_confidence_belongs_to_the_right_field():
    values = {"company": "ABC", "date": "01/02/2020", "address": "12 Road, Town", "total": "45.10"}
    a = confidences("receipt", "json", fake(json.dumps(values), low="45.10"))
    assert a["total"] == 0.1 and a["company"] == a["date"] == a["address"] == 0.99
    b = confidences("receipt", "list", fake("1. 45.10\n2. 12 Road, Town\n3. 01/02/2020\n4. ABC", low="12 Road"))
    assert b["address"] == 0.1 and b["total"] == b["company"] == b["date"] == 0.99


def test_rule_checks():
    good = {"taxable_value": 100.0, "cgst": 9.0, "sgst": 9.0, "round_off": 0.0, "total_amount": 118.0, "amount_in_words": "one hundred eighteen"}
    assert rule_checks("store_invoice", good) == dict.fromkeys(good, True)
    assert rule_checks("store_invoice", {**good, "total_amount": 181.0})["total_amount"] is False
    assert "cgst" not in rule_checks("store_invoice", {**good, "cgst": None})  # a missing part proves nothing
    alone = {"previous_balance": 0.0, "payments_received": 0.0, "current_charges": 108.62, "taxes": 0.0, "total_due": 108.62}
    assert rule_checks("phone_bill", alone) == {}  # neither does a sum with one part
    assert rule_checks("phone_bill", {"bill_date": "2026-05-01", "due_date": "2026-04-01"}) == {"bill_date": False, "due_date": False}


def test_bad_format():
    assert bad_format("phone_bill", "bill_number", "11234567890") and bad_format("phone_bill", "account_number", "T000000000")
    assert bad_format("village_application", "pin_code", "247457687733") and not bad_format("village_application", "pin_code", "687733")
    assert bad_format("store_invoice", "store_gstin", "32") and not bad_format("store_invoice", "store_gstin", "32EQRZT5923Y1Z0")


def test_decisions():
    c = Checker([0] * len(FEATURES), [1] * len(FEATURES), [1] + [0] * (len(FEATURES) - 1), 0, accept_at=0.9)
    rec = lambda conf, value="x", key="cgst", failed=0: {**dict.fromkeys(FEATURES, 0), "confidence": conf, "value": value, "key": key, "check_failed": failed}
    assert c.decide([rec(5), rec(1), rec(-1), rec(5, None), rec(5, 1.0, "total_amount", 1)]) == ["accept", "review", "abstain", "abstain", "review"]


def test_unusable_answers_do_not_crash():
    for kind in ("receipt", "electricity_board"):
        for text in ("", "Sorry, I cannot help.", "0" * 400, "{", "1. \n2. "):
            got = read_page(kind, {"json": fake(text), "list": fake(text)})
            assert [r["key"] for r in got] == list(fields(kind)) and all(np.isfinite([r[f] for f in FEATURES]).all() for r in got)
