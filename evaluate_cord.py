"""Second public benchmark: 100 CORD test receipts, read with the frozen checker. No GPU needed: python evaluate_cord.py

Rules written on 27 Dec 2026, before Patram had read any CORD page (hashes in results/frozen_cord.txt):
- The checker and its cutoffs are used exactly as they were. Nothing is fitted or tuned on CORD.
- CORD's receipts are not one of our document types, so we ask for the six fields below the way a user of the demo
  would, by typing their names.
- Main result: all six fields on all 100 receipts. If CORD has no label for a field, nothing should be reported, so a
  value accepted there counts as a silent error. We also show the result for labelled fields only, because a missing
  label can also be a gap in the benchmark.
- Amounts are compared as Indonesian receipts print them: 45.500 and 45,500 are the same amount, 45500.
  This applies to the scoring only. The checker still reads numbers in the Indian way.
- If CORD gives several values for one field, any of them is right.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np

from evaluate import HEADER, fit_voter, load, pick_cutoff, show, simple, vote
from pipeline import custom_type, load_settings
from voting import candidates

ROOT = Path(__file__).parent
DOCUMENT = "shop receipt"
WANTED = {"subtotal amount": ("sub_total", "subtotal_price"), "tax amount": ("sub_total", "tax_price"),
          "service charge": ("sub_total", "service_price"), "total amount": ("total", "total_price"),
          "cash amount paid": ("total", "cashprice"), "change amount": ("total", "changeprice")}


def amount(text):
    """"Rp 45.500" -> 45500.0, "50,000.00" -> 50000.0. The last group is a decimal part only if it has one or two digits."""
    text = re.sub(r"(?<=\d)\s*([.,])\s*(?=\d)", r"\1", str(text))
    found = re.findall(r"\d+(?:[.,]\d+)*(?![\d.,]*\s*%)", text)
    if not found:
        return None
    *whole, last = re.split(r"[.,]", found[-1])
    if whole and len(last) <= 2:
        return float("".join(whole) + "." + last)
    return float("".join(whole) + last)


def truth_of(label):
    """{field: [amounts]} from CORD's own label. An empty list means CORD has no label for it."""
    out = {}
    for name, (group, key) in WANTED.items():
        blocks = label["gt_parse"].get(group) or []
        values = [b.get(key) for b in (blocks if isinstance(blocks, list) else [blocks]) if isinstance(b, dict)]
        flat = [v for value in values for v in (value if isinstance(value, list) else [value])]
        out[name.replace(" ", "_")] = [a for a in (amount(v) for v in flat if v is not None) if a is not None]
    return out


def judge(raw, value, truth):
    if value is None:
        return "missed" if truth else "right_abstain"
    return "correct" if amount(raw) in truth else "wrong"


def load_cord(answers, labels):
    kind, rows = custom_type(DOCUMENT, WANTED), []
    for name, a in answers.items():
        one, two = candidates(kind, a), candidates(kind, a, a)
        for key, truth in labels[name].items():
            for options in (one[key], two[key]):
                for r in options:
                    r["result"] = judge(r["raw"], r["value"], truth)
            rows.append({"image": name, "doc": name, "key": key, "truth": truth, "first": one[key], "both": two[key],
                         "nothing": judge(None, None, truth)})
    return rows


def main():
    read = lambda name: (ROOT / "data" / name).read_text(encoding="utf-8")
    answers = {r["image"]: r for r in map(json.loads, read("patram_cord.jsonl").splitlines())}
    rows = load_cord(answers, json.loads(read("cord_labels.json")))

    # The simple ways of deciding get the same cutoffs as in evaluate.py, also taken from our practice pages only
    practice = [r for r in load() if r["part"] == "practice"]
    strength = lambda o: o["json_sure_same"] if o["json_same"] else o["list_sure_same"]
    both = lambda o: bool(o["json_same"] and o["list_same"])
    heads = [r["first"][0] for r in practice if r["first"]]
    right, sure, agree = (np.array([f(o) for o in heads]) for f in (lambda o: o["result"] == "correct", strength, both))
    cut, cut_agree = pick_cutoff(sure, right, 0.01), pick_cutoff(sure[agree], right[agree], 0.01)
    ways = {"Accept everything": simple(rows, lambda o: True), "Both answers agree": simple(rows, both),
            "Confidence cutoff": simple(rows, lambda o: strength(o) >= cut),
            "Agree + confidence cutoff": simple(rows, lambda o: both(o) and strength(o) >= cut_agree),
            "Our checker, first look only": vote(fit_voter(practice, "first", 0.01), rows, "first"),
            "Our checker with second look": vote(load_settings()[1], rows, "both")}

    print(f"CORD test receipts: {len(answers)} of 100, {len(rows)} fields\n")
    results = {"receipts": len(answers)}
    for title, keep in (("All fields (main result)", lambda r: True), ("Labelled fields only", lambda r: bool(r["truth"]))):
        print(f"{title}\n{HEADER}")
        chosen = [i for i, r in enumerate(rows) if keep(r)]
        results[title] = {name: show(name, [rows[i] for i in chosen], [o[i] for i in chosen]) for name, o in ways.items()}
        print()
    ours = ways["Our checker with second look"]
    print(f"Our checker with second look, by field\n{HEADER}")
    results["fields"] = {k: show(k, *zip(*[(r, o) for r, o in zip(rows, ours) if r["key"] == k])) for k in dict.fromkeys(r["key"] for r in rows)}
    print("\nSilent errors:")
    for r, (d, result, record, _) in zip(rows, ours):
        if d == "accept" and result == "wrong":
            print(f"  {r['image']}  {r['key']:<17} accepted {record['raw']}, CORD says {r['truth'] or 'nothing'}")
    (ROOT / "results/metrics_cord.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
