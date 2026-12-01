"""Runs every step for every document, in order. This file is the whole flow on one screen.

For each document (in file-name order):
  1. exact duplicate?   same file hash as an earlier document -> no_action (no LLM call)
  2. read               DOCX / text PDF / OCR -> numbered lines          (ingest.py)
  3. extract            Gemini: value + quote + line per field           (extract.py)
  4. verify             Python checks every field against the text       (verify.py)
  5. same contract?     same order form number and key terms -> no_action (duplicate.py)
  6. link               deterministic account matching                   (account_match.py)
  7. CRM check          contract vs closed-won opportunity               (crm_checks.py)
  8. decide             final action + two-line summary                  (decide.py)

Only verified values are passed from step 4 onwards. A document that fails (e.g. no API
key and no cached extraction) gets 'needs_review' with the error, and the run continues.
"""

from pathlib import Path

from .account_match import load_crm, match_account
from .crm_checks import check_opportunity, load_opportunities
from .decide import decide_action, summarize
from .duplicate import check_by_hash, check_by_order_form, new_registry
from .extract import extract_document
from .ingest import file_sha256, list_documents, read_document
from .verify import verify_extraction


def process_documents(paths=None) -> list[dict]:
    """Process a list of documents (default: every document in data/documents)."""
    paths = sorted(Path(p) for p in paths) if paths else list_documents()
    accounts, contacts = load_crm()
    opportunities = load_opportunities()
    seen = new_registry()                     # what this run has processed, for duplicate checks
    return [process_document(path, seen, accounts, contacts, opportunities) for path in paths]


def process_document(path, seen, accounts, contacts, opportunities) -> dict:
    path = Path(path)
    doc_id, sha256 = path.stem, file_sha256(path)
    result = {"doc_id": doc_id, "file": path.name, "sha256": sha256}

    # 1) exact duplicate: decided before any reading or LLM call
    duplicate = check_by_hash(sha256, doc_id, seen)
    if duplicate["is_duplicate"]:
        return {**result, "action": "no_action", "reasons": [duplicate["reason"]],
                "summary": [f"Exact copy of {duplicate['duplicate_of']}.", f"Nothing to do: {duplicate['reason']}"],
                "duplicate": duplicate}

    # 2-4) read, extract, verify
    try:
        document = read_document(path)
        extracted = extract_document(document)
    except Exception as error:                # keep going: one bad document must not stop the run
        reason = f"Could not be processed: {type(error).__name__}: {error}"
        return {**result, "action": "needs_review", "reasons": [reason],
                "summary": ["This document could not be read or extracted.", f"Needs a human: {reason}"]}
    verified = verify_extraction(document, extracted["extraction"])

    fields, total = verified["fields"], verified["derived"]["total_contract_value"]

    def valid(name):
        return fields[name]["value"] if fields[name]["status"] == "valid" else None

    total_value = total["value"] if total["status"] == "valid" else None

    # 5) same contract in a different file (e.g. a rescan)
    duplicate = check_by_order_form(
        valid("order_form_number"),
        {"customer_name": valid("customer_name"), "total_contract_value": total_value,
         "start_date": valid("start_date")},
        doc_id, seen,
    )

    # 6-7) link and compare with the CRM
    link = match_account(valid("customer_name"), valid("customer_email"), valid("customer_signer_email"),
                         accounts, contacts)
    crm = check_opportunity(link["matched_account_id"], total_value, valid("currency"), opportunities)

    # 8) decide and summarise
    decision = decide_action(duplicate, link, verified, crm)
    return {
        **result,
        "action": decision["action"],
        "reasons": decision["reasons"],
        "summary": summarize(decision, link, verified, duplicate),
        "duplicate": duplicate,
        "link": link,
        "crm": crm,
        "fields": fields,
        "derived": verified["derived"],
        "flags": verified["flags"],
        "reading": {"readers": document["readers"], "ocr_mean_confidence": document["ocr_mean_confidence"],
                    "warnings": document["warnings"]},
        "trace": extracted["trace"],
    }