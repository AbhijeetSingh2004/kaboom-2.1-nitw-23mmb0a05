"""Steps 7-8: the final action for each document, and its two-line summary. No LLM.

Actions (checked in this order):
  no_action        a duplicate of a document already processed: nothing to do
  needs_review     a human must decide (account unclear, same number with different terms)
  no_match         no CRM account fits: a human may need to create one
  link_with_flags  linked, but some fields are flagged or missing: a human checks those fields
  link             linked, every key field verified

The summary is built only from verified values, so it never states a flagged value as fact.
"""

from datetime import date, timedelta

from .config import ACTION_FIELDS, REFERENCE_DATE

VALID = "valid"


def decide_action(duplicate: dict, link: dict, verified: dict, crm: dict) -> dict:
    """The one thing to do with this document, and why."""
    if duplicate["is_duplicate"]:
        return {"action": "no_action", "reasons": [duplicate["reason"]]}
    if duplicate["status"] == "conflict":
        return {"action": "needs_review", "reasons": [duplicate["reason"]]}
    if link["decision"] == "human_review":
        return {"action": "needs_review", "reasons": [link["reason"]]}
    if link["decision"] == "no_match":
        return {"action": "no_match", "reasons": [link["reason"]]}

    problems = field_problems(verified)
    if crm["flagged"]:
        problems.append(f"crm: {crm['reason']}")
    if problems:
        return {"action": "link_with_flags", "reasons": problems}
    return {"action": "link", "reasons": ["Account matched and every key field verified."]}


def field_problems(verified: dict) -> list[str]:
    """Key fields (config.ACTION_FIELDS) that are flagged or missing, plus the derived total."""
    problems = []
    for name in ACTION_FIELDS:
        field = verified["fields"][name]
        if field["status"] in ("flagged", "missing"):
            problems.append(f"{name}: {field['reason']}")
    total = verified["derived"]["total_contract_value"]
    if total["status"] in ("flagged", "missing") and verified["fields"]["contract_value"]["status"] == VALID:
        problems.append(f"total_contract_value: {total['reason']}")
    return problems


def summarize(action: dict, link: dict, verified: dict, duplicate: dict) -> list[str]:
    """Two lines: what the contract is, and why it matters now."""
    return [_what_line(link, verified), _why_line(action, link, verified, duplicate)]


# ---------------------------------------------------------------------------
def _what_line(link: dict, verified: dict) -> str:
    fields, total = verified["fields"], verified["derived"]["total_contract_value"]
    customer = link.get("matched_account_name") or _valid(fields["customer_name"]) or "Unknown customer"
    account = f" ({link['matched_account_id']})" if link.get("matched_account_id") else ""

    currency = _valid(fields["currency"])
    value = (f"{currency} {total['value']:,.2f}" if total["status"] == VALID and currency
             else "contract value needs review")
    term = _valid(fields["term_months"])
    start = _valid(fields["start_date"])
    period = f"{term}-month term" if term else "term not confirmed"
    if start:
        period += f" from {_nice(date.fromisoformat(start))}"
    return f"{customer}{account}: {value}, {period}."


def _why_line(action: dict, link: dict, verified: dict, duplicate: dict) -> str:
    if action["action"] == "no_action":
        return f"Nothing to do: {duplicate['reason']}"
    if action["action"] in ("needs_review", "no_match"):
        return f"Needs a human: {action['reasons'][0]}"

    line = renewal_status(verified)
    labels = {"crm": "CRM opportunity value"}
    flagged = ([labels.get(reason.split(":")[0], reason.split(":")[0]) for reason in action["reasons"]]
               if action["action"] == "link_with_flags" else [])
    if flagged:
        line += " Check: " + ", ".join(flagged) + "."
    return line


def renewal_status(verified: dict) -> str:
    """When the term ends relative to the reference date, and what happens then."""
    fields, end_field = verified["fields"], verified["derived"]["end_date"]
    if end_field["status"] != VALID:
        return "The term dates are not confirmed."

    end = date.fromisoformat(end_field["value"])
    days_left = (end - REFERENCE_DATE).days
    renewal, notice = fields["renewal"], fields["notice_period_days"]

    if days_left < 0:
        return f"The term ended on {_nice(end)} ({-days_left} days ago)."
    if renewal["status"] != VALID:
        return f"Renewal terms are unclear, and the term ends in {days_left} days ({_nice(end)})."
    if renewal["value"] == "no_auto_renew":
        return f"Expires in {days_left} days ({_nice(end)}) and does not renew automatically."
    if notice["status"] != VALID:
        return f"Renews automatically after {_nice(end)} ({days_left} days); the notice period is not confirmed."

    deadline = end - timedelta(days=notice["value"])
    if deadline < REFERENCE_DATE:
        return (f"Renews automatically after {_nice(end)} ({days_left} days); "
                f"the {notice['value']}-day opt-out deadline passed on {_nice(deadline)}.")
    return (f"Renews automatically after {_nice(end)} ({days_left} days); "
            f"to opt out, give notice by {_nice(deadline)} ({(deadline - REFERENCE_DATE).days} days).")


def _valid(field: dict):
    return field["value"] if field["status"] == VALID else None


def _nice(day: date) -> str:
    return f"{day.day} {day.strftime('%b %Y')}"