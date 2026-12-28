# Three real pages we tried in the live demo

Private names and the home address are covered with black boxes. These pages are not part of any measured result.

| File | Source | Licence |
|---|---|---|
| 1_kseb_electricity_bill.png | KSEB's own sample bill, https://pg.kseb.in/ui/img/consumerBill.gif | None stated, so the image is not included in the public repository |
| 2_eseva_receipt.png | https://commons.wikimedia.org/wiki/File:E-Seva_Payment_Receipt.jpg by Hindustanilanguage | CC BY-SA 3.0, changed: personal details covered |
| 3_restaurant_receipt.png | SROIE test receipt X51005433556, https://rrc.cvc.uab.es/?ch=13 | Copy published as CC BY 4.0, but the original terms are unclear, so the image is not included in the public repository |

## Correct values

1. Consumer number 14902-0, bill date 10-01-2013, due date 17-01-2013, previous reading 21189, present reading 22042, units 853,
   fixed charge 124.00, energy charge 4268.89, duty 426.88, meter rent 41.33, fuel surcharge 917.90, arrears blank, total 5779.00.
   Consumer name is covered.
2. Department Hyderabad Metro Water Works, department receipt number 8933244696, transaction number KGT000012011,
   transaction date 23-05-2005 (middle figure is faint), amount paid 294.00. Consumer name is covered.
3. Company YHM Aeon Tebrau City, date 11/03/2018, total 49.70,
   address S117, Second Floor, Aeon Tebrau City, 1, Jalan Desa Tebrau, Taman Desa Tebrau, 81100 Johor Bahru, Johor.

## Live demo results, 27 Dec 2026 (real model, checker before the correction described in the main README)

| Page | Fields | Accepted | Accepted and wrong | Review | Not reported |
|---|---|---|---|---|---|
| KSEB bill | 14 | 1 | 0 | 2 (both wrong) | 11 (5 guesses were right, 6 wrong) |
| e-Seva receipt | 6 | 1 | 0 | 1 (wrong: read 2003, page says 2005) | 4 (1 covered, 3 missed) |
| Restaurant receipt | 4 | 3 | 0 | 0 | 1 (company name added in front of the address) |
| Total | 24 | 5 | 0 | 3 | 16 |

Three pages are far too few to measure accuracy. On the e-Seva page the print sits several lines below its labels, and our
black boxes landed beside the department and receipt number labels, so those misses are partly caused by our covering.
