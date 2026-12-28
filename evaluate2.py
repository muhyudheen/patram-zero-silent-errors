"""The second version of the checker, from Patram's saved answers. No GPU needed: python evaluate2.py

1. Fits the checker and picks its cutoff on practice pages only (python evaluate2.py --practice stops here).
2. Scores 100 new CORD receipts that nobody had looked at. This is the main result; the rules are in results/new_test_rules.md.
3. Scores our final test again. We had already seen that one with the first version, so it is a check, not fresh evidence.
"""
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

from evaluate import HEADER, UNSEEN, pick_cutoff, read_lines, show, simple, vote
from evaluate_cord import DOCUMENT, WANTED, judge
from checker import contradicted_total
from pipeline import custom_type, load_settings
from schemas import score
from voting import FEATURES as OLD_FEATURES
from voting import candidates
from voting2 import FEATURES, Voter2, candidates2

ROOT, TARGET = Path(__file__).parent, 0.01
DATA = ROOT / "data"


def read(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def page_rows(label, kind, first, second, check, right):
    """One row per field of one page. `right(key, raw, value)` says whether a value is correct."""
    one, two, out = candidates(kind, first), candidates2(kind, first, second, check), []
    for key in two:
        for options in (one[key], two[key]):
            for r in options:
                r["result"] = right(key, r["raw"], r["value"])
        out.append({**label, "key": key, "first": one[key], "both": two[key], "nothing": right(key, None, None)})
    return out


def our_pages():
    """(practice rows, final test rows) from our own documents and SROIE. Practice uses only SROIE's training part."""
    first, second, checks = (read_lines(DATA / n) for n in ("patram_answers.jsonl", "patram_second_look.jsonl", "patram_label_check.jsonl"))
    practice, final = [], []
    for label in [r for n in ("docs/labels.json", "real_labels.json", "sroie_train_labels.json", "fresh/labels.json", "real_labels_fresh.json") for r in read(n)]:
        name, kind, is_final = label["image"], label["type"], label["split"] == "fresh"
        if not is_final and (kind in UNSEEN or name.startswith("sroie_test")):
            continue
        a = checks[name]
        one = a if "json" in a else second[name] if is_final else first[name]
        right = lambda k, raw, value: score(kind, k, raw, label["truth"][k], k not in label["unreadable"])
        rows = page_rows({"image": name, "doc": str(label["doc"]), "type": kind, "level": label["level"], "truth": label["truth"]},
                         kind, one, a if "json" in a else second[name], a["check"], right)
        (final if is_final else practice).extend(r for r in rows if label["truth"][r["key"]] is not None or r["key"] in label["unreadable"])
    return practice, final


def cord_rows(split):
    """Receipts from CORD's training part: split "practice" or "new_test"."""
    kind, labels, out = custom_type(DOCUMENT, WANTED), read("cord_train_labels.json"), []
    for name, a in read_lines(DATA / "patram_cord_train.jsonl").items():
        if labels[name]["split"] == split:
            truth = labels[name]["truth"]
            out += page_rows({"image": name, "doc": name, "type": "cord", "level": "damaged" if labels[name]["damage"] else "real", "truth": truth},
                             kind, a, a, a["check"], lambda k, raw, value: judge(raw, value, truth[k]))
    return out


def fit(rows, features):
    """As in evaluate.py: the cutoff comes from cross-validation that keeps every document whole."""
    options = [(r["doc"], o) for r in rows for o in r["both"]]
    x = np.array([[o[f] for f in features] for _, o in options], float)
    right, docs = np.array([o["result"] == "correct" for _, o in options]), np.array([d for d, _ in options])

    def train(i):
        mean, scale = x[i].mean(0), x[i].std(0)
        scale[scale == 0] = 1
        m = LogisticRegression(C=0.1, max_iter=3000).fit((x[i] - mean) / scale, right[i])
        voter = Voter2(mean, scale, m.coef_[0], m.intercept_[0], accept_at=1)
        voter.features = features
        return voter

    strength, good = [], []
    for part, held in GroupKFold(10).split(x, right, docs):
        voter, held_docs = train(part), set(docs[held])
        for r in rows:
            if r["doc"] in held_docs:
                record, p = voter.best(r["both"])
                if record and not contradicted_total(record):
                    strength.append(p)
                    good.append(record["result"] == "correct")
    voter = train(np.arange(len(x)))
    voter.accept_at = pick_cutoff(np.array(strength), np.array(good), TARGET)
    return voter


def table(title, rows, ways, keep=lambda r: True):
    print(f"{title}\n{HEADER}")
    chosen = [i for i, r in enumerate(rows) if keep(r)]
    out = {name: show(name, [rows[i] for i in chosen], [o[i] for i in chosen]) for name, o in ways.items()}
    print()
    return out


def main():
    ours, final = our_pages()
    practice = ours + cord_rows("practice")
    voter, same_signals = fit(practice, FEATURES), fit(practice, OLD_FEATURES)
    (ROOT / "src/voter2_settings.json").write_text(json.dumps(voter.settings(), indent=1), encoding="utf-8")
    print(f"Practice: {len(practice)} fields from {len({r['doc'] for r in practice})} documents. Cutoff: {voter.accept_at:.3f}\n", flush=True)
    if "--practice" in sys.argv:
        return

    strength = lambda o: o["json_sure_same"] if o["json_same"] else o["list_sure_same"]
    both = lambda o: bool(o["json_same"] and o["list_same"])
    heads = [r["first"][0] for r in practice if r["first"]]
    right, sure, agree = (np.array([f(o) for o in heads]) for f in (lambda o: o["result"] == "correct", strength, both))
    cut, cut_agree = pick_cutoff(sure, right, TARGET), pick_cutoff(sure[agree], right[agree], TARGET)
    version1 = load_settings()[1]

    def ways(rows):
        return {"Accept everything": simple(rows, lambda o: True), "Both answers agree": simple(rows, both),
                "Confidence cutoff": simple(rows, lambda o: strength(o) >= cut),
                "Agree + confidence cutoff": simple(rows, lambda o: both(o) and strength(o) >= cut_agree),
                "Version 1": vote(version1, rows, "both"),
                "Version 1 + new practice": vote(same_signals, rows, "both"),
                "Version 2": vote(voter, rows, "both")}

    new = cord_rows("new_test")
    assert not {r["doc"] for r in practice} & {r["doc"] for r in new + final}, "a document is in both parts"
    decided, results = ways(new), {}
    print(f"=== NEW TEST: {len({r['doc'] for r in new})} new CORD receipts, {len(new)} fields ===\n")
    results["new test"] = table("All fields (main result)", new, decided)
    results["new test, labelled"] = table("Labelled fields only", new, decided, lambda r: bool(r["truth"][r["key"]]))
    results["new test, by field"] = {k: table(f"Version 2, {k}", new, {"Version 2": decided["Version 2"]}, lambda r: r["key"] == k) for k in dict.fromkeys(r["key"] for r in new)}
    print("Silent errors of version 2:")
    for r, (d, result, record, _) in zip(new, decided["Version 2"]):
        if d == "accept" and result == "wrong":
            print(f"  {r['image']}  {r['key']:<17} accepted {record['raw']}, CORD says {r['truth'][r['key']] or 'nothing'}")

    print(f"\n=== OUR FINAL TEST AGAIN: {len(final)} fields, seen before with version 1 ===\n")
    again = ways(final)
    results["final test, seen before"] = table("All fields", final, again)
    for level in ("clean", "moderate", "severe", "real"):
        results[f"final test, {level}"] = table(f"Only {level} pages", final, {n: again[n] for n in ("Version 1", "Version 2")}, lambda r: r["level"] == level)
    (ROOT / "results/metrics2.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
