# Rules for the second version, written before Patram read these pages

Written on 28 Dec 2026. The first version misses values taken from the wrong line. The second version adds:

1. **Label check** (`src/label_check.py`): Patram is asked for the label of each field, and for the label of each value. They should match.
2. **Receipt sums:** cash - total = change, and subtotal + tax + service = total.
3. **The same amount in two fields** as a warning sign.
4. **More practice pages:** 150 receipts from CORD's training part (75 of them damaged by us) and 70 from SROIE's training part.

**New test:** 100 other receipts from CORD's training part, 600 fields, listed in `data/cord_train_labels.json` as `new_test`. They were picked at random, and we have not looked at the photos or the answers.

- The second version, its features and its cutoff are decided on practice pages only, with documents kept whole in cross-validation. The target stays at most 1% errors among accepted answers.
- Scoring is the same as in `evaluate_cord.py`: all six fields count, and an accepted value without a label is a silent error.
- The new test is scored once, for the first version, the second version and the simple rules, and reported whatever it shows.
- The second version replaces the first only if it does better on the practice pages.
- Our final test and the 100 CORD test receipts have been seen already. Results of the second version on them will be marked as such.

Fingerprints (SHA-256):

    d5c618b2aeaea50863a6dbe45495167a96f55ef21b2055f0b23e2dcd3662cd7b *data/cord_train_labels.json
    7c465d06772c03599ea8c4c83085a340e5c64b703c3d4f6778d2f19e3ceb6e43 *src/label_check.py
    b607480b9a0842034686846aa94734533e09e8b7e019198d399df0f7b7ca329f *notebooks/06_new_receipts.ipynb
    2d4dccced13a1bc2a838a27fdad666e56c8d7fe425632a565d6744337b56e01b *notebooks/07_label_check.ipynb

## Decision, before the new test was opened

On the 150 practice receipts from CORD, version 1 lets 36 wrong values through (51.4% accepted). Version 2 lets 10 through (45.4% accepted), measured in cross-validation. At equal acceptance it is also better on the SROIE practice receipts and about the same on our own documents. So version 2 replaces version 1. Tree-based models were tried as well and were not better. The files of version 2 were locked at this point (`results/frozen2.txt`).
