"""The second version of the checker: everything voting.py looks at, plus the label check, receipt sums and repeated amounts.

The first version could not notice a real value taken from the wrong line, because Patram is sure of it every time.
"""
import re

import numpy as np

from checker import contradicted_total
from schemas import fields
from voting import FEATURES as OLD_FEATURES
from voting import Voter, candidates

NEW_FEATURES = ["label_match", "label_missing", "label_differs", "label_of_other_field", "label_shared", "label_names_field",
                "value_not_found", "receipt_sum_ok", "receipt_sum_bad", "same_elsewhere"]
FEATURES = OLD_FEATURES + NEW_FEATURES
EMPTY = {"", "none", "notfound", "na", "null", "blank"}
FILLER = {"amount", "of", "the", "in", "for", "or", "and", "to", "no", "number", "by", "this", "first", "item", "net", "row", "is", "paid"}
RECEIPT_SUMS = [("cash_amount_paid", {"total_amount": 1, "change_amount": 1}),
                ("total_amount", {"subtotal_amount": 1, "tax_amount": 1, "service_charge": 1})]


def plain(text):
    return re.sub(r"[^\w]+", "", str(text).lower()).replace("_", "")


def words(text):
    return {w for w in re.findall(r"[^\W\d_]{2,}", str(text).lower()) if w not in FILLER}


def same_label(a, b):
    """"TOTAL (2 item)" and "Total" are the same label, "Sub Total" and "Total" are not."""
    a, b = re.sub(r"\d", "", plain(a)), re.sub(r"\d", "", plain(b))
    if not a or not b:
        return False
    if a == b:
        return True
    short, long = sorted((a, b), key=len)
    return len(short) >= 4 and long.startswith(short)


def answer_lines(answer, asked):
    """{0-based item: [texts]}. Patram sometimes repeats the value instead of its number, and may use several lines."""
    out, by_value = {}, {plain(v): i for i, v in enumerate(asked)}
    for line in answer.splitlines():
        head, bar, rest = line.strip().strip("|").partition("|")
        if not bar:
            m = re.match(r"\s*(\d{1,2})[.):]\s+(.*)", line)
            if not m:
                continue
            head, rest = m[1], m[2]
        head = head.strip()
        i = int(head) - 1 if re.fullmatch(r"\d{1,2}[.)]?", head) and head.rstrip(".)").isdigit() and plain(head) not in by_value else by_value.get(plain(head))
        if i is None and re.fullmatch(r"\d{1,2}", head):
            i = int(head) - 1
        if i is not None and 0 <= i < len(asked):
            out.setdefault(i, []).extend(t.strip() for t in rest.split(";"))
    return out


def label_answers(doc_type, check):
    """({field: its printed label or None}, {value text: [labels printed next to it]})"""
    keys = list(fields(doc_type))
    lines = answer_lines(check["labels"]["answer"], [f"item {i}" for i in range(len(keys))])
    labels = {k: next((t for t in lines.get(i, []) if plain(t) not in EMPTY), None) for i, k in enumerate(keys)}
    asked = check["asked"]
    said = answer_lines(check["values"]["answer"], asked) if check["values"] else {}
    return labels, {plain(v): [t for t in said.get(i, []) if plain(t) not in EMPTY and plain(t) != plain(v)] for i, v in enumerate(asked)}


def amount(text):
    """An amount however it is printed: 45.500 and 45,500 are both 45500; 45.50 is 45.5."""
    found = re.findall(r"\d+(?:[.,]\d+)*(?![\d.,]*\s*%)", re.sub(r"(?<=\d)\s*([.,])\s*(?=\d)", r"\1", str(text)))
    if not found:
        return None
    *whole, last = re.split(r"[.,]", found[-1])
    return float("".join(whole) + "." + last) if whole and len(last) <= 2 else float("".join(whole) + last)


def receipt_sums(values):
    """{field: True or False} for the sums that can be checked on a shop receipt."""
    out = {}
    for whole, parts in RECEIPT_SUMS:
        have = [p for p in parts if values.get(p) is not None]
        if values.get(whole) is None or len(have) < 2:
            continue
        fits = abs(sum(values[p] for p in have) - values[whole]) < 1
        for k in [whole, *have]:
            out[k] = out.get(k, False) or fits
    return out


def candidates2(doc_type, first, second, check):
    """The candidates of the first version, each with the new signals added."""
    out, spec = candidates(doc_type, first, second), fields(doc_type)
    labels, printed = label_answers(doc_type, check)
    shop = {"total_amount", "cash_amount_paid", "change_amount"} <= set(spec)
    numbers = {k for k, (kind, _) in spec.items() if kind in ("number", "signed")}
    start = {k: next((amount(o["raw"]) for o in os), None) for k, os in out.items() if k in numbers}
    for k, options in out.items():
        own, others = labels[k], [labels[o] for o in spec if o != k and labels[o]]
        for r in options:
            near = printed.get(plain(" ".join(str(r["raw"]).split())), None)
            match = bool(own and near) and any(same_label(own, t) for t in near)
            value = amount(r["raw"]) if k in numbers else None
            sums = receipt_sums({**start, k: value}) if shop else {}
            r |= {"label_match": float(match), "label_missing": float(own is None),
                  "label_differs": float(bool(own and near) and not match),
                  "label_of_other_field": float(bool(near) and not match and any(same_label(o, t) for o in others for t in near)),
                  "label_shared": float(bool(own) and any(plain(own) == plain(o) for o in others)),
                  "label_names_field": float(any(words(t) & words(spec[k][1]) for t in [own, *(near or [])] if t)),
                  "value_not_found": float(near == []),
                  "receipt_sum_ok": float(sums.get(k) is True), "receipt_sum_bad": float(sums.get(k) is False),
                  "same_elsewhere": float(bool(value) and any(v == value for o, v in start.items() if o != k))}
    return out


class Voter2(Voter):
    """The same small logistic regression, over more signals."""
    features = FEATURES

    def probability(self, records):
        x = np.array([[r[f] for f in self.features] for r in records], float)
        return 1 / (1 + np.exp(-(((x - self.mean) / self.scale) @ self.weights + self.bias)))

    def settings(self):
        return {**super().settings(), "features": self.features}
