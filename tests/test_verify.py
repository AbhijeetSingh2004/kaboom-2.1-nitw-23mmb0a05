"""Phase 3 tests: what verify.py accepts and what it flags.

Each test uses a tiny document written inline, modelled on one of our order forms,
so it needs no files, no cache and no API key. The helper tests double as
documentation: input -> output, and which document needed the rule.
"""
from datetime import date

from pipeline.verify import (
    parse_amounts, parse_counts, parse_dates, stated_totals,
    verify_extraction, words_digits_disagree,
)


# ---------------------------------------------------------------------------
# Readers
# ---------------------------------------------------------------------------
def test_parse_amounts():
    assert parse_amounts("Total Contract Value | USD 120,000.00") == [120000.0]   # US format (DOC001)
    assert parse_amounts("EUR 96.000,00") == [96000.0]                           # European format (DOC006)
    assert parse_amounts("GBP | 150, 000.00") == [150000.0]                      # OCR split the digits (DOC007)
    assert parse_amounts("fee of USD 44,000 for each year") == [44000.0]         # no decimals (DOC002)
    assert parse_amounts("June 1, 2025 | 24 months") == []                       # years and terms are not money
    assert parse_amounts("dated 01.02.2025") == []                               # a dotted date is not money


def test_parse_dates():
    assert parse_dates("January 1, 2026", None) == {date(2026, 1, 1)}
    assert parse_dates("1 January 2026", None) == {date(2026, 1, 1)}
    assert parse_dates("01/02/2025", None) == {date(2025, 2, 1), date(2025, 1, 2)}   # ambiguous without a hint
    assert parse_dates("01/02/2025", "dmy") == {date(2025, 2, 1)}                      # form says DD/MM/YYYY


def test_counts_and_words_vs_digits():
    assert 30 in parse_counts("within thirty (30) days")
    assert parse_counts("within thirty days") == set()        # words only: not accepted, gets flagged
    assert words_digits_disagree("twelve (24) months")         # two different numbers
    assert words_digits_disagree("twenty-four (24) months") is None


def test_stated_totals_finds_both_conflicting_totals():
    lines = _lines([
        "Start Date | Term | Currency | Total Contract Value",           # heading: values on next line
        "June 1, 2025 | 24 months | USD | USD 72,000.00",
        "Subtotal | 38,000.00 | 38,000.00 | 76,000.00",                  # subtotal is ignored
        "TOTAL | 38,000.00 | 38,000.00 | 76,000.00",
    ])
    assert sorted(stated_totals(lines)) == [72000.0, 76000.0]          # DOC009


# ---------------------------------------------------------------------------
# Whole extraction
# ---------------------------------------------------------------------------
DOC = [
    "Order Form No.: OF-2025-118",
    "Customer | Northwind Logistics Group",
    "Subscription Start Date | January 1, 2026",
    "Subscription Term | 36 months",
    "Total Contract Value | USD 120,000.00",
    "Renewal. This Order Form will automatically renew unless either party gives sixty (60) days' notice.",
    "Payment Terms. Net 30.",
]


def test_clean_document_is_all_valid():
    result = verify_extraction(_document(DOC), _extraction())
    assert result["flags"] == []
    assert result["derived"]["total_contract_value"]["value"] == 120000.0
    assert result["derived"]["end_date"]["value"] == "2028-12-31"


def test_value_not_in_quote_is_flagged():
    result = verify_extraction(_document(DOC), _extraction(contract_value=_found("72000.00", "USD 120,000.00", 5, basis="total")))
    assert result["fields"]["contract_value"]["status"] == "flagged"
    assert "not written in the quote" in result["fields"]["contract_value"]["reason"]


def test_quote_not_in_cited_line_is_flagged():
    result = verify_extraction(_document(DOC), _extraction(customer_name=_found("Northwind Freight Solutions", "Northwind Freight Solutions", 2)))
    assert result["fields"]["customer_name"]["status"] == "flagged"


def test_annual_fee_is_turned_into_a_total():
    doc = DOC[:4] + ["Customer shall pay an annual subscription fee of USD 44,000"] + DOC[5:]
    result = verify_extraction(_document(doc), _extraction(
        term_months=_found("24", "36 months", 4),                 # (quote mismatch on purpose: see next line)
    ))
    assert result["fields"]["term_months"]["status"] == "flagged"   # 24 is not in '36 months'

    doc[3] = "Subscription Term | 24 months"
    result = verify_extraction(_document(doc), _extraction(
        term_months=_found("24", "24 months", 4),
        contract_value=_found("44000", "annual subscription fee of USD 44,000", 5, basis="annual"),
    ))
    total = result["derived"]["total_contract_value"]
    assert total["value"] == 88000.0 and total["status"] == "valid"    # DOC002: 44,000 x 24 / 12


def test_conflicting_totals_are_flagged_even_if_the_llm_picked_one():
    doc = DOC[:4] + ["Total Contract Value | USD 72,000.00", "TOTAL | 38,000.00 | 38,000.00 | 76,000.00"] + DOC[5:]
    result = verify_extraction(_document(doc), _extraction(
        contract_value=_found("76000.00", "TOTAL | 38,000.00 | 38,000.00 | 76,000.00", 6, basis="total"),
        renewal=_found("auto_renew", "will automatically renew", 7),
        notice_period_days=_found("60", "sixty (60) days", 7),
        payment_terms=_found("Net 30", "Net 30", 8),
    ))
    assert result["derived"]["total_contract_value"]["status"] == "flagged"       # DOC009


def test_contradictory_renewal_flags_renewal_and_notice():
    doc = DOC[:5] + ["This Order Form may be renewed upon mutual written agreement. Unless either party "
                     "provides reasonable prior notice, the subscription shall continue on the same terms."] + DOC[6:]
    result = verify_extraction(_document(doc), _extraction(
        renewal=_found("auto_renew", "the subscription shall continue on the same terms", 6),
        notice_period_days=_not_found(),
    ))
    assert result["fields"]["renewal"]["status"] == "flagged"                     # DOC010
    assert result["fields"]["notice_period_days"]["status"] == "flagged"          # follows the renewal


def test_no_auto_renew_makes_notice_not_applicable():
    doc = DOC[:5] + ["This Order Form expires at the end of the Subscription Term and does not renew automatically."] + DOC[6:]
    result = verify_extraction(_document(doc), _extraction(
        renewal=_found("no_auto_renew", "does not renew automatically", 6),
        notice_period_days=_not_found(),
        payment_terms=_not_found(),
    ))
    assert result["fields"]["renewal"]["status"] == "valid"                       # DOC008
    assert result["fields"]["notice_period_days"]["status"] == "not_applicable"
    assert result["fields"]["payment_terms"]["status"] == "missing"


def test_low_ocr_confidence_and_too_wide_range_are_flagged():
    result = verify_extraction(_document(DOC, ocr_confidence=45), _extraction())
    assert result["fields"]["customer_name"]["reason"].startswith("Read by OCR with low confidence")

    result = verify_extraction(_document(DOC), _extraction(customer_name=_found("Northwind Logistics Group", "Northwind Logistics Group", 1, end=7)))
    assert "too wide" in result["fields"]["customer_name"]["reason"]


# ---------------------------------------------------------------------------
# Helpers to build small documents and extractions
# ---------------------------------------------------------------------------
def _lines(texts, ocr_confidence=None):
    return {n: {"line_number": n, "text": t, "ocr_confidence": ocr_confidence} for n, t in enumerate(texts, start=1)}


def _document(texts, ocr_confidence=None):
    return {"lines": list(_lines(texts, ocr_confidence).values())}


def _found(value, quote, line, end=None, **extra):
    return {"value": value, "status": "found", "source_quote": quote, "line_start": line, "line_end": end or line, **extra}


def _not_found():
    return {"value": None, "status": "not_found", "source_quote": None, "line_start": None, "line_end": None}


def _extraction(**overrides):
    fields = {
        "order_form_number": _found("OF-2025-118", "OF-2025-118", 1),
        "customer_name": _found("Northwind Logistics Group", "Northwind Logistics Group", 2),
        "provider_name": _not_found(),
        "customer_email": _not_found(),
        "customer_signer_name": _not_found(),
        "customer_signer_email": _not_found(),
        "contract_value": _found("120000.00", "USD 120,000.00", 5, basis="total"),
        "currency": _found("USD", "USD 120,000.00", 5),
        "start_date": _found("2026-01-01", "January 1, 2026", 3),
        "term_months": _found("36", "36 months", 4),
        "end_date": _not_found(),
        "renewal": _found("auto_renew", "will automatically renew", 6, renewal_period_months=None),
        "notice_period_days": _found("60", "sixty (60) days", 6),
        "payment_terms": _found("Net 30", "Net 30", 7),
    }
    fields.update(overrides)
    return fields



def test_checkbox_payment_options_are_flagged():
    doc = DOC[:6] + ["SECTION E - PAYMENT", "C1 Net 15 &) Net30 CJ Net 45 C1 Net 60"]       # DOC007 as read by OCR
    result = verify_extraction(_document(doc), _extraction(payment_terms=_found("Net 30", "&) Net30", 8)))
    assert result["fields"]["payment_terms"]["status"] == "flagged"
    assert "several payment options" in result["fields"]["payment_terms"]["reason"]