"""One page from start to end with version 2 of the checker: the readings of pipeline.py, then the label check."""
import json
from pathlib import Path

from label_check import ask_labels
from pipeline import HERE, field_name, load_settings, prepare, read_document, reasons
from schemas import fields
from voting import READINGS, candidates, readings
from voting2 import Voter2, candidates2


def load_settings2(folder=HERE):
    """(settings of pipeline.py, which decide where to zoom; the final checker, version 2)"""
    s = json.loads((Path(folder) / "voter2_settings.json").read_text(encoding="utf-8"))
    return load_settings(folder), Voter2(s["mean"], s["scale"], s["weights"], s["bias"], s["accept_at"], s["abstain_below"])


def label_reasons(r):
    out = []
    if r["label_missing"]:
        out.append("Patram found no printed label for this field.")
    elif r["label_of_other_field"]:
        out.append("The label printed next to it belongs to another field.")
    elif r["label_differs"]:
        out.append("The label printed next to it is a different one.")
    if r["receipt_sum_bad"]:
        out.append("It does not fit the sums on the receipt.")
    return out


def read_answers2(kind, answers, voter):
    """Decide every field from Patram's saved answers. `answers` holds all readings and the label check."""
    options, given, out = candidates2(kind, answers, answers, answers["check"]), readings(kind, answers, answers), []
    for key in fields(kind):
        record, p = voter.best(options[key])
        decision = voter.decide(record, p)
        said = {way: given[way][key] for way in READINGS if key in given[way]}
        why = ["Patram found nothing readable for this field."]
        if record:
            why, extra = reasons(kind, record, said, decision), label_reasons(record) if decision != "accept" else []
            why = extra + [w for w in why if not (extra and w.startswith("The rest of the page"))]
        out.append({"key": key, "field": field_name(key), "value": None if record is None else str(record["raw"]),
                    "decision": decision, "chance": round(p, 4), "readings": len(said), "why": why})
    return out


def read_document2(image, kind, ask, settings=None, tell=lambda text: None):
    """Ask Patram everything about one page. Returns (fields with decisions, Patram's answers)."""
    first, voter = settings or load_settings2()
    answers = read_document(image, kind, ask, first, tell)[1]
    tell("Checking which label belongs to each value")
    raws = [r["raw"] for options in candidates(kind, answers, answers).values() for r in options]
    answers["check"] = ask_labels(prepare(image), kind, raws, ask)
    return read_answers2(kind, answers, voter), answers
