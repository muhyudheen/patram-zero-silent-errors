"""From one page image to a decision for every field. Used by the demo; it follows the same steps as our evaluation.

`ask(image, prompt, max_new_tokens)` is the only thing that touches Patram, so tests can replace it.
"""
import json
import re
from pathlib import Path

from PIL import ImageOps

from checker import Checker, contradicted_total, read_page
from schemas import SCHEMAS, fields, prompt_json, prompt_list
from second_look import is_not_here, needs_zoom, parse_inspect, parts_to_try, prompt_inspect, prompt_zoom, zoom
from voting import READINGS, Voter, candidates, readings

HERE = Path(__file__).parent
SHORT = {"gstin": "GSTIN", "hsn": "HSN", "pin": "PIN", "cgst": "CGST", "sgst": "SGST"}
MAX_SIDE = 1754  # the size of the pages we measured on


def load_settings(folder=HERE):
    """(first-look checker that decides where to zoom, final checker)"""
    build = lambda kind, name: (lambda s: kind(s["mean"], s["scale"], s["weights"], s["bias"], s["accept_at"], s["abstain_below"]))(
        json.loads((Path(folder) / name).read_text(encoding="utf-8")))
    return build(Checker, "checker_settings.json"), build(Voter, "voter_settings.json")


def field_name(key):
    words = [SHORT.get(w, w) for w in key.split("_")]
    return " ".join([words[0][:1].upper() + words[0][1:], *words[1:]])


def guess_kind(name):
    """What sort of value a field asked for in plain words should hold."""
    words = set(re.findall(r"[a-z]+", name.lower()))
    if words & {"date", "dob", "birthday"}:
        return "date"
    if words & {"number", "no", "id", "code", "gstin", "pan", "pin", "pincode", "account", "phone", "mobile", "registration"}:
        return "id"
    if words & {"amount", "total", "price", "charge", "charges", "tax", "income", "salary", "balance", "units", "reading", "quantity",
                "qty", "rate", "fee", "fees", "marks", "age", "cgst", "sgst", "igst", "discount", "cost", "weight"}:
        return "number"
    return "name" if "name" in words else "text"


def custom_type(document, wanted):
    """Add a document type made of fields typed by the user, e.g. ("school certificate", ["student name", "total marks"])."""
    spec = {}
    for name in wanted:
        name = " ".join(str(name).split())
        key = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
        if key and key not in spec:
            spec[key] = (guess_kind(name), name)
    if not spec:
        raise ValueError("Type at least one field to read.")
    SCHEMAS["custom"] = (" ".join(document.split()) or "document", spec)
    return "custom"


def prepare(image):
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    return image


def reasons(kind, record, given, decision):
    """Plain-language reasons, strongest first."""
    out = []
    if contradicted_total(record):
        out.append("This total does not match the other amounts on the page.")
    elif record["check_failed"]:
        out.append("It does not fit with the other values on the page.")
    if record["bad_format"]:
        out.append("It does not look like a real value for this field.")
    others = list(dict.fromkeys(str(raw) for value, raw, _ in given.values() if value not in (None, record["value"])))
    if others:
        out.append("Another reading gave: " + ", ".join(others[:3]) + ".")
    empty = sum(value is None for value, _, _ in given.values())
    if empty:
        out.append(f"{empty} of {len(given)} readings found nothing readable here.")
    support = [sure for value, _, sure in given.values() if value == record["value"]]
    if decision != "accept" and support and min(support) < 0:  # under 50% for its least certain part
        out.append("Patram was unsure of at least one character.")
    if not out:
        out.append(f"All {len(given)} readings agree." if decision == "accept" else "The rest of the page was hard to read.")
    if decision == "accept" and record["check_passed"]:
        out.append("It fits the other amounts on the page.")
    return out


def read_answers(kind, first, second, voter):
    """Decide every field from Patram's saved answers."""
    options, given = candidates(kind, first, second), readings(kind, first, second)
    out = []
    for key in fields(kind):
        record, p = voter.best(options[key])
        decision = voter.decide(record, p)
        said = {way: given[way][key] for way in READINGS if key in given[way]}
        out.append({"key": key, "field": field_name(key), "value": None if record is None else str(record["raw"]),
                    "decision": decision, "chance": round(p, 4), "readings": len(said),
                    "why": reasons(kind, record, said, decision) if record else ["Patram found nothing readable for this field."]})
    return out


def read_document(image, kind, ask, settings=None, tell=lambda text: None):
    """Ask Patram everything about one page. Returns (fields with decisions, Patram's answers)."""
    checker, voter = settings or load_settings()
    image = prepare(image)
    tell("First reading")
    first = {"json": ask(image, prompt_json(kind), 600)}
    tell("Second reading, asked in a different way")
    first["list"] = ask(image, prompt_list(kind), 400)
    tell("Inspecting its own reading")
    second = {"style": "lines", "inspect": ask(image, prompt_inspect(kind, "lines"), 800), "zoom": {}}
    seen = parse_inspect(kind, "lines", second["inspect"]["answer"])
    records = read_page(kind, first)
    doubtful = [r["key"] for r, p in zip(records, checker.probability(records)) if needs_zoom(kind, r, p, seen.get(r["key"]))]
    for n, key in enumerate(doubtful, 1):
        tell(f"Zooming in on doubtful field {n} of {len(doubtful)}: {field_name(key)}")
        tries = second["zoom"][key] = []
        for part in parts_to_try(seen[key][2] if key in seen else None):
            tries.append({"part": part, **ask(zoom(image, part), prompt_zoom(kind, key), 120)})
            if not is_not_here(tries[-1]["answer"]):
                break
    return read_answers(kind, first, second, voter), {**first, **second}
