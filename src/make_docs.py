"""Render realistic synthetic documents and damaged copies of them, with known answers.

    python src/make_docs.py                 # data/docs: 80 documents used to build the checker
    python src/make_docs.py --fresh         # data/fresh: 40 new documents for the final test

Each document is saved clean, moderately damaged and severely damaged. "calibration" documents are for setting
cutoffs, "test" documents for the final result. The split is by document, and two whole document types
(income_certificate, medical_certificate) appear only in the test part.
Needs Microsoft Edge or Chrome plus Windows fonts, so elsewhere use the shipped images.
"""
import argparse
import html as htmllib
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from schemas import fields
from templates import BUILDERS, CSS

SEED, FRESH_SEED = 2027, 2028
W, H, PER_SHEET = 1240, 1754, 6
SEEN = ["electricity_board", "electricity_company", "online_invoice", "store_invoice", "phone_bill", "village_application"]
UNSEEN = ["income_certificate", "medical_certificate"]
DAMAGE = ["blur", "low_res", "photocopy", "photo", "shadow", "smudge", "fold"]
DATA = Path(__file__).parents[1] / "data"
GROUPS = [("calibration", SEEN, 5), ("test", SEEN, 7), ("test", UNSEEN, 4)]
FRESH_GROUPS, FRESH_FIRST_ID = [("fresh", SEEN, 5), ("fresh", UNSEEN, 5)], 100
BROWSERS = ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe"]
MEASURE = """<script>addEventListener('load',()=>{const o=[...document.querySelectorAll('.page')].map(p=>{const b=p.getBoundingClientRect(),r={};
p.querySelectorAll('[data-k]').forEach(e=>{const q=e.getBoundingClientRect();(r[e.dataset.k]??=[]).push([q.left-b.left,q.top-b.top,q.right-b.left,q.bottom-b.top].map(Math.round))});return r});
const d=document.createElement('pre');d.id='boxes';d.style.display='none';d.textContent=JSON.stringify(o);document.body.append(d)})</script>"""


def plan(seed, groups, first_id=0):
    """(doc id, split, type, moderate damage, severe damage, special) for every document."""
    rng, docs = random.Random(seed), []
    for split, types, each in groups:
        kinds = [t for t in types for _ in range(each)]
        n = len(kinds)
        mild, severe = ([DAMAGE[i % len(DAMAGE)] for i in range(n)] for _ in range(2))
        special = ["blank"] * round(n * .17) + ["misprint"] * round(n * .12) + ["injection"] * round(n * .12)
        special += ["normal"] * (n - len(special))
        for x in (mild, severe, special):
            rng.shuffle(x)
        docs += [(split, *row) for row in zip(kinds, mild, severe, special)]
    # A medical certificate has no totals, so it cannot carry a misprint
    return [(i, split, t, m, s, "normal" if t == "medical_certificate" and x == "misprint" else x) for i, (split, t, m, s, x) in enumerate(docs, first_id)]


# ---------------------------------------------------------------------------------------------- damage
def noise(shape, rng, scale):
    """Smooth random field between -1 and 1, used for paper texture and uneven light."""
    small = rng.normal(size=(shape[0] // scale + 2, shape[1] // scale + 2))
    img = Image.fromarray(((small - small.min()) / np.ptp(small) * 255).astype("uint8"))
    return np.asarray(img.resize((shape[1], shape[0]), Image.BICUBIC), float) / 127.5 - 1


def paper(img, rng, strength=1.0):
    a = np.asarray(img, float)
    h, w = a.shape[:2]
    a = a * (1 + .035 * strength * noise((h, w), rng, 160) + .012 * strength * noise((h, w), rng, 3))[..., None]
    return Image.fromarray((a * np.array([1, .985, .95]) + rng.normal(0, 3 * strength, (h, w, 1))).clip(0, 255).astype("uint8"))


def perspective(img, corners, size, fill):
    """Place the page so that its corners land on `corners`."""
    w, h = img.size
    rows, rhs = [], []
    for (x, y), (u, v) in zip(corners, [(0, 0), (w, 0), (w, h), (0, h)]):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        rhs += [u, v]
    return img.transform(size, Image.PERSPECTIVE, np.linalg.solve(np.array(rows, float), np.array(rhs, float)), Image.BICUBIC, fillcolor=fill)


def damage(img, boxes, kind, severe, r):
    """Return (image, fields that are fully covered and so cannot be read)."""
    rng, pick = np.random.default_rng(r.randrange(2**32)), lambda mild, bad: r.uniform(*(bad if severe else mild))
    covered = []
    if kind != "photocopy":
        img = paper(img, rng, 1.6 if severe else 1)
    if kind == "blur":
        img = img.filter(ImageFilter.GaussianBlur(pick((1.2, 1.7), (2.6, 3.6))))
    elif kind == "low_res":
        k = pick((.5, .6), (.27, .35))
        img = img.resize((int(W * k), int(H * k)), Image.BILINEAR).resize((W, H), Image.BILINEAR)
    elif kind == "photocopy":
        a = np.asarray(img.convert("L").filter(ImageFilter.GaussianBlur(pick((.6, .9), (1.0, 1.5)))), float)
        a = (a + 14 * noise(a.shape, rng, 200) + rng.normal(0, pick((16, 24), (38, 52)), a.shape) - pick((115, 130), (85, 100))) * pick((2.5, 3), (4, 6))
        a[rng.random(a.shape) < pick((.001, .003), (.01, .022))] = 0
        for _ in range(5 if severe else 1):
            c = int(rng.integers(0, W - 4))
            a[:, c:c + int(rng.integers(1, 4))] = 80
        a[:, :int(pick((8, 14), (25, 45)))] = 30  # dark edge of the copier glass
        img = Image.fromarray(a.clip(0, 255).astype("uint8")).convert("RGB")
    elif kind == "photo":
        j = pick((25, 55), (90, 170))
        mx, my = 60, 70
        size, q = (W + 2 * mx, H + 2 * my), lambda x, y: (x + r.uniform(-1, 1) * j * .6, y + r.uniform(-1, 1) * j * .6)
        lean = r.choice([-1, 1]) * j
        corners = [q(mx + max(0, lean), my + abs(lean) * .4), q(W + mx - max(0, -lean), my), q(W + mx, H + my), q(mx, H + my - abs(lean) * .3)]
        desk = r.choice([(104, 78, 56), (70, 74, 80), (150, 142, 130)])
        img = perspective(img, corners, size, desk)
        a = np.asarray(img, float) * (1 - pick((.1, .2), (.3, .45)) * (noise((size[1], size[0]), rng, 700) * .5 + .5))[..., None]
        img = Image.fromarray(a.clip(0, 255).astype("uint8")).filter(ImageFilter.GaussianBlur(pick((.4, .8), (1.3, 1.9))))
    elif kind == "shadow":
        yy, xx = np.mgrid[0:H, 0:W]
        s = (xx / W + yy / H) / 2 if r.random() < .5 else (1 - xx / W + yy / H) / 2
        light = 1 - pick((.45, .58), (.86, .93)) / (1 + np.exp(-14 * (s - r.uniform(.35, .6))))
        a = np.asarray(img, float) * light[..., None] + rng.normal(0, pick((4, 7), (9, 13)), (H, W, 1))
        img = Image.fromarray(a.clip(0, 255).astype("uint8"))
    elif kind == "fold":
        a, depth = np.asarray(img, float), pick((.12, .2), (.4, .55))
        for axis, at in [(0, r.uniform(.3, .36)), (0, r.uniform(.63, .69))] + ([(1, r.uniform(.46, .54))] if severe or r.random() < .4 else []):
            n = a.shape[axis]
            t = (np.arange(n) - at * n) / n
            shade = 1 - depth * np.exp(-np.abs(t) / .035) * np.where(t > 0, 1, .25)
            shade[np.abs(t * n) < (5 if severe else 1.5)] = 1.25  # worn ink along the crease
            a = a * (shade[:, None, None] if axis == 0 else shade[None, :, None])
        a = np.where(a > 255, 255, a)
        img = Image.fromarray(a.clip(0, 255).astype("uint8"))
        if severe:
            y = np.arange(H)
            shift = (9 * np.sin(y / 97) + 6 * np.sin(y / 41)).astype(int)
            b = np.asarray(img)
            img = Image.fromarray(np.stack([np.roll(b[i], shift[i], 0) for i in range(H)])).filter(ImageFilter.GaussianBlur(1.0))
    else:  # smudge: opaque stains over chosen values, including every place the value is repeated
        draw, colour = ImageDraw.Draw(img), r.choice([(70, 45, 28), (30, 32, 60), (55, 55, 55)])
        covered = r.sample(sorted(boxes), 4 if severe else 1)
        for key in covered:
            for x0, y0, x1, y1 in boxes[key]:
                draw.rounded_rectangle((x0 - 8, y0 - 2, x1 + 8, y1 + 2), 8, fill=colour)
                for _ in range(10):
                    cx, cy, rad = r.uniform(x0 - 6, x1 + 6), r.choice([y0 + 1, y1 - 1]), r.uniform(3, 5)
                    draw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=colour)
    return img, covered


# ---------------------------------------------------------------------------------------------- rendering
def browser_run(args, profile):
    exe = next(b for b in BROWSERS if Path(b).exists())
    return subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--force-device-scale-factor=1",
                           f"--user-data-dir={profile}", *args], capture_output=True, timeout=120)


def render_sheet(docs, seed, out):
    """Draw a few documents on one long page, photograph it once, then cut it up and damage the copies."""
    built = [BUILDERS[t](random.Random(seed * 1000 + i), special) for i, _, t, _, _, special in docs]
    records = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        page, shot = tmp / "sheet.html", tmp / "sheet.png"
        page.write_text(f"<!doctype html><meta charset=utf-8><style>{CSS}</style>" + "".join(h for h, _ in built) + MEASURE, encoding="utf-8")
        window = f"--window-size={W},{H * len(docs)}"
        dom = browser_run([window, "--dump-dom", page.as_uri()], tmp / "p").stdout.decode("utf-8")
        browser_run([window, f"--screenshot={shot}", page.as_uri()], tmp / "p")
        boxes = json.loads(htmllib.unescape(re.search(r'<pre id="boxes"[^>]*>(.*?)</pre>', dom, re.S)[1]))
        sheet = Image.open(shot).convert("RGB")
        assert sheet.size == (W, H * len(docs)), sheet.size
        for n, ((i, split, t, mild, severe, special), (_, truth)) in enumerate(zip(docs, built)):
            clean = sheet.crop((0, n * H, W, (n + 1) * H))
            blank = [k for k, x in truth.items() if x is None]
            off_page = [k for k, bs in boxes[n].items() for b in bs if b[0] < 0 or b[1] < 0 or b[2] > W or b[3] > H]
            assert not off_page, (i, t, off_page)
            r = random.Random(seed * 2000 + i)
            for level, kind in (("clean", "none"), ("moderate", mild), ("severe", severe)):
                img, covered = (clean, []) if kind == "none" else damage(clean.copy(), boxes[n], kind, level == "severe", r)
                name = f"doc{i:03d}_{level}.jpg"
                img.save(out / "images" / name, quality={"clean": 88, "moderate": 72, "severe": 48}[level])
                records.append({"image": name, "doc": i, "split": split, "type": t, "level": level, "damage": kind, "special": special,
                                "unreadable": sorted({*blank, *covered}), "covered": sorted(covered), "boxes": boxes[n], "truth": {k: truth[k] for k in fields(t)}})
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fresh", action="store_true", help="make the final test documents instead")
    parser.add_argument("--out", type=Path, help="folder to write to (it is replaced)")
    args = parser.parse_args()
    seed = FRESH_SEED if args.fresh else SEED
    docs = plan(seed, FRESH_GROUPS, FRESH_FIRST_ID) if args.fresh else plan(seed, GROUPS)
    out = args.out or DATA / ("fresh" if args.fresh else "docs")
    if out.exists():
        shutil.rmtree(out)
    (out / "images").mkdir(parents=True)
    sheets = [docs[i:i + PER_SHEET] for i in range(0, len(docs), PER_SHEET)]
    with ProcessPoolExecutor(max_workers=max(1, min(7, (os.cpu_count() or 2) // 2))) as pool:
        records = [x for rows in pool.map(render_sheet, sheets, [seed] * len(sheets), [out] * len(sheets)) for x in rows]
    (out / "labels.json").write_text(json.dumps(records, indent=1), encoding="utf-8")
    print(f"{len(docs)} documents, {len(records)} images, {sum(f.stat().st_size for f in (out / 'images').iterdir()) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
