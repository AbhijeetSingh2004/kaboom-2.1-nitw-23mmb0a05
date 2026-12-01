"""Step 3: verify every extracted field against the document text. No LLM involved.

For each field Gemini returned, Python checks independently that:
  1. the quote really is in the cited lines (the evidence exists),
  2. the value really follows from the quote (code re-reads the quote),
  3. the cited lines were read reliably (OCR confidence).
Then it derives values (total contract value, end date), scans the whole
document for conflicting totals, and applies cross-field rules.

Final status of each field:
  valid           accepted: the value is supported by the document
  missing         the document does not state it
  flagged         present but not trustworthy; `reason` says why (a human should check)
  not_applicable  does not apply (e.g. a notice period when nothing auto-renews)

A failed field never blocks the others: each one gets its own status.
"""

import calendar
import re
from datetime import date, timedelta

from .config import MAX_QUOTE_LINES, OCR_LOW_CONFIDENCE

VALID, MISSING, FLAGGED, NOT_APPLICABLE = "valid", "missing", "flagged", "not_applicable"

CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP"}


# ---------------------------------------------------------------------------
# Public function
# ---------------------------------------------------------------------------
def verify_extraction(document: dict, extraction) -> dict:
    """
    Check an extraction against the document it came from.

    document:   the dict from ingest.read_document() (the same lines the LLM saw)
    extraction: an OrderFormExtraction (or its dict form)

    Returns:
        {
          "fields":  {name: {"value", "status", "reason", "quote", "line_start", "line_end"}},
          "derived": {"total_contract_value": {...}, "end_date": {...}},
          "flags":   [{"field": name, "reason": "..."}],     # everything a human should look at
        }
    """
    if hasattr(extraction, "model_dump"):
        extraction = extraction.model_dump(mode="json")

    lines = {line["line_number"]: line for line in document["lines"]}
    all_text = " ".join(line["text"] for line in document["lines"])
    context = {
        "date_order": _date_order_hint(all_text),
        "renewal_wording": _renewal_wording(lines),
        "lines": lines,
    }

    fields = {
        name: _verify_field(name, evidence, lines, context)
        for name, evidence in extraction.items()
    }

    _apply_cross_field_rules(fields)
    derived = {
        "total_contract_value": _derive_total(fields, extraction["contract_value"], lines),
        "end_date": _derive_end_date(fields),
    }

    flags = [{"field": name, "reason": f["reason"]} for name, f in fields.items() if f["status"] == FLAGGED]
    flags += [{"field": name, "reason": d["reason"]} for name, d in derived.items() if d["status"] == FLAGGED]
    return {"fields": fields, "derived": derived, "flags": flags}


# ---------------------------------------------------------------------------
# One field
# ---------------------------------------------------------------------------
def _verify_field(name: str, evidence: dict, lines: dict, context: dict) -> dict:
    result = {
        "value": evidence.get("value"),
        "status": None,
        "reason": None,
        "quote": evidence.get("source_quote"),
        "line_start": evidence.get("line_start"),
        "line_end": evidence.get("line_end"),
    }
    llm_status = evidence.get("status")

    if llm_status == "not_found":
        return {**result, "value": None, "status": MISSING, "reason": "Not stated in the document."}

    if llm_status in ("ambiguous", "unreadable"):
        reason = ("The document is unclear or contradictory here." if llm_status == "ambiguous"
                  else "The text could not be read reliably.")
        return {**result, "value": None, "status": FLAGGED, "reason": reason}

    # status "found": the evidence, the reading quality and the value must all check out
    for check in (_check_evidence, _check_ocr_confidence, _check_value):
        problem = check(name, evidence, lines, context)
        if problem:
            return {**result, "status": FLAGGED, "reason": problem}

    return {**result, "value": _typed_value(name, evidence["value"]), "status": VALID}


def _check_evidence(name, evidence, lines, context):
    """The quote must appear in the cited lines (joined with spaces)."""
    quote, start, end = evidence.get("source_quote"), evidence.get("line_start"), evidence.get("line_end")
    if evidence.get("value") in (None, ""):
        return "Marked as found but no value was given."
    if not quote or start is None or end is None:
        return "No quote or line numbers to support the value."
    if start > end or any(n not in lines for n in range(start, end + 1)):
        return f"Cited lines {start}-{end} do not exist in the document."
    if end - start + 1 > MAX_QUOTE_LINES:
        return f"The cited range {start}-{end} is too wide to count as evidence (max {MAX_QUOTE_LINES} lines)."
    if _norm(quote) not in _norm(_cited_text(lines, start, end)):
        return f"The quote does not appear in lines {start}-{end}."
    return None


def _check_ocr_confidence(name, evidence, lines, context):
    """Values read by OCR from low-confidence lines are not accepted automatically."""
    confidences = [lines[n]["ocr_confidence"] for n in range(evidence["line_start"], evidence["line_end"] + 1)
                   if lines[n].get("ocr_confidence") is not None]
    if confidences and min(confidences) < OCR_LOW_CONFIDENCE:
        return f"Read by OCR with low confidence ({min(confidences):.0f})."
    return None


def _check_value(name, evidence, lines, context):
    """The value must follow from the quote. Each field type has its own rule (table below)."""
    rule = VALUE_RULES.get(name, _rule_text)
    return rule(str(evidence["value"]), evidence["source_quote"], context, evidence)


# ---------------------------------------------------------------------------
# Value rules: does the value follow from the quote?  (return None if yes, else the reason)
# ---------------------------------------------------------------------------
def _rule_text(value, quote, context, evidence):
    """Names, emails, order form numbers: the value must be written in the quote."""
    if _norm(value).casefold() not in _norm(quote).casefold():
        return f"'{value}' is not written in the quote."
    return None


def _rule_amount(value, quote, context, evidence):
    try:
        amount = float(value)
    except ValueError:
        return f"'{value}' is not a number."
    if not any(abs(amount - a) < 0.005 for a in parse_amounts(quote)):
        return f"The amount {amount:,.2f} is not written in the quote."
    return None


def _rule_currency(value, quote, context, evidence):
    codes = set(re.findall(r"\b[A-Z]{3}\b", quote)) | {code for sym, code in CURRENCY_SYMBOLS.items() if sym in quote}
    if value.upper() not in codes:
        return f"The currency {value} is not written in the quote."
    return None


def _rule_date(value, quote, context, evidence):
    try:
        wanted = date.fromisoformat(value)
    except ValueError:
        return f"'{value}' is not a YYYY-MM-DD date."
    candidates = parse_dates(quote, context["date_order"])
    if wanted not in candidates:
        return f"The date {value} is not written in the quote."
    if len(candidates) > 1:
        return "The quote can be read as more than one date (day/month order unclear)."
    return None


def _rule_count(value, quote, context, evidence):
    """Term in months, notice in days: the number must be in the quote, and words and digits must agree."""
    try:
        number = int(float(value))
    except ValueError:
        return f"'{value}' is not a whole number."
    disagreement = words_digits_disagree(quote)
    if disagreement:
        return disagreement
    if number not in parse_counts(quote):
        return f"The number {number} is not written in the quote."
    return None


def _rule_payment(value, quote, context, evidence):
    match = re.fullmatch(r"Net\s*(\d+)", value.strip(), re.IGNORECASE)
    if not match:
        return f"'{value}' is not in 'Net N' form."
    days = int(match.group(1))

    # A checkbox form prints every option (Net 15, Net 30, ...). Which one is ticked cannot be
    # confirmed from text alone, so if the cited lines list several options, a human checks.
    cited = _cited_text(context["lines"], evidence["line_start"], evidence["line_end"])
    options = sorted({int(n) for n in re.findall(r"net\s*(\d+)", cited, re.IGNORECASE)})
    if len(options) > 1:
        return ("The cited lines list several payment options (" + ", ".join(f"Net {n}" for n in options)
                + "); which one is selected cannot be confirmed from the text.")

    disagreement = words_digits_disagree(quote)
    if disagreement:
        return disagreement
    if days not in parse_counts(quote):
        return f"{days} days is not written in the quote."
    return None


AUTO_RENEW_PHRASES = (
    "automatically renew", "auto-renew", "auto renew", "renews automatically",
    "shall continue", "will continue",
)
NO_AUTO_RENEW_PHRASES = (
    "not renew automatically", "does not renew", "does not auto-renew", "will not renew",
    "mutual written agreement", "mutual agreement", "expires at the end",
)


def _rule_renewal(value, quote, context, evidence):
    """The wording must point one way only: automatic renewal, or expiry / renewal by agreement.
    The whole document's renewal wording is checked, not just the quote the LLM chose:
    a partial quote must not hide a contradiction elsewhere in the clause."""
    text = _norm(context["renewal_wording"] or quote).lower()
    says_no_auto = any(phrase in text for phrase in NO_AUTO_RENEW_PHRASES)

    # 'does not auto-renew' must not count as 'auto-renew': remove the negative phrases first
    for phrase in NO_AUTO_RENEW_PHRASES:
        text = text.replace(phrase, " ")
    says_auto = any(phrase in text for phrase in AUTO_RENEW_PHRASES)

    if says_auto and says_no_auto:
        return "The renewal wording points both ways (automatic, and by agreement or expiry)."
    if value == "auto_renew" and not says_auto:
        return "The quote does not say the contract renews automatically."
    if value == "no_auto_renew" and not says_no_auto:
        return "The quote does not say the contract expires or needs a new agreement."
    return None


VALUE_RULES = {
    "contract_value": _rule_amount,
    "currency": _rule_currency,
    "start_date": _rule_date,
    "end_date": _rule_date,
    "term_months": _rule_count,
    "notice_period_days": _rule_count,
    "payment_terms": _rule_payment,
    "renewal": _rule_renewal,
    # every other field (names, emails, order form number) uses _rule_text
}


def _renewal_wording(lines: dict) -> str:
    """Every line that mentions renewal, plus the line after it (clauses often wrap)."""
    numbers = sorted(lines)
    picked = set()
    for n in numbers:
        if "renew" in lines[n]["text"].lower():
            picked.update({n, n + 1})
    return " ".join(lines[n]["text"] for n in numbers if n in picked)


# ---------------------------------------------------------------------------
# Rules that look at more than one field
# ---------------------------------------------------------------------------
def _apply_cross_field_rules(fields: dict) -> None:
    renewal, notice = fields["renewal"], fields["notice_period_days"]

    # A notice period belongs to the renewal clause: if that clause is unclear, so is the notice.
    if renewal["status"] == FLAGGED and notice["status"] in (VALID, MISSING):
        notice.update(status=FLAGGED, reason="The renewal clause is flagged, so the notice period cannot be confirmed.")

    # Nothing renews automatically, so there is nothing to give notice for.
    if renewal["status"] == VALID and renewal["value"] == "no_auto_renew" and notice["status"] == MISSING:
        notice.update(status=NOT_APPLICABLE, reason="The contract does not auto-renew.")


def _derive_total(fields: dict, contract_evidence: dict, lines: dict) -> dict:
    """Total contract value, computed by code from the stated amount and its basis,
    then compared with every total the document states anywhere."""
    stated, term = fields["contract_value"], fields["term_months"]
    basis = contract_evidence.get("basis")
    total = {"value": None, "status": stated["status"], "reason": stated["reason"], "computation": None}

    if stated["status"] == VALID:
        amount = stated["value"]
        if basis == "total":
            total.update(value=amount, computation="stated as the total")
        elif basis in ("annual", "monthly") and term["status"] == VALID:
            periods = term["value"] / 12 if basis == "annual" else term["value"]
            total.update(value=round(amount * periods, 2),
                         computation=f"{amount:,.2f} {basis} x {term['value']} months"
                                     + (" / 12" if basis == "annual" else ""))
        elif basis in ("annual", "monthly"):
            total.update(status=FLAGGED, reason=f"The amount is {basis}, but the term needed to compute the total is not confirmed.")
        else:
            total.update(status=FLAGGED, reason="It is unclear what period the stated amount covers.")

    # Independent of the LLM: look for every total the document states.
    others = sorted({a for a in stated_totals(lines) if total["value"] is None or abs(a - total["value"]) > 0.5})
    if others and total["status"] == VALID:
        total.update(status=FLAGGED, value=None,
                     reason=f"The document states different totals: {total['value']:,.2f} and "
                            + ", ".join(f"{a:,.2f}" for a in others) + ".")
    elif others and total["status"] == FLAGGED:
        total["reason"] = f"{total['reason']} Totals stated in the document: " + ", ".join(f"{a:,.2f}" for a in others) + "."
    return total


def _derive_end_date(fields: dict) -> dict:
    """End date = start + term - 1 day; compared with a printed end date, if there is one."""
    start, term, printed = fields["start_date"], fields["term_months"], fields["end_date"]
    if start["status"] != VALID or term["status"] != VALID:
        return {"value": None, "status": FLAGGED if MISSING not in (start["status"], term["status"]) else MISSING,
                "reason": "Start date or term is not confirmed.", "computation": None}

    computed = add_months(date.fromisoformat(start["value"]), term["value"]) - timedelta(days=1)
    result = {"value": computed.isoformat(), "status": VALID, "reason": None,
              "computation": f"{start['value']} + {term['value']} months - 1 day"}
    if printed["status"] == VALID and printed["value"] != computed.isoformat():
        result.update(status=FLAGGED, reason=f"The printed end date {printed['value']} does not match "
                                             f"start + term ({computed.isoformat()}).")
    return result


# ---------------------------------------------------------------------------
# Readers for amounts, dates and numbers (used on quotes and on the whole document)
# ---------------------------------------------------------------------------
def parse_amounts(text: str) -> list[float]:
    """Money amounts written with separators, in US ('96,000.00'), European ('96.000,00')
    or OCR-split ('150, 000.00') form. Numbers without separators (years, '24') are not money."""
    text = re.sub(r"(\d[.,]) (\d{3})", r"\1\2", text)          # OCR: '150, 000.00' -> '150,000.00'
    amounts = []
    for token in re.findall(r"\d[\d.,]*\d", text):
        amount = _to_amount(token)
        if amount is not None:
            amounts.append(amount)
    return amounts


def _to_amount(token: str) -> float | None:
    """'120,000.00' -> 120000.0, '96.000,00' -> 96000.0, '44,000' -> 44000.0.
    Rule: if the last separator has 1-2 digits after it, it is the decimal point;
    otherwise every separator is a thousands separator. None if it isn't money-shaped."""
    parts = re.split(r"[.,]", token)
    if len(parts) == 1:
        return None                                  # no separator: '2026', '24'
    if len(parts[-1]) <= 2:
        whole, decimals = parts[:-1], parts[-1]
    else:
        whole, decimals = parts, "0"
    if len(whole[0]) > 3 and len(whole) > 1:
        return None
    if any(len(group) != 3 for group in whole[1:]):  # thousands groups have exactly 3 digits
        return None                                  # (this rejects dates like '01.02.2025')
    return float("".join(whole) + "." + decimals)


def stated_totals(lines: dict) -> list[float]:
    """Amounts the document presents as a total: the largest amount on a line that says 'total'
    (not 'subtotal'), or on the line under a 'total' heading that has no amount itself."""
    totals, ordered = [], [lines[n]["text"] for n in sorted(lines)]
    for i, text in enumerate(ordered):
        if not re.search(r"(?<!sub)total", text, re.IGNORECASE):
            continue
        amounts = parse_amounts(text)
        if not amounts and i + 1 < len(ordered):      # a heading row: the values are on the next line
            amounts = parse_amounts(ordered[i + 1])
        if amounts:
            totals.append(max(amounts))
    return totals


MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
MONTHS.update({name.lower(): i for i, name in enumerate(calendar.month_abbr) if name})


DATE_PATTERNS = {
    "month_day_year": r"\b([A-Za-z]+)\.? (\d{1,2}),? (\d{4})\b",    # January 1, 2026
    "day_month_year": r"\b(\d{1,2}) ([A-Za-z]+)\.?,? (\d{4})\b",    # 1 January 2026
    "iso": r"\b(\d{4})-(\d{2})-(\d{2})\b",                           # 2026-01-01
    "numeric": r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b",             # 01/02/2025
}


def parse_dates(text: str, date_order: str | None) -> set[date]:
    """Every date the text can mean. A numeric date like '01/02/2025' means two different dates
    unless the document says which order it uses ('DD/MM/YYYY' -> date_order 'dmy')."""
    found = set()
    for m in re.finditer(DATE_PATTERNS["month_day_year"], text):
        _add_date(found, m.group(3), MONTHS.get(m.group(1).lower()), m.group(2))
    for m in re.finditer(DATE_PATTERNS["day_month_year"], text):
        _add_date(found, m.group(3), MONTHS.get(m.group(2).lower()), m.group(1))
    for m in re.finditer(DATE_PATTERNS["iso"], text):
        _add_date(found, m.group(1), m.group(2), m.group(3))
    for m in re.finditer(DATE_PATTERNS["numeric"], text):
        first, second, year = m.group(1), m.group(2), m.group(3)
        if date_order in (None, "dmy"):
            _add_date(found, year, second, first)    # 01/02/2025 = 1 February
        if date_order in (None, "mdy"):
            _add_date(found, year, first, second)    # 01/02/2025 = January 2
    return found


def _add_date(found: set, year, month, day) -> None:
    try:
        found.add(date(int(year), int(month), int(day)))
    except (TypeError, ValueError):
        pass


def _date_order_hint(text: str) -> str | None:
    """Does the document say how it writes dates? ('DD/MM/YYYY' on the form, also as OCR'd 'OD/MM')"""
    if re.search(r"D/MM/YY", text):
        return "dmy"
    if re.search(r"M/DD/YY", text):
        return "mdy"
    return None


_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
         "fifteen sixteen seventeen eighteen nineteen").split()
_TENS = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")

# 'zero' .. 'ninety-nine' -> 0 .. 99, e.g. NUMBER_WORDS['twenty-four'] == 24
NUMBER_WORDS = {word: n for n, word in enumerate(_ONES)}
for i, tens in enumerate(_TENS):
    NUMBER_WORDS[tens] = 20 + 10 * i
    for n in range(1, 10):
        NUMBER_WORDS[f"{tens}-{_ONES[n]}"] = 20 + 10 * i + n


def parse_counts(text: str) -> set[int]:
    """Whole numbers written as digits. Legal text writes 'thirty (30) days', so the digits are
    there; a number written only in words is not accepted and the field gets flagged instead."""
    return {int(n) for n in re.findall(r"(?<!\d)\d{1,4}(?!\d)", text)}


def words_digits_disagree(text: str) -> str | None:
    """'twelve (24) months' states two different numbers: report it."""
    for words, digits in re.findall(r"([a-z]+(?:-[a-z]+)?)\s*\((\d+)\)", text.lower()):
        if words in NUMBER_WORDS and NUMBER_WORDS[words] != int(digits):
            return f"Words and digits disagree: '{words} ({digits})'."
    return None


def add_months(start: date, months: int) -> date:
    month_index = start.month - 1 + months
    year, month = start.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _typed_value(name: str, value):
    """Accepted values in their natural type: numbers as numbers, the rest as given."""
    if name == "contract_value":
        return float(value)
    if name in ("term_months", "notice_period_days"):
        return int(float(value))
    return value


def _cited_text(lines: dict, start: int, end: int) -> str:
    return " ".join(lines[n]["text"] for n in range(start, end + 1))


def _norm(text: str) -> str:
    """Compare text the way a person would: same quotes, dashes and spacing."""
    text = str(text)
    for fancy, plain in (("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("–", "-"), ("—", "-"), ("\u00a0", " ")):
        text = text.replace(fancy, plain)
    return " ".join(text.split())