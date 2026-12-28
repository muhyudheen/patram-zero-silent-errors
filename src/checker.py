"""Decides what to do with each value Patram read: accept it, send it for review, or abstain.

Everything here uses only Patram's two answers and their token probabilities. No other model reads the page.
"""
import math
import re

import numpy as np

from schemas import fields, normalise, parse_date, parse_json_answer, parse_list_answer

# total = sum of the parts (a minus sign means the part is subtracted)
SUMS = {
    "electricity_board": [
        ("amount_payable", "fixed_charge energy_charge electricity_duty meter_rent fuel_surcharge arrears"),
        ("units_consumed", "present_reading -previous_reading")],
    "electricity_company": [
        ("amount_payable", "fixed_charge energy_charge wheeling_charge fuel_adjustment electricity_duty arrears"),
        ("units_consumed", "present_reading -previous_reading")],
    "store_invoice": [("total_amount", "taxable_value cgst sgst round_off")],
    "phone_bill": [("total_due", "previous_balance -payments_received current_charges taxes")],
    "village_application": [("family_income", "self_income spouse_income father_income")],
}
IN_WORDS = {"online_invoice": ("total_amount", "amount_in_words"), "store_invoice": ("total_amount", "amount_in_words"),
            "income_certificate": ("annual_income", "income_in_words")}
DATE_ORDER = {"electricity_board": ("bill_date", "due_date"), "electricity_company": ("bill_date", "due_date"),
              "phone_bill": ("bill_date", "due_date"), "online_invoice": ("order_date", "invoice_date")}
PATTERNS = {"seller_gstin": r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]", "store_gstin": r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]",
            "pin_code": r"\d{6}", "first_item_hsn": r"\d{4,8}"}
TOTALS = {t for sums in SUMS.values() for t, _ in sums} | {figure for figure, _ in IN_WORDS.values()}
FEATURES = ["confidence", "confidence_2nd", "answers_differ", "only_one_answered", "check_passed", "check_failed",
            "bad_format", "page_confidence", "page_disagreement"]

UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                    "fifteen sixteen seventeen eighteen nineteen".split())}
UNITS |= {w: i * 10 for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
SCALES = {"thousand": 1_000, "lakh": 100_000, "lakhs": 100_000, "crore": 10_000_000}


def words_to_number(text):
    """"one lakh four thousand and paise fifty" -> 104000.5. None if a word is not a number word."""
    whole, _, paise = str(text).lower().partition("paise")
    totals = []
    for part in (whole, paise):
        total = group = 0
        for word in re.sub(r"[^a-z]+", " ", part).split():
            if word in UNITS:
                group += UNITS[word]
            elif word == "hundred":
                group *= 100
            elif word in SCALES:
                total, group = total + group * SCALES[word], 0
            elif word not in ("rupees", "rupee", "rs", "inr", "only", "and"):
                return None
        totals.append(total + group)
    return round(totals[0] + totals[1] / 100, 2)


def value_spans(doc_type, way, text):
    """Where each field's value sits in the raw answer: {key: (start, end)}."""
    spans = {}
    for i, key in enumerate(list(fields(doc_type))[::-1], 1):
        if way == "json":
            m = re.search(rf'"{key}"\s*:\s*("(?:[^"\\]|\\.)*"|[^,}}\n]*)', text)
        else:
            m = re.search(rf"^[ \t]*{i}[.):][ \t]*(.*)$", text, flags=re.M)
        if m and m.end(1) > m.start(1):
            spans[key] = m.span(1)
    return spans


def confidences(doc_type, way, answer):
    """Probability of the least certain token inside each value."""
    ends = np.cumsum([len(t) for t in answer["tokens"]])
    starts = ends - [len(t) for t in answer["tokens"]]
    p = np.array(answer["p1"])
    out = {}
    for key, (a, b) in value_spans(doc_type, way, "".join(answer["tokens"])).items():
        inside = (starts < b) & (ends > a)
        out[key] = float(p[inside].min()) if inside.any() else 0.0
    return out


def rule_checks(doc_type, values):
    """Do the values fit together? Returns {key: True (a check passed) or False (a check failed)}."""
    result = {}

    def note(keys, passed):
        for key in keys:
            result[key] = result.get(key, True) and passed

    number = lambda k: values[k] if isinstance(values.get(k), float) else None
    for total, parts in SUMS.get(doc_type, []):
        parts = [(p.lstrip("-"), -1 if p[0] == "-" else 1) for p in parts.split()]
        keys = [total] + [p for p, _ in parts if values.get(p) is not None]
        if number(total) is None or any(number(p) is None and values.get(p) is not None for p, _ in parts):
            continue
        passed = abs(sum(s * (number(p) or 0) for p, s in parts) - number(total)) < 0.02
        convincing = sum(bool(number(p)) for p, _ in parts) >= 2  # "1128 = 1128 + 0 + 0" proves nothing
        if (passed and convincing) or (not passed and len(keys) == len(parts) + 1):  # nor does a sum with a part missing
            note(keys, passed)
    if doc_type in IN_WORDS:
        figure, words = IN_WORDS[doc_type]
        said = words_to_number(values[words]) if values.get(words) else None
        if said is not None and number(figure) is not None:
            note((figure, words), abs(said - number(figure)) < 0.02)
    if doc_type in DATE_ORDER:
        first, second = (values.get(k) for k in DATE_ORDER[doc_type])
        if parse_date(first) and parse_date(second) and first > second:
            note(DATE_ORDER[doc_type], False)
    return result


def bad_format(doc_type, key, value):
    """True if the value cannot be right whatever the page says, or looks like a made-up placeholder."""
    kind = fields(doc_type)[key][0]
    if kind in ("number", "signed"):
        return not isinstance(value, float)
    if kind == "date":
        return parse_date(value) is None
    if key in PATTERNS:
        return not re.fullmatch(PATTERNS[key], value)
    if kind == "id":
        return bool(re.search(r"(\d)\1{5}|12345678|98765432", value)) or not re.search(r"\d", value)
    return value == ""


def logit(p):
    p = min(max(p, 1e-3), 1 - 1e-4)
    return math.log(p / (1 - p))


def read_page(doc_type, row):
    """One record per field: the value we would report and the warning signs around it."""
    keys = list(fields(doc_type))
    raw = {"json": parse_json_answer(doc_type, row["json"]["answer"]) or dict.fromkeys(keys),
           "list": parse_list_answer(doc_type, row["list"]["answer"])}
    value = {w: {k: normalise(doc_type, k, raw[w][k]) for k in keys} for w in raw}
    sure = {w: confidences(doc_type, w, row[w]) for w in raw}
    main = {k: "json" if value["json"][k] is not None else "list" for k in keys}
    final = {k: value[main[k]][k] for k in keys}
    checks = rule_checks(doc_type, final)
    differ = {k: value["json"][k] != value["list"][k] for k in keys}
    p_all = {k: sure[main[k]].get(k, 0.0) for k in keys}

    out = []
    for k in keys:
        others = [o for o in keys if o != k]
        other = "list" if main[k] == "json" else "json"
        one_only = (value["json"][k] is None) != (value["list"][k] is None)
        out.append({
            "key": k, "raw": raw[main[k]][k], "value": final[k], "second": raw[other][k],
            "confidence": logit(p_all[k]), "confidence_2nd": logit(sure[other].get(k, 0.0)),
            "answers_differ": float(differ[k]), "only_one_answered": float(one_only),
            "check_passed": float(checks.get(k) is True), "check_failed": float(checks.get(k) is False),
            "bad_format": float(final[k] is not None and bad_format(doc_type, k, final[k])),
            "page_confidence": float(np.mean([logit(p_all[o]) for o in others])),
            "page_disagreement": float(np.mean([differ[o] for o in others])),
        })
    return out


def contradicted_total(record):
    return record["key"] in TOTALS and record["check_failed"] == 1


class Checker:
    """A small logistic regression over the warning signs, plus two cutoffs. Its settings fit in a short JSON file.

    One fixed rule on top: a total that does not match its own parts is never accepted without a person."""

    def __init__(self, mean, scale, weights, bias, accept_at, abstain_below=0.5):
        self.mean, self.scale, self.weights = (np.array(x, float) for x in (mean, scale, weights))
        self.bias, self.accept_at, self.abstain_below = float(bias), float(accept_at), float(abstain_below)

    def probability(self, records):
        x = np.array([[r[f] for f in FEATURES] for r in records], float)
        return 1 / (1 + np.exp(-(((x - self.mean) / self.scale) @ self.weights + self.bias)))

    def decide(self, records):
        """accept: use it. review: show it to a person. abstain: report that it could not be read."""
        out = []
        for r, p in zip(records, self.probability(records)):
            if r["value"] is None or p < self.abstain_below:
                out.append("abstain")
            else:
                out.append("accept" if p >= self.accept_at and not contradicted_total(r) else "review")
        return out

    def settings(self):
        return {"features": FEATURES, "mean": self.mean.round(6).tolist(), "scale": self.scale.round(6).tolist(),
                "weights": self.weights.round(6).tolist(), "bias": round(self.bias, 6),
                "accept_at": round(self.accept_at, 6), "abstain_below": self.abstain_below}
