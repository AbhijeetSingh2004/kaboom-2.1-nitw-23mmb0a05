"""Duplicate document detection. No LLM, no database.

Within one run, documents are processed in file-name order, and `seen` (a plain
dict) remembers what has already been processed in that run. The first document
is the original; a later one that matches it is the duplicate.

Two checks:
  1. Exact file hash (before extraction): the same file uploaded twice.
     Cheap, certain, and it saves an LLM call.
  2. Order form number (after verification): the same contract in a different file,
     e.g. scanned twice (DOC012 is a rescan of DOC007, so the hashes differ).
     Only counts as a duplicate if the key terms match too; the same number with
     different terms may be a revised contract, so a human should look.

The caches are not used here on purpose: they are a speed-up, not a record of
decisions. Reading them would make every re-run flag each document as a
duplicate of itself.
"""


def new_registry() -> dict:
    """An empty record of what has been processed in this run."""
    return {"hashes": {}, "order_forms": {}}


def check_by_hash(sha256: str, doc_id: str, seen: dict) -> dict:
    """Has a file with exactly the same bytes already been processed in this run?"""
    original = seen["hashes"].get(sha256)
    if original and original != doc_id:
        return _result("duplicate", original, "file_hash",
                       f"Identical file to {original} (same SHA-256 hash).")
    seen["hashes"].setdefault(sha256, doc_id)
    return _result("new", None, None, "No earlier file with the same hash.")


def check_by_order_form(order_form_number: str | None, key_terms: dict, doc_id: str, seen: dict) -> dict:
    """Has the same contract (same order form number and same key terms) already been processed?

    order_form_number: the VERIFIED order form number, or None if it is not valid
    key_terms:         verified values that identify the contract, e.g.
                       {"customer_name": ..., "total_contract_value": ..., "start_date": ...}
    """
    if not order_form_number:
        return _result("new", None, None, "No verified order form number to compare.")

    number = _normalize_number(order_form_number)
    earlier = seen["order_forms"].get(number)
    if earlier is None or earlier["doc_id"] == doc_id:
        seen["order_forms"][number] = {"doc_id": doc_id, "key_terms": key_terms}
        return _result("new", None, None, "No earlier document with this order form number.")

    different = [name for name, value in key_terms.items() if earlier["key_terms"].get(name) != value]
    if not different:
        return _result("duplicate", earlier["doc_id"], "order_form_number",
                       f"Same order form number ({order_form_number}) and same key terms as {earlier['doc_id']}.")
    return _result("conflict", earlier["doc_id"], "order_form_number",
                   f"Same order form number as {earlier['doc_id']}, but different "
                   + ", ".join(different) + ": possibly a revised contract; a human should check.")


def _normalize_number(number: str) -> str:
    """'of-2024-208 ' -> 'OF2024208': ignore case, spaces and dashes."""
    return "".join(ch for ch in number.upper() if ch.isalnum())


def _result(status: str, duplicate_of, matched_on, reason: str) -> dict:
    """status: 'new', 'duplicate', or 'conflict' (same number, different terms)."""
    return {
        "status": status,
        "is_duplicate": status == "duplicate",
        "duplicate_of": duplicate_of,
        "matched_on": matched_on,
        "reason": reason,
    }