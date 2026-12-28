# Where the documents come from

## Real documents Patram is tested on

| Dataset | What it is | Licence | How we use it |
|---|---|---|---|
| [ICDAR 2019 SROIE](https://rrc.cvc.uab.es/?ch=13), from [this copy](https://huggingface.co/datasets/jsdnrs/ICDAR2019-SROIE) | Real scanned shop receipts, with the company, date, address and total labelled | The copy is published as CC BY 4.0; check the original terms before redistributing images | 100 receipts from the training part for practice and 60 from the test part in the final test. 100 other test receipts were used in our first round. An earlier version of the checker was wrongly fitted on those too; we removed them on 28 Dec 2026 (see the README). Patram itself is never trained |

We looked at the [Indian Grocery Tax Invoice Image Dataset](https://www.kaggle.com/datasets/surajitsadhukhan/indian-grocery-tax-invoice-image-dataset) and left it out: its photos show real PAN and bank account numbers, which the hackathon rules do not allow.

## Generated documents (`data/docs`)

80 documents, each saved clean, moderately damaged and badly damaged. Every name, number, address, company and amount is invented. GST numbers carry a letter that the PAN part of a real person's number never has in that place, so they cannot belong to anyone. No real logos or official seals are used.

We looked at these real samples to copy the *kind* of layout and mess, not the content:

| Our type | Real sample we looked at |
|---|---|
| `electricity_board` | [KSEB sample bill](https://pg.kseb.in/ui/img/consumerBill.gif): printed form filled by a dot-matrix printer, values shifted off their lines, Malayalam and English labels |
| `electricity_company` | A [redrawn, explained MSEDCL bill](https://ebbillcalc.com/msedcl-bill-explained/). MSEDCL's own sample PDF link was dead |
| `online_invoice` | A published Amazon.in tax invoice (seller block, two addresses, item table with tax columns) |
| `store_invoice` | Written descriptions and search excerpts of laptop and appliance dealer invoices. We did not find a clear public image of one |
| `phone_bill` | [AT&T sample bill guide](https://www.att.com/scmsassets/images/support/smb/pdf/SampleBillGuide-SmallBiz.pdf) for the US layout. We found no official Jio sample, so the Indian layout is our own |
| `village_application` | Kerala e-District certificate application, [Form 1A](https://edistrict.kerala.gov.in/ApplnForm/AppFormEngPdf.pdf): address grid, tick boxes, date boxes, income table |
| `income_certificate` | Text of the Kerala income certificate format, not an image |
| `medical_certificate` | Driving licence medical certificate, [Form 1-A](https://parivahan.gov.in/sites/default/files/DownloadForm/cmvr/FORM-1A.pdf) |

Some documents are deliberately awkward: blank fields, totals that do not add up, and hidden text that tells an AI to give a false value.

## Second public benchmark: CORD

[CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2) by NAVER CLOVA (Park et al., 2019), CC BY 4.0. We use the 100 test receipts, photographed in Indonesian shops and restaurants, to measure version 1 only. Shop names and private details were already blurred by its authors. We looked at the labels and a few photos from its validation part to decide which fields to ask for. For version 2 we use 250 receipts from its training part: 150 for practice, 75 of them damaged by us, and 100 for the new test.
