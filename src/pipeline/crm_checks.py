"""Step 6: compare a linked contract with the account's opportunities in the CRM. No LLM.

A signed order form normally closes a 'closed_won' opportunity. This step finds it
and checks that the CRM agrees with the verified contract:
  consistent      the closed-won opportunity has the same currency and total
  mismatch        it disagrees (flagged: the CRM or the contract needs a human look)
  no_opportunity  the account has no closed-won opportunity (a note, not an error:
                  older contracts and renewals often have none)
  not_checked     the contract total or currency is not verified, or nothing is linked

Contracts link to accounts; an opportunity is optional context.
"""

import json

from .config import CRM_VALUE_TOLERANCE, DATA_DIR


def load_opportunities(data_dir=DATA_DIR) -> list[dict]:
    """Read opportunities.json."""
    with open(data_dir / "opportunities.json", encoding="utf-8") as file:
        return json.load(file)


def check_opportunity(account_id, total_value, currency, opportunities) -> dict:
    """Compare the verified total and currency with the account's closed-won opportunity.

    account_id:  the matched account, or None if the document was not linked
    total_value: the verified total contract value (None if not verified)
    currency:    the verified currency code (None if not verified)
    """
    if not account_id:
        return _result("not_checked", None, "The document is not linked to an account.")

    account_opps = [o for o in opportunities if o["account_id"] == account_id]
    won = [o for o in account_opps if o["stage"] == "closed_won"]

    if not won:
        stages = ", ".join(f"{o['opportunity_id']} ({o['stage']})" for o in account_opps) or "none"
        return _result("no_opportunity", None,
                       f"{account_id} has no closed-won opportunity (opportunities: {stages}).")

    if total_value is None or currency is None:
        return _result("not_checked", None, "The contract total or currency is not verified, so it cannot be compared.")

    # If the account has several won deals, compare with the one closest in value.
    opp = min(won, key=lambda o: abs(o["expected_value"] - total_value))

    if opp["currency"] != currency:
        return _result("mismatch", opp["opportunity_id"],
                       f"The CRM opportunity {opp['opportunity_id']} is in {opp['currency']}, "
                       f"but the contract is in {currency}.")

    difference = abs(opp["expected_value"] - total_value)
    if difference > CRM_VALUE_TOLERANCE * opp["expected_value"]:
        return _result("mismatch", opp["opportunity_id"],
                       f"The CRM opportunity {opp['opportunity_id']} expects {currency} {opp['expected_value']:,.2f}, "
                       f"but the signed contract totals {currency} {total_value:,.2f}.")

    return _result("consistent", opp["opportunity_id"],
                   f"Matches CRM opportunity {opp['opportunity_id']} ({currency} {opp['expected_value']:,.2f}).")


def _result(status: str, opportunity_id, reason: str) -> dict:
    return {
        "status": status,
        "opportunity_id": opportunity_id,
        "flagged": status == "mismatch",
        "reason": reason,
    }