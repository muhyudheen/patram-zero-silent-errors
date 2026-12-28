"""Shows one document and what we decided about each field, as HTML. Used by the demo page and the live notebook."""
import base64
import io
from html import escape

LABEL = {"accept": ("✓", "Accepted"), "review": ("?", "Check by hand"), "abstain": ("–", "Not reported")}
CSS = """
.pt{--ink:#1c2321;--soft:#5b6662;--line:#d9dedb;--bg:#fff;--yes:#17694a;--yes-bg:#e4f2ea;--ask:#8a5200;--ask-bg:#fcefd6;--no:#4b5557;--no-bg:#e9edec;--bad:#a3261d;
 color:var(--ink);background:var(--bg);font:15px/1.45 "Segoe UI",system-ui,sans-serif;display:grid;grid-template-columns:minmax(260px,5fr) minmax(340px,6fr);gap:28px;align-items:start}
.pt *{box-sizing:border-box}
.pt .page{position:sticky;top:12px;max-height:88vh;overflow:auto;border:1px solid var(--line);background:#f1f3f2}
.pt .page img{display:block;width:100%;height:auto;cursor:zoom-in}.pt .page.big img{width:210%;max-width:none;cursor:zoom-out}
.pt .sum{display:flex;gap:10px;margin:0 0 6px;padding:0;list-style:none}
.pt .sum li{flex:1;padding:10px 12px;border-radius:6px}.pt .sum b{display:block;font-size:26px;line-height:1.1;font-variant-numeric:tabular-nums}
.pt .accept{background:var(--yes-bg);color:var(--yes)}.pt .review{background:var(--ask-bg);color:var(--ask)}.pt .abstain{background:var(--no-bg);color:var(--no)}
.pt .row{display:grid;grid-template-columns:150px 1fr auto;gap:4px 14px;padding:11px 0;border-bottom:1px solid var(--line);align-items:start}
.pt .name{color:var(--soft)}.pt .val{font-weight:600;overflow-wrap:anywhere}.pt .val.none{font-weight:400;color:var(--soft)}
.pt .why{grid-column:2/4;color:var(--soft);font-size:13px}
.pt .tag{border-radius:99px;padding:2px 11px 3px;font-size:13px;font-weight:600;white-space:nowrap}
.pt .truth{display:none;grid-column:2/4;font-size:13px;font-weight:600}.pt.show .truth{display:block}.pt .truth.bad{color:var(--bad)}.pt .truth.good{color:var(--yes)}
@media(max-width:820px){.pt{grid-template-columns:1fr}.pt .page{position:static;max-height:60vh}.pt .row{grid-template-columns:1fr auto}.pt .name{grid-column:1/3}.pt .why,.pt .truth{grid-column:1/3}}
"""


def data_uri(image, side=1400):
    small = image.copy()
    small.thumbnail((side, side))
    buffer = io.BytesIO()
    small.save(buffer, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def truth_line(row):
    """Only for our own test pages, where the correct value is known: what would have happened without the checker?"""
    right = row["truth"] is not None and row["correct"]
    actual = "The field is empty or covered on the page." if row["truth"] is None else f"Correct value: {row['truth']}."
    if row["value"] is None:
        return "good" if row["truth"] is None else "", actual
    if right:
        return ("good" if row["decision"] == "accept" else ""), actual + ("" if row["decision"] == "accept" else " Patram had it right.")
    return ("bad", actual + " This mistake got through.") if row["decision"] == "accept" else ("good", actual + " Mistake stopped.")


def render(rows, picture, alt="Document page", with_css=True):
    """`rows` come from pipeline.read_answers. If they also have `truth` and `correct`, a line with the correct value is added."""
    count = {d: sum(r["decision"] == d for r in rows) for d in LABEL}
    summary = "".join(f'<li class="{d}"><b>{count[d]}</b>{LABEL[d][1]}</li>' for d in LABEL)
    body = []
    for r in rows:
        icon, word = LABEL[r["decision"]]
        why = " ".join(r["why"])
        if r["decision"] == "abstain":
            value = '<span class="val none">Could not be read reliably</span>'
            if r["value"] is not None:
                why = f"Patram's guess was “{r['value']}”. {why}"
        else:
            value = f'<span class="val">{escape(r["value"])}</span>'
        extra = ""
        if "truth" in r:
            kind, text = truth_line(r)
            extra = f'<span class="truth {kind}">{escape(text)}</span>'
        body.append(f'<div class="row"><span class="name">{escape(r["field"])}</span>{value}<span class="tag {r["decision"]}">{icon} {word}</span>'
                    f'<span class="why">{escape(why)}</span>{extra}</div>')
    style = f"<style>{CSS}</style>" if with_css else ""
    return (f'{style}<div class="pt"><div class="page" onclick="this.classList.toggle(\'big\')"><img src="{picture}" alt="{escape(alt)}"></div>'
            f'<div><ul class="sum">{summary}</ul>{"".join(body)}</div></div>')
