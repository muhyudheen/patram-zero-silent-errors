"""The final checker. Patram has read each field up to four times; every different value it gave is a candidate.

For each candidate we ask: how sure was Patram each time it gave this value, how sure was it when it gave another one,
does the value fit the rest of the document, and how does the rest of the page look? A small logistic regression turns
that into the chance that the candidate is right. The best candidate wins, so a zoomed reading can repair a first one.
"""
import numpy as np

from checker import bad_format, confidences, contradicted_total, logit, rule_checks
from schemas import fields, normalise, parse_json_answer, parse_list_answer
from second_look import is_not_here, parse_inspect

READINGS = ["json", "list", "inspect", "zoom"]
FEATURES = [f"{way}_{what}" for way in READINGS for what in ("same", "sure_same", "sure_other", "nothing")]
FEATURES += ["check_passed", "check_failed", "bad_format", "page_confidence", "page_disagreement"]


def inspect_confidences(doc_type, answer):
    """Least certain token on each item's line. (This run used the "lines" wording for every page.)"""
    text = "".join(answer["tokens"])
    ends = np.cumsum([len(t) for t in answer["tokens"]])
    starts = ends - [len(t) for t in answer["tokens"]]
    p, out, at = np.array(answer["p1"]), {}, 0
    keys = list(fields(doc_type))
    for line in text.split("\n"):
        number = line.strip().lstrip("|").strip().split("|")[0].strip(" .):")
        if number.isdigit() and 1 <= int(number) <= len(keys):
            stop = at + (line.rfind("|") if line.count("|") >= 3 else len(line))  # leave out the part of the page
            inside = (starts < stop) & (ends > at)
            if inside.any():
                out[keys[int(number) - 1]] = float(p[inside].min())
        at += len(line) + 1
    return out


def readings(doc_type, first, second):
    """{way: {key: (value or None, raw text, confidence)}} with only the readings that were really made."""
    out = {}
    for way, parsed in (("json", parse_json_answer(doc_type, first["json"]["answer"]) or {}),
                        ("list", parse_list_answer(doc_type, first["list"]["answer"]))):
        sure = confidences(doc_type, way, first[way])
        out[way] = {k: (normalise(doc_type, k, parsed.get(k)), parsed.get(k), logit(sure.get(k, 0.0))) for k in fields(doc_type)}
    out["inspect"], out["zoom"] = {}, {}
    if second:
        sure = inspect_confidences(doc_type, second["inspect"])
        for k, (state, text, _) in parse_inspect(doc_type, second["style"], second["inspect"]["answer"]).items():
            value = None if state == "BLANK" else normalise(doc_type, k, text)
            out["inspect"][k] = (value, text, logit(sure.get(k, 0.0)))
        for k, tries in second["zoom"].items():
            text = tries[-1]["answer"]
            value = None if is_not_here(text) else normalise(doc_type, k, text)
            out["zoom"][k] = (value, text, logit(min(tries[-1]["p1"], default=0.0)))
    return out


def candidates(doc_type, first, second=None):
    """{key: [one record per different value Patram gave]}. An empty list means it never gave a value."""
    keys = list(fields(doc_type))
    ways = readings(doc_type, first, second)
    start = {k: ways["json"][k] if ways["json"][k][0] is not None else ways["list"][k] for k in keys}
    values = {k: v[0] for k, v in start.items()}
    differ = {k: ways["json"][k][0] != ways["list"][k][0] for k in keys}
    out = {}
    for k in keys:
        others = [o for o in keys if o != k]
        page = {"page_confidence": float(np.mean([start[o][2] for o in others])),
                "page_disagreement": float(np.mean([differ[o] for o in others]))}
        given = {way: ways[way][k] for way in READINGS if k in ways[way]}
        out[k] = []
        for value in dict.fromkeys(v for v, _, _ in given.values() if v is not None):
            check = rule_checks(doc_type, {**values, k: value}).get(k)
            r = {"key": k, "value": value, "raw": next(raw for v, raw, _ in given.values() if v == value), **page,
                 "check_passed": float(check is True), "check_failed": float(check is False),
                 "bad_format": float(bad_format(doc_type, k, value))}
            for way in READINGS:
                v, _, sure = given.get(way, (None, None, 0.0))
                same, other, nothing = way in given and v == value, way in given and v not in (value, None), way in given and v is None
                r |= {f"{way}_same": float(same), f"{way}_sure_same": sure * same, f"{way}_sure_other": sure * other,
                      f"{way}_nothing": float(nothing)}
            r["said_by"] = "+".join(way for way in given if given[way][0] == value)
            out[k].append(r)
    return out


class Voter:
    """Scores candidates, keeps the best one per field, then decides: accept, review or abstain."""

    def __init__(self, mean, scale, weights, bias, accept_at, abstain_below=0.5):
        self.mean, self.scale, self.weights = (np.array(x, float) for x in (mean, scale, weights))
        self.bias, self.accept_at, self.abstain_below = float(bias), float(accept_at), float(abstain_below)

    def probability(self, records):
        x = np.array([[r[f] for f in FEATURES] for r in records], float)
        return 1 / (1 + np.exp(-(((x - self.mean) / self.scale) @ self.weights + self.bias)))

    def best(self, options):
        """(record, probability) of the most likely value, or (None, 0.0) if there is none."""
        if not options:
            return None, 0.0
        p = self.probability(options)
        return options[int(np.argmax(p))], float(p.max())

    def decide(self, record, probability):
        if record is None or probability < self.abstain_below:
            return "abstain"
        return "accept" if probability >= self.accept_at and not contradicted_total(record) else "review"

    def settings(self):
        return {"features": FEATURES, "mean": self.mean.round(6).tolist(), "scale": self.scale.round(6).tolist(),
                "weights": self.weights.round(6).tolist(), "bias": round(self.bias, 6),
                "accept_at": round(self.accept_at, 6), "abstain_below": self.abstain_below}
