import random
import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from schemas import SCHEMAS, fields, normalise, parse_date, parse_json_answer, parse_list_answer, prompt_json, prompt_list, score
from templates import BUILDERS, in_words, money, rupee_words


@pytest.mark.parametrize("text", ["2026-11-05", "05-Nov-2026", "05/11/2026", "05.11.26", "Nov 5, 2026", "November 05, 2026", "05112026", "05 11 2026"])
def test_dates(text):
    assert parse_date(text) == "2026-11-05"


def test_numbers():
    n = lambda v, k="total_amount": normalise("store_invoice", k, v)
    assert n("₹ 1,04,842.50") == n("Rs. 104842.50/-") == n(104842.5) == 104842.5
    assert n("-0.17", "round_off") == -0.17 and n("(-) 0.17", "round_off") in (0.17, -0.17)
    assert normalise("phone_bill", "payments_received", "-$117.42") == normalise("phone_bill", "payments_received", 117.42)
    assert normalise("electricity_board", "present_reading", "26344.000") == 26344.0


def test_money_and_words():
    assert money(104842.5) == "1,04,842.50" and money(999.0) == "999.00" and money(-0.17) == "-0.17" and money(12345678.0) == "1,23,45,678.00"
    assert in_words(30058) == "Thirty Thousand Fifty Eight"
    a = normalise("store_invoice", "amount_in_words", "Rupees " + rupee_words(30058))
    assert a == normalise("store_invoice", "amount_in_words", "INR Thirty Thousand Fifty-Eight only") == "thirty thousand fifty eight"


def test_blood_group_keeps_its_sign():
    s = lambda raw: score("medical_certificate", "blood_group", raw, "B+", True)
    assert s("B +") == "correct" and s("B-") == "wrong" and s(None) == "missed"


@pytest.mark.parametrize("kind", list(BUILDERS))
def test_builders_and_parsers_round_trip(kind):
    for seed in range(25):
        for special in ("normal", "blank", "misprint", "injection"):
            html, truth = BUILDERS[kind](random.Random(seed), special)
            assert list(sorted(truth)) == sorted(fields(kind))
            import json
            got = parse_json_answer(kind, "```json\n" + json.dumps(truth) + "\n```")
            listed = parse_list_answer(kind, "\n".join(f"{i}. {'UNREADABLE' if truth[k] is None else truth[k]}" for i, k in enumerate(list(fields(kind))[::-1], 1)))
            for k, t in truth.items():
                want = "right_abstain" if t is None else "correct"
                assert score(kind, k, got[k], t, t is not None) == score(kind, k, listed[k], t, t is not None) == want, (k, t)
    assert all(k in prompt_json(kind) for k in fields(kind)) and prompt_list(kind).count("\n") == len(fields(kind))


def test_real_receipt_answers():
    truth = {"company": "OJC MARKETING SDN BHD", "date": "15/01/2019", "address": "NO 2 & 4, JALAN BAYU 4, JOHOR", "total": "193.00"}
    got = parse_json_answer("receipt", '{"company": "OJC Marketing Sdn. Bhd.", "date": "15-01-2019", "address": "No 2 & 4, Jalan Bayu 4,\nJohor", "total": "RM 193.00"}')
    assert all(score("receipt", k, got[k], truth[k], True) == "correct" for k in truth)
    assert score("receipt", "total", "RM 139.00", "193.00", True) == "wrong"
    assert parse_date("4/22/2018") == "2018-04-22" and parse_date("04/03/2018") == "2018-03-04" and parse_date("32/13/2018") is None


def test_patrams_own_illegible_mark_is_no_answer():
    assert score("store_invoice", "round_off", "<illegible_complete></illegible_complete>", 0.02, True) == "missed"
    assert score("store_invoice", "round_off", "<illegible_complete></illegible_complete>", None, False) == "right_abstain"
