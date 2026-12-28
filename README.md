# Zero silent errors with Patram 1.5

Patram 1.5 reads a document. Our checker then decides for every field: **accept** the value, **send it to a person**, or **report that it could not be read**. Built for Track 3 of the Patram Innovision Hackathon by BharatGen.

On 100 documents kept for the final test (1,710 fields), wrong values let through fall from **227 to 19**. Of the values we accept, **98.6% are right**, and 6.1% of fields go to a person. On a [second benchmark](#a-second-benchmark-cord) of a new kind, they fall from 71 to 18, and 94.3% are right.

![Accuracy of accepted answers against the share of fields held back](results/chart.png)

- [Two-page write-up](writeup/writeup.pdf), including what still goes wrong
- [Example pages](demo/index.html): download the `demo` folder and open `index.html` in a browser

## Reproduce the results

You need Python 3.11 or newer. No GPU and no model download: this works from Patram's saved answers and takes under a minute.

```
pip install -r requirements.txt
python reproduce.py
```

It checks that the frozen files are unchanged, fits the checker on the practice documents, scores the final test, prints every table, and says whether the printout is identical to [the one we submitted](results/final_report.txt).

| Final test, 1,710 fields | Accuracy of accepted | Silent errors | Accepted | To a person | Not reported |
|---|---|---|---|---|---|
| Accept everything | 86.2% | 227 | 96.1% | 0.0% | 3.9% |
| Two readings agree | 94.5% | 80 | 84.6% | 11.5% | 3.9% |
| Patram's confidence only | 98.6% | 13 | 54.6% | 41.5% | 3.9% |
| Two readings agree, plus confidence | 99.5% | 6 | 70.1% | 26.0% | 3.9% |
| **Our checker** | **98.6%** | **19** | **79.2%** | **6.1%** | **14.6%** |

A **silent error** is a wrong value that was accepted, so nobody would check it.

## A correction we made after the test (28 Dec 2026)

Our first version of the checker practised on 202 documents. While checking our sources we found that 100 of them were receipts from the *test* part of SROIE. They were not in our final test, which uses 60 other receipts, but fitting on a benchmark's test part is against the hackathon rules, and our notes wrongly said they were only used to measure.

We took those 100 out, fitted the same checker again with the same 1% target, and changed nothing else. The final test got slightly worse: 19 silent errors instead of 14 (CORD: 18 instead of 15). All numbers here are the corrected ones. The first ones, with their file hashes, are kept in [results/before_fix](results/before_fix).

## Try it on your own document

The live demo runs Patram on Kaggle's free GPUs.

1. On Hugging Face, get access to [Patram1.5-7B](https://huggingface.co/bharatgenai/Patram1.5-7B) and make a read token.
2. On Kaggle, upload `data/patram_demo_dataset.zip` as a dataset named `patram-demo`.
3. Import `notebooks/04_demo.ipynb`. Choose **GPU T4 x2**, turn **Internet On**, add the `patram-demo` dataset, and add your token as a secret named `HF_TOKEN`.
4. Choose **Run All**, wait about 5 minutes for Patram to load, and use the form at the bottom.

Pick a document type, or choose "Something else" and type the names of the fields you want. A page takes from half a minute to two minutes. Please use public or invented documents only.

## How it works

1. **Two first readings:** all fields as JSON, then again as a list, in other words and in reverse order.
2. **Inspection:** for each label, Patram says whether the space is OK, blank, crossed out or unclear, what is written there, and in which part of the page.
3. **Zoom:** doubtful fields are read again from an enlarged half of the page.
4. **Decision:** a small logistic regression scores every value Patram offered, using token confidence, agreement, sums, formats and the rest of the page. A total that contradicts its own parts is never accepted without a person.

Patram does all the reading. The checker sees only Patram's answers and token probabilities.

## A second benchmark: CORD

We wrote the rules for scoring 100 [CORD](https://huggingface.co/datasets/naver-clova-ix/cord-v2) receipts from Indonesia before Patram had read any of them. They are at the top of [evaluate_cord.py](evaluate_cord.py), with hashes in `results/frozen_cord.txt`. The checker is not fitted on CORD in any way. We scored it once, and once more after the correction above.

| CORD, 600 fields | Accuracy of accepted | Silent errors | Accepted | To a person | Not reported |
|---|---|---|---|---|---|
| Accept everything | 82.2% | 71 | 66.7% | 0.0% | 33.3% |
| Two readings agree | 91.9% | 27 | 55.5% | 11.2% | 33.3% |
| Patram's confidence only | 91.1% | 19 | 35.5% | 31.2% | 33.3% |
| Two readings agree, plus confidence | 96.8% | 9 | 47.5% | 19.2% | 33.3% |
| **Our checker** | **94.3%** | **18** | **52.3%** | **4.3%** | **43.3%** |

Silent errors fall from 71 to 18, but this misses our 1% target clearly, and here the strictest simple rule does better on errors: 9, while accepting almost as much. Its price is sending more than four times as many fields to a person.

CORD has no label for 264 of the 600 fields, often because the receipt does not print them. Any value accepted there counts as an error, and 15 of our 18 are of this kind. On the 336 labelled fields, 99.0% of accepted values are right (3 errors), but accepting everything is almost as good there (98.8%). So the hard part of CORD is noticing that something is *not* on the page.

We looked at the first 15 of these receipts afterwards. In 11, Patram took a printed amount from the wrong line, for example the total as the subtotal. One is a misread digit. In three, the accepted value is printed on the receipt but not labelled; we still count them as errors, because the rules were fixed. The full printout is in [results/cord_report.txt](results/cord_report.txt).

## What is in here

| Path | What it is |
|---|---|
| `reproduce.py` | The one command that prints every result |
| `evaluate.py`, `evaluate_cord.py` | The final test and the CORD test |
| `src/` | Prompts, scoring, checker, live pipeline, document generator |
| `notebooks/` | The Kaggle notebooks that ran Patram, 02 to 07. They say "send to Claude" where the next step used the output file |
| `data/docs`, `data/fresh` | Our 120 generated documents, each in three conditions, with correct answers |
| `data/*.jsonl` | Patram's saved answers with the probability of every token |
| `results/` | Printout, metrics, every single decision, chart, hashes of the frozen files |
| `results/first_round/` | An earlier round with a first version of the checker. Those pages later became practice documents |
| `make_kaggle_datasets.py` | Builds the Kaggle datasets for notebooks 02 and 03 |
| `tests/` | Run with `python -m pytest` |

Patram ran at commit `02bef1fe` in float16 on two T4 GPUs.

## Credits and licences

The code is MIT, our generated documents are CC BY 4.0. Receipts come from ICDAR 2019 SROIE and CORD; their photos are not copied here. Details are in [SOURCES.md](SOURCES.md). [Patram1.5-7B](https://huggingface.co/bharatgenai/Patram1.5-7B) is by BharatGen, Apache 2.0. The code and texts were written with the help of Claude, an AI assistant; every reading of a document is by Patram.
