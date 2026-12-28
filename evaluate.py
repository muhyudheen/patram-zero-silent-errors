"""Reproduces every number we report, from Patram's saved answers. No GPU needed: python evaluate.py

1. Fits the checker and picks its cutoff on the practice documents only.
2. Freezes both, then scores the final test documents, next to simpler ways of deciding what to accept.
"""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))
from checker import contradicted_total
from schemas import score
from voting import FEATURES, Voter, candidates

UNSEEN = ("income_certificate", "medical_certificate")  # never used for fitting


def read_lines(path):
    return {r["image"]: r for r in map(json.loads, Path(path).read_text(encoding="utf-8").splitlines())}


def load():
    """One row per field: Patram's candidate values with and without the second look, and whether each is right."""
    data = ROOT / "data"
    labels = [r for name in ("docs/labels.json", "real_labels.json", "fresh/labels.json", "real_labels_fresh.json")
              for r in json.loads((data / name).read_text(encoding="utf-8"))]
    first, second = read_lines(data / "patram_answers.jsonl"), read_lines(data / "patram_second_look.jsonl")
    rows = []
    for label in labels:
        name, kind = label["image"], label["type"]
        part = "final" if label["split"] == "fresh" else "practice"
        if part == "practice" and (kind in UNSEEN or name.startswith("sroie_test")):
            continue  # nothing is fitted on a benchmark's test part (corrected on 28 Dec 2026, see results/before_fix)
        answers = second[name] if part == "final" else first[name]
        one, two = candidates(kind, answers), candidates(kind, answers, second[name])
        for key in one:
            truth, readable = label["truth"][key], key not in label["unreadable"]
            if truth is None and readable:
                continue  # the benchmark has no label for this field
            judge = lambda raw: score(kind, key, raw, truth, readable)
            for options in (one[key], two[key]):
                for r in options:
                    r["result"] = judge(r["raw"])
            rows.append({"image": name, "doc": str(label["doc"]), "type": kind, "level": label["level"], "part": part,
                         "damage": label.get("damage"), "special": label.get("special"), "key": key, "truth": truth,
                         "first": one[key], "both": two[key], "nothing": judge(None)})
    return rows


def pick_cutoff(strength, right, target):
    """Lowest cutoff that keeps errors among accepted answers at or under the target, counting one extra error to be careful."""
    order = np.argsort(-strength, kind="stable")
    wrong = np.cumsum(~right[order])
    n = np.arange(1, len(order) + 1)
    s = strength[order]
    ends_a_tie = np.append(s[1:] != s[:-1], True)
    ok = np.flatnonzero(((wrong + 1) / (n + 1) <= target) & ends_a_tie)
    return s[ok[-1]] if len(ok) else np.inf


def fit_voter(rows, which, target):
    options = [(r["doc"], o) for r in rows for o in r[which]]
    x = np.array([[o[f] for f in FEATURES] for _, o in options], float)
    right = np.array([o["result"] == "correct" for _, o in options])
    docs = np.array([d for d, _ in options])

    def fit(i):
        mean, scale = x[i].mean(0), x[i].std(0)
        scale[scale == 0] = 1
        m = LogisticRegression(C=0.1, max_iter=3000).fit((x[i] - mean) / scale, right[i])
        return Voter(mean, scale, m.coef_[0], m.intercept_[0], accept_at=1)

    # Each document is scored by a checker that never saw it, in any of its damaged versions
    strength, good = [], []
    for train, held in GroupKFold(10).split(x, right, docs):
        voter, held_docs = fit(train), set(docs[held])
        for r in rows:
            if r["doc"] in held_docs:
                record, p = voter.best(r[which])
                if record and not contradicted_total(record):
                    strength.append(p)
                    good.append(record["result"] == "correct")
    voter = fit(np.arange(len(x)))
    voter.accept_at = pick_cutoff(np.array(strength), np.array(good), target)
    return voter


def vote(voter, rows, which):
    """[(decision, result of the chosen value, record, probability)]"""
    out = []
    for r in rows:
        record, p = voter.best(r[which])
        out.append((voter.decide(record, p), record["result"] if record else r["nothing"], record, p))
    return out


def simple(rows, rule):
    """A rule on Patram's first reading alone."""
    out = []
    for r in rows:
        record = r["first"][0] if r["first"] else None
        out.append(("abstain" if record is None else "accept" if rule(record) else "review",
                    record["result"] if record else r["nothing"], record, None))
    return out


def summarise(rows, outcome):
    c = Counter((d, result) for d, result, *_ in outcome)
    n, accepted, wrong = len(outcome), sum(v for (d, _), v in c.items() if d == "accept"), c["accept", "wrong"]
    s = {"fields": n, "accepted": accepted / n, "accuracy": 1 - wrong / accepted if accepted else float("nan"), "silent_errors": wrong,
         "review": sum(v for (d, _), v in c.items() if d == "review") / n, "abstain": sum(v for (d, _), v in c.items() if d == "abstain") / n,
         "right_but_withheld": c["abstain", "correct"]}
    if accepted:  # 95% range, resampling whole documents
        docs = {}
        for r, (d, result, *_) in zip(rows, outcome):
            pair = docs.setdefault(r["doc"], [0, 0])
            pair[0] += d == "accept"
            pair[1] += d == "accept" and result == "correct"
        counts = np.array(list(docs.values()))
        totals = counts[np.random.default_rng(0).integers(0, len(counts), (2000, len(counts)))].sum(1)
        s["accuracy_95"] = np.percentile(totals[:, 1] / totals[:, 0], [2.5, 97.5]).tolist()
    return s


HEADER = f"{'':<30}{'accuracy of accepted':>24}{'silent errors':>15}{'accepted':>10}{'to a person':>13}{'abstained':>11}{'fields':>8}"


def show(name, rows, outcome):
    s = summarise(rows, outcome)
    low, high = s.get("accuracy_95", (float("nan"),) * 2)
    print(f"{name:<30}{s['accuracy']:>9.1%} ({low:.1%}-{high:.1%}){s['silent_errors']:>13}{s['accepted']:>10.1%}"
          f"{s['review']:>13.1%}{s['abstain']:>11.1%}{s['fields']:>8}")
    return s


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", type=float, default=0.01, help="largest error share we aim for among accepted answers")
    args = parser.parse_args()

    rows = load()
    practice, final = ([r for r in rows if r["part"] == p] for p in ("practice", "final"))
    assert not {r["doc"] for r in practice} & {r["doc"] for r in final}, "a document is in both parts"

    heads = [r["first"][0] for r in practice if r["first"]]
    right = np.array([o["result"] == "correct" for o in heads])
    sure = np.array([o["json_sure_same"] if o["json_same"] else o["list_sure_same"] for o in heads])
    agree = np.array([o["json_same"] and o["list_same"] for o in heads], bool)
    cut, cut_agree = pick_cutoff(sure, right, args.target), pick_cutoff(sure[agree], right[agree], args.target)
    strength = lambda o: o["json_sure_same"] if o["json_same"] else o["list_sure_same"]
    both = lambda o: o["json_same"] and o["list_same"]
    one_look, voter = fit_voter(practice, "first", args.target), fit_voter(practice, "both", args.target)

    ways = {
        "Accept everything": simple(final, lambda o: True),
        "Both answers agree": simple(final, both),
        "Confidence cutoff": simple(final, lambda o: strength(o) >= cut),
        "Agree + confidence cutoff": simple(final, lambda o: both(o) and strength(o) >= cut_agree),
        "Our checker, first look only": vote(one_look, final, "first"),
        "Our checker with second look": vote(voter, final, "both"),
    }
    ours = ways["Our checker with second look"]

    print(f"Practice:   {len(practice)} fields from {len({r['doc'] for r in practice})} documents")
    print(f"Final test: {len(final)} fields from {len({r['doc'] for r in final})} documents, none used before")
    print(f"Target:     at most {args.target:.0%} errors among accepted answers\n\n{HEADER}")
    results = {"target": args.target, "methods": {name: show(name, final, o) for name, o in ways.items()}, "groups": {}}
    for title, key in (("page condition", "level"), ("document type", "type"), ("trap", "special")):
        print(f"\nOur checker with second look, by {title}\n{HEADER}")
        for value in sorted({r[key] for r in final if r[key]}):
            pairs = [(r, o) for r, o in zip(final, ours) if r[key] == value]
            results["groups"][value] = show(value, *zip(*pairs))

    before = ways["Accept everything"]
    caught = Counter(d for (_, was, *_), (d, now, *_) in zip(before, ours) if was == "wrong" and now == "wrong")
    repaired = sum(was == "wrong" and now == "correct" and d == "accept" for (_, was, *_), (d, now, *_) in zip(before, ours))
    print(f"\nPatram's first reading had {sum(o[1] == 'wrong' for o in before)} wrong values: {caught['abstain']} withheld, "
          f"{caught['review']} sent to a person, {repaired} repaired and accepted, {caught['accept']} got through.")

    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    (ROOT / "src/voter_settings.json").write_text(json.dumps(voter.settings(), indent=1), encoding="utf-8")
    with open(out / "final_decisions.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow("image type level damage special field truth first_reading final_value said_by result decision probability".split())
        for r, (d, result, record, p) in zip(final, ours):
            w.writerow([r["image"], r["type"], r["level"], r["damage"], r["special"], r["key"], r["truth"],
                        r["first"][0]["raw"] if r["first"] else None, record and record["raw"], record and record["said_by"], result, d, round(p, 4)])


if __name__ == "__main__":
    main()
