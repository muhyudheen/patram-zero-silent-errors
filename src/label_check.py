"""The label check: does a value really belong to its label?

Our main mistake is a real value taken from the wrong line, e.g. the total reported as a subtotal that is not printed.
Two more questions per page, neither of which says what we already think:
  labels: "what is printed as the label of the subtotal, if anything?"      (field -> label)
  values: "what is the label printed next to 20.000?"                       (value -> label)
If the value belongs to the field, both answers name the same label. This needs no word list, so it works in any language.
"""
import re

from schemas import SCHEMAS, fields

LONGEST = 60  # longer values are addresses and the like, which have no label


def prompt_labels(doc_type):
    name, spec = SCHEMAS[doc_type]
    items = "\n".join(f"{i}. {desc}" for i, (_, desc) in enumerate(spec.values(), 1))
    return (f"Look at the printed labels on this {name}. For each item below, copy the label that is printed on the page for it, "
            "exactly as printed and in its own language. Give the label only, not the value.\n"
            "If the page has no label for an item, write NONE. Do not use the label of another item.\n"
            f"{items}\n\nAnswer with one line per item, in this form:\nnumber | LABEL")


def values_to_ask(raws):
    """The different values to ask about, in an order that does not give away the fields."""
    texts = {" ".join(str(r).split()) for r in raws if r is not None}
    return sorted(t for t in texts if t and len(t) <= LONGEST)


def prompt_values(doc_type, values):
    items = "\n".join(f"{i}. {v}" for i, v in enumerate(values, 1))
    return (f"Find each of these values on this {SCHEMAS[doc_type][0]} and copy the label printed for it: the words on the same line, "
            "or directly above it, that say what the value is.\n"
            "Copy the label exactly as printed. If a value is printed in more than one place, write every label, separated by ;\n"
            f"If a value is not on the page, write NOT FOUND.\n{items}\n\nAnswer with one line per value, in this form:\nnumber | LABEL")


def parse_lines(answer, count):
    """{0-based item: text after the number}. Items Patram skipped are left out."""
    out = {}
    for line in answer.splitlines():
        m = re.match(r"\s*\|?\s*(\d{1,2})\s*[.):|]\s*(.*)", line)
        if m and 1 <= int(m[1]) <= count:
            out.setdefault(int(m[1]) - 1, m[2].strip().strip("|").strip())
    return out


def ask_labels(image, doc_type, raws, ask):
    """Both questions about one page, with the values we asked about."""
    values = values_to_ask(raws)
    return {"labels": ask(image, prompt_labels(doc_type), 40 * len(fields(doc_type)) + 40),
            "asked": values, "values": ask(image, prompt_values(doc_type, values), 50 * len(values) + 40) if values else None}
