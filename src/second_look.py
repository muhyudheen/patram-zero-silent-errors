"""The second look: Patram checks its own reading, then re-reads doubtful fields from a zoomed-in part of the page.

Step 1, "inspect" (one question per page): for every field, is the space printed, blank, crossed out or unclear,
        what exactly is written there, and in which part of the page is it?
Step 2, "zoom" (one question per doubtful field): cut out that part of the page, enlarge it, ask for that one field.
"""
import json
import re

from PIL import Image

from schemas import SCHEMAS, fields, normalise

STATES = ("OK", "BLANK", "CROSSED", "UNCLEAR")
PARTS = {"TOP": (0.0, 0.5), "MIDDLE": (0.25, 0.75), "BOTTOM": (0.5, 1.0)}
NOT_HERE = "NOT HERE"
DOUBT = (0.05, 0.95)  # below: hopeless, above: fine (measured on the calibration pages)

RULES = """STATE is one word:
OK = the value can be read clearly
BLANK = nothing is written in the space for this label
CROSSED = some text in this space is struck out
UNCLEAR = something is there but not every character can be read
TEXT is exactly what is written in the space for this label. Leave out struck-out text. Never use a value that belongs to another label. Write - if there is nothing.
PART is TOP, MIDDLE or BOTTOM: the third of the page where this label is."""


def prompt_inspect(doc_type, style):
    """Two wordings of the same question; the notebook's pilot keeps whichever Patram follows better."""
    name, spec = SCHEMAS[doc_type]
    items = "\n".join(f"{i}. {desc}" for i, (_, desc) in enumerate(spec.values(), 1))
    start = f"Check this {name} like a careful proofreader. For each item below, find its own label on the page and look only at the space for that label.\n{items}\n\n"
    if style == "lines":
        return start + f"Answer with one line per item, in this form:\nnumber | STATE | TEXT | PART\n{RULES}"
    return start + f'Answer as JSON, in this form:\n{{"1": ["STATE", "TEXT", "PART"], "2": ["STATE", "TEXT", "PART"]}}\n{RULES}'


def parse_inspect(doc_type, style, answer):
    """{key: (state, text, part)}. Items Patram skipped or garbled are left out."""
    if style == "lines":
        found = {}
        for line in answer.splitlines():
            m = re.match(r"\s*\|?\s*(\d{1,2})\s*[.):|]\s*(.*)", line)
            if m:
                found[m[1]] = [c.strip() for c in m[2].strip().strip("|").split("|")]
    else:
        start, end = answer.find("{"), answer.rfind("}")
        try:
            found = json.loads(answer[start:end + 1], strict=False) if start >= 0 else {}
        except json.JSONDecodeError:  # one bad item should not cost us the others
            found = {n: re.findall(r'"((?:[^"\\]|\\.)*)"', body) for n, body in re.findall(r'"(\d{1,2})"\s*:\s*\[([^\]]*)\]', answer)}
    out = {}
    for i, key in enumerate(fields(doc_type), 1):
        cells = found.get(str(i)) if isinstance(found, dict) else None
        if not isinstance(cells, list) or len(cells) < 2:
            continue
        cells = ["" if c is None else str(c) for c in cells]
        state = re.sub(r"[^A-Z]", "", cells[0].upper())
        if state not in STATES:
            continue
        last = re.sub(r"[^A-Z]", "", cells[-1].upper())
        part = last if len(cells) > 2 and last in PARTS else None
        out[key] = (state, " | ".join(cells[1:-1] if part else cells[1:]), part)
    return out


def needs_zoom(doc_type, record, probability, seen):
    """Look again if the checker is unsure, or if the inspection does not match what Patram read the first time."""
    state, text, _ = seen or (None, None, None)
    now = None if state == "BLANK" else normalise(doc_type, record["key"], text)
    if record["value"] is None:  # nothing was read the first time: look again only if there is something to see
        return now is not None
    if DOUBT[0] < probability < DOUBT[1]:
        return True
    if seen is None:
        return False
    return probability >= DOUBT[1] and (state != "OK" or now != record["value"])


def zoom(image, part):
    """That half of the page, enlarged. Patram shrinks a full page slightly, so this shows it more detail."""
    top, bottom = PARTS[part]
    piece = image.crop((0, int(top * image.height), image.width, int(bottom * image.height)))
    factor = min(2.0, 2400 / max(piece.size))
    return piece.resize((round(piece.width * factor), round(piece.height * factor)), Image.LANCZOS) if factor > 1 else piece


def prompt_zoom(doc_type, key):
    name, spec = SCHEMAS[doc_type]
    return (f"This is an enlarged part of a page from a {name}. What is written for this label: {spec[key][1]}?\n"
            "Answer with the value only, exactly as written.\n"
            "If the space for this label is empty, answer BLANK. Do not use a value that belongs to another label.\n"
            "If some text is struck out, leave it out and give only the text that is not struck out.\n"
            "If any character cannot be read, answer UNREADABLE.\n"
            f"If this label is not in this part of the page, answer {NOT_HERE}.")


def is_not_here(answer):
    return re.sub(r"[^A-Z]", "", answer.upper()) == "NOTHERE"


def parts_to_try(part):
    """Start where Patram said the label is. If it is not there, try one other half."""
    return {"TOP": ["TOP", "BOTTOM"], "BOTTOM": ["BOTTOM", "TOP"], "MIDDLE": ["MIDDLE", "TOP"]}.get(part, ["TOP", "BOTTOM"])
