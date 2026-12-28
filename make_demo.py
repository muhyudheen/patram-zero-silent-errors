"""Builds demo/index.html from saved answers of the final test. No GPU needed: python make_demo.py"""
import base64
import json
import shutil
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))
from pipeline2 import load_settings2, read_answers2
from report import CSS, render
from schemas import score

PICKS = [
    ("doc120_clean.jpg", "Clean phone bill", "An easy page. Patram reads every field, and the checker accepts them all."),
    ("doc120_severe.jpg", "The same bill, blurred", "Now the page is ruined. Patram still gives confident-looking values, and nearly all are invented. The checker reports none of them."),
    ("doc104_clean.jpg", "A total that doesn't add up", "Patram reads the page correctly, but the printed total does not match the charges. A person should look before anyone pays it."),
    ("doc125_severe.jpg", "Stained application form", "Four fields are covered by stains. They are reported as unreadable and the handwriting around them is still used."),
    ("doc114_severe.jpg", "Low-quality scan", "Some fields survive and some do not, so the checker decides field by field."),
    ("doc113_clean.jpg", "A mistake it misses", "The invoice number is blank here. Patram borrows the “Invoice Details” number below it in every reading, so the checker is fooled."),
]
STYLE = """
body{margin:0;background:#f6f8f7;color:#1c2321;font:16px/1.5 "Segoe UI",system-ui,sans-serif}
main{max-width:1240px;margin:0 auto;padding:36px 24px 72px}
h1{font-size:34px;line-height:1.15;margin:0 0 10px;letter-spacing:-.01em;text-wrap:balance}.lead{max-width:68ch;margin:0 0 26px;color:#46514d}
.score{display:flex;flex-wrap:wrap;gap:12px 44px;margin:0 0 30px;padding:18px 0;border:solid #d9dedb;border-width:1px 0}
.score div{max-width:270px;color:#46514d;font-size:14px}.score b{display:block;color:#1c2321;font-size:28px;line-height:1.2;font-variant-numeric:tabular-nums}
nav{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:20px}
nav button{font:inherit;font-size:15px;padding:8px 14px;border:1px solid #b9c2be;border-radius:6px;background:#fff;color:inherit;cursor:pointer}
nav button[aria-selected=true]{background:#1c2321;border-color:#1c2321;color:#fff}button:focus-visible,input:focus-visible{outline:3px solid #6aa88d;outline-offset:2px}
section{background:#fff;border:1px solid #d9dedb;padding:22px}section[hidden]{display:none}
.about{display:flex;flex-wrap:wrap;justify-content:space-between;gap:10px 30px;margin:0 0 20px}.about p{margin:0;max-width:66ch}
label{display:flex;gap:8px;align-items:center;cursor:pointer;font-size:15px;white-space:nowrap}footer{margin-top:26px;color:#5b6662;font-size:14px;max-width:80ch}
"""
SCRIPT = """
const tabs=[...document.querySelectorAll('nav button')],pages=[...document.querySelectorAll('section')];
const open=i=>{tabs.forEach((t,n)=>t.setAttribute('aria-selected',n===i));pages.forEach((p,n)=>p.hidden=n!==i)};
tabs.forEach((t,i)=>t.onclick=()=>open(i));
document.querySelectorAll('input').forEach(c=>c.onchange=()=>{document.querySelectorAll('input').forEach(o=>o.checked=c.checked);document.querySelectorAll('.pt').forEach(p=>p.classList.toggle('show',c.checked))});
"""


def main():
    labels = {r["image"]: r for r in json.loads((ROOT / "data/fresh/labels.json").read_text(encoding="utf-8"))}
    answers = {r["image"]: r for r in map(json.loads, (ROOT / "data/patram_second_look.jsonl").read_text(encoding="utf-8").splitlines())}
    checks = {r["image"]: r["check"] for r in map(json.loads, (ROOT / "data/patram_label_check.jsonl").read_text(encoding="utf-8").splitlines())}
    voter = load_settings2()[1]
    out = ROOT / "demo"
    if out.exists():
        shutil.rmtree(out)
    (out / "images").mkdir(parents=True)

    tabs, sections = [], []
    for n, (name, title, text) in enumerate(PICKS):
        label = labels[name]
        rows = read_answers2(label["type"], {**answers[name], "check": checks[name]}, voter)
        for r in rows:
            r["truth"] = label["truth"][r["key"]] if r["key"] not in label["unreadable"] else None
            r["correct"] = score(label["type"], r["key"], r["value"], r["truth"], r["truth"] is not None) == "correct"
        Image.open(ROOT / "data/fresh/images" / name).save(out / "images" / name, quality=82)
        tabs.append(f'<button role="tab" aria-selected="{str(n == 0).lower()}">{title}</button>')
        sections.append(f'<section role="tabpanel"{"" if n == 0 else " hidden"}><div class="about"><p>{text}</p><label><input type="checkbox">Show the correct values</label></div>'
                        + render(rows, f"images/{name}", title, with_css=False) + "</section>")

    m = json.loads((ROOT / "results/metrics2.json").read_text())
    (new_all, new), (old_all, old) = ((m[t]["Accept everything"], m[t]["Version 2"]) for t in ("new test", "final test, seen before"))
    html = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Zero silent errors with Patram 1.5</title><style>{STYLE}{CSS}</style><main>
<h1>A checker for Patram that says when it isn't sure</h1>
<p class="lead">Patram 1.5 reads each field up to four times and says which label belongs to each value. My checker then accepts the value, sends it to a person, or reports that it could not be read.</p>
<div class="score"><div><b>{new_all['silent_errors']} → {new['silent_errors']}</b>wrong values let through on 100 new real receipts ({new['fields']} fields)</div>
<div><b>{old_all['silent_errors']} → {old['silent_errors']}</b>on my 100 test documents ({old['fields']:,} fields), where {old['accuracy']:.1%} of accepted values are right</div>
<div><b>{old['review']:.1%}</b>of those fields go to a person. Another {old['abstain']:.1%} are reported as unreadable</div></div>
<nav role="tablist" aria-label="Example documents">{''.join(tabs)}</nav>{''.join(sections)}
<footer>These pages are from my final test set. They are generated documents: every name, number and amount is invented. The answers shown are Patram's real saved answers. Click a page to enlarge it.</footer>
</main><script>{SCRIPT}</script></html>"""
    # Put the pictures inside the page, so that it also works from a single link.
    for picture in (out / "images").iterdir():
        data = base64.b64encode(picture.read_bytes()).decode()
        html = html.replace(f'src="images/{picture.name}"', f'src="data:image/jpeg;base64,{data}"')
    (out / "index.html").write_text(html, encoding="utf-8")
    print(f"demo/index.html written with {len(PICKS)} documents, {sum(f.stat().st_size for f in out.rglob('*') if f.is_file()) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
