"""Builds the zip files that notebooks 02 and 03 need as Kaggle datasets. Notebooks 04 and 05 use data/patram_demo_dataset.zip."""
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent
SRC, DATA = ROOT / "src", ROOT / "data"
UNSEEN = ("income_certificate", "medical_certificate")  # the checker never learns from these, so only the final test has them


def write(name, files):
    with zipfile.ZipFile(DATA / name, "w", zipfile.ZIP_DEFLATED) as z:
        for inside, path in files.items():
            if isinstance(path, bytes):
                z.writestr(inside, path)
            else:
                z.write(path, inside)
    print(name, len(files), "files")


def main():
    labels = {f: json.loads((DATA / f / "labels.json").read_text(encoding="utf-8")) for f in ("docs", "fresh")}
    images = lambda folder, rows: {f"images/{r['image']}": DATA / folder / "images" / r["image"] for r in rows}
    write("patram_docs_dataset.zip", {"schemas.py": SRC / "schemas.py", "labels.json": DATA / "docs/labels.json", **images("docs", labels["docs"])})
    older = [r for r in labels["docs"] if r["type"] not in UNSEEN]
    write("patram_second_look_dataset.zip", {**{n: SRC / n for n in ("schemas.py", "checker.py", "second_look.py", "checker_settings.json")},
                                             "patram_answers.jsonl": DATA / "patram_answers.jsonl", "real_labels.json": DATA / "real_labels.json",
                                             "labels.json": json.dumps(older + labels["fresh"], ensure_ascii=False).encode("utf-8"),
                                             **images("docs", older), **images("fresh", labels["fresh"])})


if __name__ == "__main__":
    main()
