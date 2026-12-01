"""Step 4: link an order form to a CRM account. Deterministic rules, no LLM.

Evidence used:
  - the customer name, compared with every account's name and aliases
    (exact after normalising, otherwise rapidfuzz similarity 0-100)
  - email domains (customer email, signer email), looked up in the CRM:
    an account's own domain and the domains of its contacts' emails

Decisions:
  matched       one account is clearly supported and nothing contradicts it
  human_review  plausible candidates, but conflicting or too-close evidence
  no_match      no plausible account at all (a human may need to create one)

A high score alone never forces a match: it must also be clearly ahead of the
next candidate and must not contradict the email evidence.
"""

import json
import re

from rapidfuzz import fuzz

from .config import (
    DATA_DIR,
    FUZZY_MATCH_MIN_SCORE,
    FUZZY_MIN_MARGIN,
    FUZZY_REVIEW_MIN_SCORE,
    LEGAL_SUFFIXES,
)


def load_crm(data_dir=DATA_DIR) -> tuple[list[dict], list[dict]]:
    """Read accounts.json and contacts.json."""
    with open(data_dir / "accounts.json", encoding="utf-8") as file:
        accounts = json.load(file)
    with open(data_dir / "contacts.json", encoding="utf-8") as file:
        contacts = json.load(file)
    return accounts, contacts


def normalize_company_name(name: str) -> str:
    """'Ember Coast Energy, L.L.C.' -> 'ember coast energy'

    Lowercase, '&' becomes 'and', punctuation removed, extra spaces removed,
    and legal suffixes at the end (Inc, LLC, Ltd, GmbH, ...) dropped.
    Words like 'Group' or 'Holdings' are kept: they are part of the name.
    """
    name = name.lower().replace("&", " and ")
    name = re.sub(r"[^\w\s]", "", name)          # 'l.l.c.' -> 'llc', 'inc.' -> 'inc'
    words = name.split()
    while len(words) > 1 and words[-1] in LEGAL_SUFFIXES:
        words.pop()
    return " ".join(words)


def email_domain(email: str | None) -> str | None:
    """'Priya.Raman@KFoods.example' -> 'kfoods.example'"""
    if not email or "@" not in email:
        return None
    return email.split("@")[-1].strip().lower()


def domains_by_account(accounts: list[dict], contacts: list[dict]) -> dict[str, set[str]]:
    """Which accounts each email domain belongs to: the account's own domain plus the
    domains its contacts actually use (e.g. Verabrook: pellmore.example and verabrook.example)."""
    index = {}
    for account in accounts:
        index.setdefault(account["domain"].lower(), set()).add(account["account_id"])
    for contact in contacts:
        domain = email_domain(contact.get("email"))
        if domain:
            index.setdefault(domain, set()).add(contact["account_id"])
    return index


def name_scores(customer_name: str, accounts: list[dict]) -> list[dict]:
    """Every account's best name score (0-100) over its name and aliases, best first."""
    target = normalize_company_name(customer_name)
    scores = []
    for account in accounts:
        best_score, best_name = 0.0, None
        for crm_name in [account["company_name"], *account.get("aliases", [])]:
            score = fuzz.ratio(target, normalize_company_name(crm_name))
            if score > best_score:
                best_score, best_name = score, crm_name
        scores.append({
            "account_id": account["account_id"],
            "account_name": account["company_name"],
            "name_score": round(best_score, 1),
            "matched_name": best_name,
        })
    return sorted(scores, key=lambda s: s["name_score"], reverse=True)


def match_account(customer_name, customer_email, signer_email, accounts, contacts) -> dict:
    """Decide which CRM account an order form belongs to (see the module docstring)."""
    names = {a["account_id"]: a["company_name"] for a in accounts}
    evidence = []

    # 1) Email evidence: which accounts do the document's email domains belong to?
    domain_index = domains_by_account(accounts, contacts)
    email_accounts = set()
    for email in (customer_email, signer_email):
        domain = email_domain(email)
        if domain in domain_index:
            email_accounts |= domain_index[domain]
            evidence.append(f"Email domain '{domain}' belongs to {', '.join(sorted(domain_index[domain]))}.")
        elif domain:
            evidence.append(f"Email domain '{domain}' is not in the CRM.")

    # 2) Name evidence: how similar is the customer name to each account?
    scores = name_scores(customer_name, accounts) if customer_name else []
    candidates = [dict(s, email_match=s["account_id"] in email_accounts)
                  for s in scores if s["name_score"] >= FUZZY_REVIEW_MIN_SCORE or s["account_id"] in email_accounts]
    best = scores[0] if scores else None
    second_score = scores[1]["name_score"] if len(scores) > 1 else 0.0

    def decide(decision, reason, account_id=None):
        return {
            "decision": decision,
            "matched_account_id": account_id,
            "matched_account_name": names.get(account_id),
            "reason": reason,
            "evidence": evidence,
            "candidates": candidates,
        }

    if not customer_name and not email_accounts:
        return decide("no_match", "No customer name or known email domain to match on.")

    if len(email_accounts) > 1:
        return decide("human_review", "The email domains point to different accounts: "
                      + ", ".join(sorted(email_accounts)) + ".")
    email_account = next(iter(email_accounts), None)

    # 3) Exact name or alias match (after normalising)
    exact = [s for s in scores if s["name_score"] == 100]
    if len(exact) > 1:
        return decide("human_review", "The name exactly matches more than one account.")
    if exact:
        account_id = exact[0]["account_id"]
        evidence.append(f"Name matches '{exact[0]['matched_name']}' exactly (after normalising).")
        if email_account and email_account != account_id:
            return decide("human_review", f"The name matches {account_id}, but the email points to {email_account}.")
        return decide("matched", "Exact name match" + (", confirmed by email." if email_account else "."), account_id)

    # 4) Email points to one account: match if the name is at least plausible for it
    if email_account:
        email_score = next((s["name_score"] for s in scores if s["account_id"] == email_account), 0.0)
        if customer_name and email_score >= FUZZY_REVIEW_MIN_SCORE:
            evidence.append(f"Name is similar to {email_account} (score {email_score}).")
            return decide("matched", "Name is similar and the email domain confirms the account.", email_account)
        if best and best["name_score"] >= FUZZY_REVIEW_MIN_SCORE:
            return decide("human_review", f"The name looks like {best['account_id']} (score {best['name_score']}), "
                                          f"but the email points to {email_account}.")
        return decide("human_review", f"Only the email domain points to {email_account}; the name does not support it.")

    # 5) Name similarity only: must be high AND clearly ahead of the next account
    if best and best["name_score"] >= FUZZY_MATCH_MIN_SCORE and best["name_score"] - second_score >= FUZZY_MIN_MARGIN:
        evidence.append(f"Name is similar to '{best['matched_name']}' (score {best['name_score']}, "
                        f"next best {second_score}).")
        return decide("matched", "Name is very similar and clearly ahead of every other account.", best["account_id"])

    if best and best["name_score"] >= FUZZY_REVIEW_MIN_SCORE:
        close = [c["account_id"] for c in candidates if best["name_score"] - c["name_score"] < FUZZY_MIN_MARGIN]
        if len(close) > 1:
            evidence.append("Name scores: " + ", ".join(f"{c['account_id']} {c['name_score']}" for c in candidates)
                            + f" (must be at least {FUZZY_MIN_MARGIN} apart to choose one).")
            return decide("human_review", "Several accounts have similar names: " + ", ".join(close) + ".")
        return decide("human_review", f"The name is only partly similar to {best['account_id']} "
                                      f"(score {best['name_score']}); not enough to link automatically.")

    # 6) Nothing plausible: never guess an account
    return decide("no_match", "No account has a similar name or a matching email domain.")