"""CRM consistency tests, using the real data/opportunities.json."""
from pipeline.crm_checks import check_opportunity, load_opportunities

OPPORTUNITIES = load_opportunities()


def check(account_id, total, currency):
    return check_opportunity(account_id, total, currency, OPPORTUNITIES)


def test_contract_matches_its_opportunity():
    result = check("ACC001", 120000.0, "USD")                    # DOC001 vs OPP001
    assert result["status"] == "consistent" and result["opportunity_id"] == "OPP001"


def test_computed_total_matches_too():
    assert check("ACC007", 88000.0, "USD")["status"] == "consistent"   # DOC002: 44,000 x 2 years vs OPP007


def test_stale_crm_value_is_flagged():
    result = check("ACC005", 68500.0, "USD")                     # DOC011 vs OPP005 (75,000)
    assert result["status"] == "mismatch" and result["flagged"]
    assert "75,000.00" in result["reason"] and "68,500.00" in result["reason"]


def test_currency_mismatch_is_flagged():
    assert check("ACC003", 96000.0, "USD")["status"] == "mismatch"     # OPP003 is in EUR


def test_account_without_a_won_deal_is_only_a_note():
    result = check("ACC010", 76000.0, "USD")                     # DOC009: only a 'proposal' opportunity
    assert result["status"] == "no_opportunity" and not result["flagged"]


def test_nothing_to_compare():
    assert check(None, 60000.0, "USD")["status"] == "not_checked"        # DOC004: not linked
    assert check("ACC005", None, "USD")["status"] == "not_checked"       # total flagged, so no comparison