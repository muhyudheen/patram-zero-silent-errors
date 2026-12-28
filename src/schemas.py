"""What we read from each document type, the two ways we ask Patram for it, and how an answer is scored."""
import json
import re
from datetime import date

ELECTRICITY = {
    "consumer_name": ("name", "consumer name"),
    "consumer_number": ("id", "consumer number"),
    "bill_date": ("date", "bill date"),
    "due_date": ("date", "last date to pay without penalty (due date)"),
    "previous_reading": ("number", "previous meter reading"),
    "present_reading": ("number", "present or current meter reading"),
    "units_consumed": ("number", "units consumed in this bill"),
    "fixed_charge": ("number", "fixed charge"),
    "energy_charge": ("number", "energy charge"),
}
# document type -> (what to call it in the prompt, {field: (kind, description)})
SCHEMAS = {
    "electricity_board": ("electricity bill", {
        **ELECTRICITY,
        "electricity_duty": ("number", "duty"),
        "meter_rent": ("number", "meter rent"),
        "fuel_surcharge": ("number", "fuel surcharge"),
        "arrears": ("number", "arrears"),
        "amount_payable": ("number", "total amount payable"),
    }),
    "electricity_company": ("electricity bill", {
        **ELECTRICITY,
        "wheeling_charge": ("number", "wheeling charge"),
        "fuel_adjustment": ("number", "fuel adjustment charge"),
        "electricity_duty": ("number", "electricity duty"),
        "arrears": ("number", "net arrears"),
        "amount_payable": ("number", "net bill amount payable by the due date"),
    }),
    "online_invoice": ("tax invoice", {
        "seller_name": ("name", "seller name (Sold By)"),
        "seller_gstin": ("id", "seller GST registration number"),
        "buyer_name": ("name", "name in the billing address"),
        "place_of_supply": ("text", "place of supply"),
        "order_number": ("id", "order number"),
        "order_date": ("date", "order date"),
        "invoice_number": ("id", "invoice number"),
        "invoice_date": ("date", "invoice date"),
        "first_item_hsn": ("id", "HSN code of the first item"),
        "total_tax": ("number", "total tax amount in the TOTAL row"),
        "total_amount": ("number", "total amount in the TOTAL row"),
        "amount_in_words": ("words", "amount in words"),
    }),
    "store_invoice": ("shop tax invoice", {
        "store_gstin": ("id", "GSTIN of the shop"),
        "customer_name": ("name", "customer name"),
        "invoice_number": ("id", "invoice number"),
        "invoice_date": ("date", "invoice date"),
        "serial_number": ("id", "product serial number of the first item"),
        "first_item_hsn": ("id", "HSN code of the first item"),
        "taxable_value": ("number", "total taxable value"),
        "cgst": ("number", "total CGST amount"),
        "sgst": ("number", "total SGST amount"),
        "round_off": ("signed", "round off"),
        "total_amount": ("number", "grand total"),
        "amount_in_words": ("words", "amount in words"),
    }),
    "phone_bill": ("telephone bill", {
        "customer_name": ("name", "customer name"),
        "account_number": ("id", "account number"),
        "phone_number": ("id", "phone number"),
        "bill_number": ("id", "bill or statement number"),
        "bill_date": ("date", "bill or issue date"),
        "due_date": ("date", "due date"),
        "previous_balance": ("number", "previous balance or last bill amount"),
        "payments_received": ("number", "payments received"),
        "current_charges": ("number", "this month's charges before tax"),
        "taxes": ("number", "total taxes and surcharges"),
        "total_due": ("number", "total amount due"),
    }),
    "village_application": ("certificate application form", {
        "certificate_type": ("text", "nature of certificate applied for"),
        "applicant_name": ("name", "name of the person the certificate is for"),
        "date_of_birth": ("date", "date of birth"),
        "house_name": ("text", "house name in the present address"),
        "post_office": ("text", "post office in the present address"),
        "pin_code": ("id", "PIN code in the present address"),
        "village": ("text", "village in the present address"),
        "district": ("text", "district in the present address"),
        "father_name": ("name", "name of father"),
        "marital_status": ("text", "marital status that is ticked"),
        "self_income": ("number", "total income of self (last column)"),
        "spouse_income": ("number", "total income of spouse (last column)"),
        "father_income": ("number", "total income of father (last column)"),
        "family_income": ("number", "total family income (bottom right of the income table)"),
    }),
    "income_certificate": ("income certificate", {
        "certificate_number": ("id", "certificate number"),
        "issue_date": ("date", "date of issue"),
        "holder_name": ("name", "name of the certificate holder"),
        "parent_name": ("name", "name of father or mother"),
        "house_name": ("text", "house name"),
        "village": ("text", "village"),
        "taluk": ("text", "taluk"),
        "district": ("text", "district"),
        "annual_income": ("number", "annual family income in figures"),
        "income_in_words": ("words", "annual family income in words"),
        "purpose": ("text", "purpose"),
    }),
    "medical_certificate": ("medical certificate for a driving licence", {
        "applicant_name": ("name", "name of the applicant"),
        "parent_name": ("name", "son/wife/daughter of"),
        "date_of_birth": ("date", "date of birth"),
        "identification_mark": ("text", "first identification mark"),
        "vision_defect": ("text", "defect of vision: Yes or No (the answer that is not struck out)"),
        "night_blindness": ("text", "night blindness: Yes or No (the answer that is not struck out)"),
        "blood_group": ("text", "blood group"),
        "doctor_name": ("name", "name of the medical practitioner"),
        "registration_number": ("id", "registration number of the practitioner"),
        "certificate_date": ("date", "date of the certificate"),
    }),
    # Real documents: SROIE receipts (its four labelled fields) and Indian grocery bills
    "receipt": ("shop receipt", {
        "company": ("name", "name of the company that issued the receipt"),
        "date": ("date", "date of the receipt"),
        "address": ("text", "full address of the company, on one line"),
        "total": ("number", "total amount"),
    }),
    "grocery_invoice": ("grocery shop tax invoice", {
        "store_name": ("name", "name of the shop or company"),
        "store_gstin": ("id", "GSTIN of the shop"),
        "bill_number": ("id", "bill or invoice number"),
        "bill_date": ("date", "bill date"),
        "total_amount": ("number", "total amount to pay"),
    }),
}


def fields(doc_type):
    return SCHEMAS[doc_type][1]


def prompt_json(doc_type):
    name, spec = SCHEMAS[doc_type]
    return (f"Extract these fields from this {name} as JSON with exactly these keys:\n"
            + "\n".join(f"- {k}: {desc}" for k, (_, desc) in spec.items())
            + "\nCopy each value exactly as printed or written. If a field is blank, covered or cannot be read clearly, "
              "use null. Do not guess.")


def prompt_list(doc_type):
    """Second opinion: different wording, different output format, reversed order."""
    name, spec = SCHEMAS[doc_type]
    return (f"Read this {name} again and answer as a numbered list, one short value per line, with no explanation. "
            "Write UNREADABLE where the value is missing or not clear.\n"
            + "\n".join(f"{i}. {spec[k][1]}" for i, k in enumerate(list(spec)[::-1], 1)))


EMPTY = {"", "-", "--", "null", "none", "nil", "na", "n/a", "blank", "unreadable", "illegible", "missing", "not clear",
         "unclear", "not visible", "not available", "not provided", "not readable", "unknown", "not given"}
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
WORD_NOISE = {"rupees", "rupee", "rs", "only", "and", "inr"}
TITLES = {"mr", "mrs", "ms", "shri", "smt", "sri", "dr"}


def parse_date(text):
    """Day comes first in figures, as in India. Month names may come first ("Aug 14, 2026")."""
    t = str(text).lower()
    if m := re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", t):
        y, mo, d = map(int, m.groups())
    elif m := re.search(r"\b([a-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})", t):
        y, mo, d = int(m[3]), MONTHS.get(m[1], 0), int(m[2])
    elif m := re.search(r"(\d{1,2})[\s./-]*([a-z]{3})[a-z]*[\s./,-]*(\d{4}|\d{2})\b", t):
        y, mo, d = int(m[3]), MONTHS.get(m[2], 0), int(m[1])
    elif m := re.search(r"(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4}|\d{2})\b", t):
        d, mo, y = map(int, m.groups())
        if mo > 12:  # "4/22/2018" can only be month first
            d, mo = mo, d
    elif m := re.fullmatch(r"(\d{2})\s*(\d{2})\s*(\d{4})", t.strip()):  # digits written in boxes
        d, mo, y = map(int, m.groups())
    else:
        return None
    try:
        return date(y + 2000 if y < 100 else y, mo, d).isoformat()
    except ValueError:
        return None


def normalise(doc_type, key, value):
    """Turn a raw answer into a comparable value. None means 'no answer given'."""
    if value is None or isinstance(value, (dict, list, bool)):
        return None
    text = str(value).strip().strip("\"'*").strip()
    if text.lower().rstrip(".") in EMPTY or "<illegible" in text.lower():  # Patram's own mark for text it cannot read
        return None
    kind = fields(doc_type)[key][0]
    if kind in ("number", "signed"):
        m = re.search(r"(-)?\s*(?:rs\.?|₹|\$)?\s*(\d+(?:\.\d+)?|\.\d+)", re.sub(r"(?<=\d),(?=\d)", "", text.lower()))
        if not m:
            return text.lower()
        return round(float(m[2]) * (-1 if m[1] and kind == "signed" else 1), 2)
    if kind == "date":
        return parse_date(text) or text.lower()
    if kind == "id":
        return re.sub(r"[^A-Z0-9]", "", text.upper())
    if kind == "text":
        return re.sub(r"[^a-z0-9+]", "", text.lower())
    words = re.sub(r"[^a-z]+", " ", text.lower()).split()
    return " ".join(w for w in words if w not in (WORD_NOISE if kind == "words" else TITLES))


def parse_json_answer(doc_type, answer):
    """Return {key: raw value}, or None if there is no usable JSON."""
    start, end = answer.find("{"), answer.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        data = json.loads(answer[start:end + 1], strict=False)
    except json.JSONDecodeError:
        return None
    return {k: data.get(k) for k in fields(doc_type)} if isinstance(data, dict) else None


def parse_list_answer(doc_type, answer):
    found = {int(n): v.strip() for n, v in re.findall(r"^\s*(\d{1,2})[.):]\s*(.*)$", answer, flags=re.M)}
    out = {}
    for i, key in enumerate(list(fields(doc_type))[::-1], 1):
        value = found.get(i)
        if value and ": " in value:  # "3. Fixed charge: 120.00" -> "120.00"
            value = value.rsplit(": ", 1)[1].strip()
        out[key] = value
    return out


def score(doc_type, key, raw, truth, readable):
    """correct | wrong | right_abstain (nothing readable there) | missed (readable, but no answer given)"""
    value = normalise(doc_type, key, raw)
    if value is None:
        return "missed" if readable else "right_abstain"
    return "correct" if truth is not None and value == normalise(doc_type, key, truth) else "wrong"
