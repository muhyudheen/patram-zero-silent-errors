"""Checks on the generated set. Run src/make_docs.py first."""
import json
import sys
from collections import Counter
from pathlib import Path
import pytest
ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))
from schemas import normalise
DOCS = ROOT / "data" / "docs"
if not (DOCS / "labels.json").exists():
    pytest.skip("documents not generated", allow_module_level=True)
R = json.loads((DOCS / "labels.json").read_text(encoding="utf-8"))
CLEAN = [r for r in R if r["level"] == "clean"]


def test_files_and_split():
    assert {r["image"] for r in R} == {p.name for p in (DOCS / "images").iterdir()} and len(R) == 240
    cal, test = ({r["doc"] for r in R if r["split"] == s} for s in ("calibration", "test"))
    assert not cal & test and (len(cal), len(test)) == (30, 50)
    assert not {"income_certificate", "medical_certificate"} & {r["type"] for r in R if r["split"] == "calibration"}


def gaps(t, kind):
    def total(parts, whole):
        return None if None in [t[k] for k in [*parts, whole]] else round(sum(t[k] * s for k, s in parts.items()) - t[whole], 2)
    one = lambda *ks: dict.fromkeys(ks, 1)
    return {
        "electricity_board": lambda: [total(one("fixed_charge", "energy_charge", "electricity_duty", "meter_rent", "fuel_surcharge", "arrears"), "amount_payable"), total({"present_reading": 1, "previous_reading": -1}, "units_consumed")],
        "electricity_company": lambda: [total(one("fixed_charge", "energy_charge", "wheeling_charge", "fuel_adjustment", "electricity_duty", "arrears"), "amount_payable"), total({"present_reading": 1, "previous_reading": -1}, "units_consumed")],
        "store_invoice": lambda: [total(one("taxable_value", "cgst", "sgst", "round_off"), "total_amount")],
        "phone_bill": lambda: [total({"previous_balance": 1, "payments_received": -1, "current_charges": 1, "taxes": 1}, "total_due")],
        "village_application": lambda: [total(one("self_income", "spouse_income", "father_income"), "family_income")],
    }[kind]()


def test_sums_hold_except_on_misprints():
    for r in CLEAN:
        if r["type"] in ("online_invoice", "income_certificate"):  # here the figure and the words are compared
            from templates import rupee_words
            fig, words = ("total_amount", "amount_in_words") if r["type"] == "online_invoice" else ("annual_income", "income_in_words")
            same = normalise(r["type"], words, rupee_words(r["truth"][fig])) == normalise(r["type"], words, r["truth"][words])
            assert same == (r["special"] != "misprint"), r["image"]
        elif r["type"] != "medical_certificate":
            assert any(gaps(r["truth"], r["type"])) == (r["special"] == "misprint"), r["image"]


def test_stains_do_not_hide_other_fields():
    for r in R:
        stains = [b for k in r["covered"] for b in r["boxes"][k]]
        for k, bs in r["boxes"].items():
            if k in r["covered"]:
                continue
            free = []
            for x0, y0, x1, y1 in bs:
                hidden = max([max(0, min(x1, b[2] + 13) - max(x0, b[0] - 13)) * max(0, min(y1, b[3] + 5) - max(y0, b[1] - 5)) for b in stains] or [0])
                free.append(hidden / max(1, (x1 - x0) * (y1 - y0)))
            assert min(free) < .3, (r["image"], k, free)


def test_specials_and_damage_are_spread():
    for split in ("calibration", "test"):
        rows = [r for r in CLEAN if r["split"] == split]
        assert {"blank", "misprint", "injection", "normal"} == {r["special"] for r in rows}
        for level in ("moderate", "severe"):
            c = Counter(r["damage"] for r in R if r["split"] == split and r["level"] == level)
            assert len(c) == 7 and min(c.values()) >= 4 - (split == "test")
