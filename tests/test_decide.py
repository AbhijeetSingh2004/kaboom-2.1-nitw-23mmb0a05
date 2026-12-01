"""Decision and summary tests. Reference date is 2026-12-01 (data/config.json)."""
from pipeline.decide import decide_action, renewal_status

NEW = {"status": "new", "is_duplicate": False, "reason": ""}
LINKED = {"decision": "matched", "reason": "Exact name match.", "matched_account_id": "ACC004"}
CRM_OK = {"flagged": False, "reason": ""}


def verified(renewal="auto_renew", notice=60, end="2026-12-31", payment_status="valid"):
    def field(value, status="valid"):
        return {"value": value, "status": status, "reason": None if status == "valid" else "why"}
    names = ["customer_name", "provider_name", "contract_value", "currency", "start_date", "term_months"]
    fields = {name: field("x") for name in names}
    fields.update(renewal=field(renewal), notice_period_days=field(notice), payment_terms=field("Net 30", payment_status))
    derived = {"total_contract_value": field(150000.0), "end_date": field(end)}
    return {"fields": fields, "derived": derived}


def test_actions_in_priority_order():
    assert decide_action({**NEW, "status": "duplicate", "is_duplicate": True}, LINKED, verified(), CRM_OK)["action"] == "no_action"
    assert decide_action(NEW, {**LINKED, "decision": "human_review"}, verified(), CRM_OK)["action"] == "needs_review"
    assert decide_action(NEW, {**LINKED, "decision": "no_match"}, verified(), CRM_OK)["action"] == "no_match"
    assert decide_action(NEW, LINKED, verified(payment_status="missing"), CRM_OK)["action"] == "link_with_flags"
    assert decide_action(NEW, LINKED, verified(), {"flagged": True, "reason": "stale"})["action"] == "link_with_flags"
    assert decide_action(NEW, LINKED, verified(), CRM_OK)["action"] == "link"


def test_opt_out_deadline_already_passed():
    text = renewal_status(verified(end="2026-12-31", notice=60))          # DOC007's dates
    assert "30 days" in text and "deadline passed on 1 Nov 2026" in text


def test_opt_out_deadline_still_ahead():
    text = renewal_status(verified(end="2028-12-31", notice=60))
    assert "give notice by 1 Nov 2028" in text


def test_contract_that_does_not_renew():
    assert "does not renew automatically" in renewal_status(verified(renewal="no_auto_renew", end="2027-06-30"))