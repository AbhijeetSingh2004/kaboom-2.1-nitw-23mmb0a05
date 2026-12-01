"""Account matching tests, using the real CRM files (data/accounts.json, data/contacts.json).

The first block mirrors our order forms; the second uses name variants that appear in
none of them, to show the rules are general and not tuned to our 12 documents.
"""
import pytest

from pipeline.account_match import load_crm, match_account, normalize_company_name

ACCOUNTS, CONTACTS = load_crm()


def match(name, customer_email=None, signer_email=None):
    return match_account(name, customer_email, signer_email, ACCOUNTS, CONTACTS)


# ---------------------------------------------------------------------------
# Cases from our documents
# ---------------------------------------------------------------------------
def test_exact_account_name():
    result = match("Northwind Logistics Group")                          # DOC001
    assert result["decision"] == "matched"
    assert result["matched_account_id"] == "ACC001"


def test_exact_name_after_removing_legal_suffix():
    assert match("Ember Coast Energy, L.L.C.")["matched_account_id"] == "ACC007"            # DOC002
    assert match("Halvorsen Precision Manufacturing AS")["matched_account_id"] == "ACC003"  # DOC006


def test_exact_alias():
    result = match("Pellmore Assurance Ltd.")                            # DOC009: former company name
    assert result["decision"] == "matched"
    assert result["matched_account_id"] == "ACC010"


def test_small_typo():
    result = match("Kestral & Finch Foods")                              # DOC003: 'Kestral'
    assert result["decision"] == "matched"
    assert result["matched_account_id"] == "ACC008"


def test_email_domain_supports_a_weak_name():
    assert match("Kestrel Finch")["decision"] == "human_review"          # name alone is not enough...
    result = match("Kestrel Finch", signer_email="Priya.Raman@KFoods.example")
    assert result["decision"] == "matched"                               # ...the email domain confirms it
    assert result["matched_account_id"] == "ACC008"


def test_similar_northwind_names_need_human_review():
    result = match("Northwind Freight Logistics Ltd.")                   # DOC004
    assert result["decision"] == "human_review"
    assert result["matched_account_id"] is None
    assert {c["account_id"] for c in result["candidates"]} >= {"ACC001", "ACC002"}


def test_exact_northwind_name_still_matches():
    result = match("Northwind Freight Solutions")                        # DOC008: exact, despite ACC001
    assert result["matched_account_id"] == "ACC002"


def test_name_and_email_conflict():
    result = match("Northwind Freight Solutions", customer_email="marisol.okafor@northwindlogistics.example")
    assert result["decision"] == "human_review"                          # name says ACC002, email says ACC001
    assert result["matched_account_id"] is None


def test_unknown_company():
    result = match("Quillfeather Analytics Ltd", customer_email="imogen.castellanos@quillfeather.example")  # DOC005
    assert result["decision"] == "no_match"
    assert result["matched_account_id"] is None


def test_rebranded_account_contact_domain():
    result = match("Verabrook Insurance Group", signer_email="hana.kowalczyk@verabrook.example")
    assert result["matched_account_id"] == "ACC010"                      # contact domain, not the account domain


# ---------------------------------------------------------------------------
# Unseen variants: not in any of our documents
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name, account_id", [
    ("NORTHWIND LOGISTICS GROUP, INC.", "ACC001"),       # capitals + suffix
    ("Brightcart Retail Holdings LLC", "ACC005"),        # different suffix
    ("Halvorsen Precisoin Manufacturing", "ACC003"),     # typo
    ("Ember Coast Energies", "ACC007"),                  # small variation
])
def test_unseen_variants_match(name, account_id):
    assert match(name)["matched_account_id"] == account_id


@pytest.mark.parametrize("name, decision", [
    ("Northwind", "human_review"),                       # fits two accounts
    ("Brightcart Retail", "human_review"),               # plausible, but not strong enough alone
    ("Totally New Company Ltd", "no_match"),             # nothing similar
])
def test_unseen_variants_are_not_forced(name, decision):
    assert match(name)["decision"] == decision


def test_normalize_company_name():
    assert normalize_company_name("Ember Coast Energy, L.L.C.") == "ember coast energy"
    assert normalize_company_name("Kestrel & Finch Foods") == "kestrel and finch foods"
    assert normalize_company_name("Northwind Logistics Group") == "northwind logistics group"   # 'Group' is kept