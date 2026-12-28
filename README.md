# Zero silent errors with Patram 1.5

Patram 1.5 reads a document. My checker then decides for every field: **accept** the value, **send it to a person**, or **report that it could not be read**. Built for Track 3 of the Patram Innovision Hackathon by BharatGen.

On 100 real receipts that nobody had looked at before, the wrong values it lets through fall from **63 to 10**. On my own 100 test documents they fall from **227 to 6**, and **99.5%** of the values it accepts are right.

![Accuracy of accepted answers against the share of fields held back](results/chart.png)

- [Two-page write-up](writeup/writeup.pdf), including what still goes wrong
- [Example pages, open in your browser](https://htmlpreview.github.io/?https://github.com/muhyudheen/patram-zero-silent-errors/blob/main/demo/index.html), or download [`demo/index.html`](demo/index.html) and open it

## Reproduce the results

You need Python 3.11 or newer. No GPU and no model download: this works from Patram's saved answers and takes about a minute.

```
pip install -r requirements.txt
python reproduce.py
```

It checks that the locked files are unchanged, fits the checkers on the practice documents, scores every test, and says whether each printout is identical to the one I submitted ([version 2](results/version2_report.txt), [version 1](results/final_report.txt), [CORD with version 1](results/cord_report.txt)).

A **silent error** is a wrong value that was accepted, so nobody would check it.

### Main result: 100 new receipts

Real receipts from CORD's training part, picked at random. I [published the rules](results/new_test_rules.md) and locked the checker before scoring them, and scored them once.

| New test, 600 fields | Accuracy of accepted | Silent errors | Accepted | To a person | Not reported |
|---|---|---|---|---|---|
| Accept everything | 85.0% | 63 | 70.0% | 0.0% | 30.0% |
| Two readings agree | 93.1% | 25 | 60.0% | 10.0% | 30.0% |
| Patram's confidence only | 94.3% | 12 | 35.0% | 35.0% | 30.0% |
| Two readings agree, plus confidence | 97.0% | 7 | 39.5% | 30.5% | 30.0% |
| My checker, version 1 | 94.4% | 19 | 56.7% | 4.8% | 38.5% |
| Version 1 with more practice pages | 96.3% | 11 | 50.0% | 12.0% | 38.0% |
| **My checker, version 2** | **96.8%** | **10** | **52.8%** | **7.3%** | **39.8%** |

This is still 3.2% errors, so my 1% target is missed on this kind of page. The strictest simple rule makes 7 errors, but accepts far less and sends four times as many fields to a person. If both accept the same share, it makes 11 errors and mine 10, and it still sends more than twice as many to a person. Most of the gain over version 1 comes from practising on more real pages; the new signals add a little on top.

Seven of the 10 errors are values for which CORD has no label. In all seven the field is "cash amount paid", and the label Patram copied for it names a card or e-wallet, such as "CIMB VISA": the amount is right, but it was not cash.

### My 100 test documents

40 generated documents in three conditions, and 60 real receipts from SROIE's test part. I had already seen the results of version 1 here, so for version 2 this is a check and not fresh evidence.

| 1,710 fields | Accuracy of accepted | Silent errors | Accepted | To a person | Not reported |
|---|---|---|---|---|---|
| Accept everything | 86.2% | 227 | 96.1% | 0.0% | 3.9% |
| Two readings agree | 94.5% | 80 | 84.6% | 11.5% | 3.9% |
| Patram's confidence only | 98.9% | 9 | 46.1% | 49.9% | 3.9% |
| Two readings agree, plus confidence | 99.8% | 2 | 59.5% | 36.5% | 3.9% |
| My checker, version 1 | 98.6% | 19 | 79.2% | 6.1% | 14.6% |
| **My checker, version 2** | **99.5%** | **6** | **72.1%** | **12.2%** | **15.7%** |

If the best simple rule accepts the same share as version 2, it makes 10 errors and mine 6.

## How it works

1. **Two first readings:** all fields as JSON, then again as a list, in other words and in reverse order.
2. **Inspection:** for each label, Patram says whether the space is OK, blank, crossed out or unclear, what is written there, and in which part of the page.
3. **Zoom:** doubtful fields are read again from an enlarged half of the page.
4. **Label check (new in version 2):** Patram names the printed label of each field and, separately, the label printed next to each value. If the value belongs to the field, both answers match. This needs no word list, so it works in other languages.
5. **Decision:** a small logistic regression scores every value Patram offered, using token confidence, agreement, labels, sums, formats and the rest of the page. A total that contradicts its own parts is never accepted without a person.

Patram does all the reading. The checker sees only Patram's answers and token probabilities.

## Try it on your own document

The live demo runs Patram on Kaggle's free GPUs.

1. On Hugging Face, get access to [Patram1.5-7B](https://huggingface.co/bharatgenai/Patram1.5-7B) and make a read token.
2. On Kaggle, upload `data/patram_demo_dataset.zip` as a dataset named `patram-demo-2`.
3. Import `notebooks/04_demo.ipynb`. Choose **GPU T4 x2**, turn **Internet On**, add the `patram-demo-2` dataset, and add your token as a secret named `HF_TOKEN`.
4. Choose **Run All**, wait about 5 minutes for Patram to load, and use the form at the bottom.

Pick a document type, or choose "Something else" and type the names of the fields you want. A page takes from half a minute to two minutes. Please use public or invented documents only. I ran this notebook on Kaggle with version 1. The version 2 code is tested on Patram's saved answers, but not yet in a live run.

## How I got here, including a mistake

- **Version 1** was locked on 25 Dec 2026 and scored on my 100 test documents.
- **CORD test receipts.** I then scored version 1 on the 100 receipts of [CORD](https://huggingface.co/datasets/naver-clova-ix/cord-v2)'s test part, with rules written beforehand ([evaluate_cord.py](evaluate_cord.py)): 71 silent errors became 18. In 11 of the first 15 errors I looked at, Patram had taken an amount from the wrong line, for example the total as a subtotal that is not printed. That is why version 2 checks labels. Version 2 was not scored on these 100.
- **A correction.** 100 of the first 202 practice documents were from SROIE's *test* part. They were not in my final test, but fitting on a benchmark's test data is against the hackathon rules, and my notes wrongly said they were only used to measure. I removed them and fitted version 1 again: 19 silent errors instead of 14 (CORD: 18 instead of 15). All numbers here are the corrected ones; the first ones are in [results/before_fix](results/before_fix).
- **Version 2** practises on 322 documents: 72 generated ones, 100 receipts from SROIE's training part and 150 from CORD's training part, half of them damaged by me.

## What is in here

| Path | What it is |
|---|---|
| `reproduce.py` | The one command that prints every result |
| `evaluate2.py` | Version 2: the new test and my 100 test documents |
| `evaluate.py`, `evaluate_cord.py` | Version 1: my 100 test documents and the CORD test part |
| `src/` | Prompts, scoring, checker, live pipeline, document generator |
| `notebooks/` | The Kaggle notebooks that ran Patram, 02 to 07. They say "send to Claude" where the next step used the output file |
| `data/docs`, `data/fresh` | My 120 generated documents, each in three conditions, with correct answers |
| `data/*.jsonl` | Patram's saved answers with the probability of every token |
| `results/` | Printout, metrics, every single decision, chart, hashes of the frozen files |
| `results/first_round/` | An earlier round with a first version of the checker. Its generated pages later became practice documents |
| `make_kaggle_datasets.py` | Builds the Kaggle datasets for notebooks 02 and 03 |
| `tests/` | Run with `python -m pytest` |

Patram ran at commit `02bef1fe` in float16 on two T4 GPUs.

## Credits and licences

The code is MIT, my generated documents are CC BY 4.0. Receipts come from ICDAR 2019 SROIE and CORD; their photos are not copied here. Details are in [SOURCES.md](SOURCES.md). [Patram1.5-7B](https://huggingface.co/bharatgenai/Patram1.5-7B) is by BharatGen, Apache 2.0. The code and texts were written with the help of Claude, an AI assistant; every reading of a document is by Patram.
