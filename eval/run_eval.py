"""Evaluation: run the pipeline on every document and compare with data/ground_truth.json.

    python eval/run_eval.py

Writes eval/results.md (readable report) and eval/results.json (all comparisons).
This is the ONLY place the ground truth is read; the pipeline never sees it.

What is scored:
  - action        link / link_with_flags / needs_review / no_match / no_action
  - account       the right account, or correctly none
  - fields        for the 8 brief fields: the status (valid / missing / flagged /
                  not_applicable) and, when the field is valid, the value
  - flags         precision and recall of flagged-or-missing fields
  - safety        incorrect automatic links, and how many documents go to a human
"""

import json
import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
GROUND_TRUTH_PATH = EVAL_DIR.parent / "data" / "ground_truth.json"

# ground-truth field -> (where the pipeline puts it, its name there, ground-truth value key)
FIELD_MAP = {
    "buyer_name":          ("fields",  "customer_name",        "buyer_name_as_written"),
    "contract_value":      ("derived", "total_contract_value", "contract_value"),
    "currency":            ("fields",  "currency",             "currency"),
    "start_date":          ("fields",  "start_date",           "start_date"),
    "term_months":         ("fields",  "term_months",          "term_months"),
    "renewal_type":        ("fields",  "renewal",              "renewal_type"),
    "renewal_notice_days": ("fields",  "notice_period_days",   "renewal_notice_days"),
    "payment_terms":       ("fields",  "payment_terms",        "payment_terms"),
}
LINK_STATUS = {"matched": "linked", "human_review": "needs_review", "no_match": "no_match"}
NEEDS_A_HUMAN = {"needs_review", "no_match", "link_with_flags"}


def evaluate(results: list[dict], ground_truth: list[dict]) -> dict:
    """Compare pipeline results with the ground truth. Pure function: easy to test."""
    by_id = {r["doc_id"]: r for r in results}
    documents = [_compare_document(gt, by_id.get(gt["document_id"])) for gt in ground_truth]

    field_checks = [f for d in documents for f in d["fields"]]
    expected_flags = [f for f in field_checks if f["expected_status"] in ("flagged", "missing")]
    pipeline_flags = [f for f in field_checks if f["got_status"] in ("flagged", "missing")]
    auto_links = [d for d in documents if d["got_action"] in ("link", "link_with_flags")]

    def share(items, total):
        return {"correct": items, "total": total, "rate": round(items / total, 3) if total else None}

    summary = {
        "documents": len(documents),
        "action": share(sum(d["action_ok"] for d in documents), len(documents)),
        "account": share(sum(d["account_ok"] for d in documents), len(documents)),
        "fields": share(sum(f["ok"] for f in field_checks), len(field_checks)),
        "field_values": share(sum(f["ok"] for f in field_checks if f["expected_status"] == "valid"),
                              sum(f["expected_status"] == "valid" for f in field_checks)),
        "flag_recall": share(sum(f["got_status"] in ("flagged", "missing") for f in expected_flags), len(expected_flags)),
        "flag_precision": share(sum(f["expected_status"] in ("flagged", "missing") for f in pipeline_flags), len(pipeline_flags)),
        "incorrect_auto_links": share(sum(not d["account_ok"] for d in auto_links), len(auto_links)),
        "sent_to_human": share(sum(d["got_action"] in NEEDS_A_HUMAN for d in documents), len(documents)),
    }
    per_field = {
        name: share(sum(f["ok"] for f in field_checks if f["field"] == name),
                    sum(f["field"] == name for f in field_checks))
        for name in FIELD_MAP
    }
    return {"summary": summary, "per_field": per_field, "documents": documents}


def _compare_document(gt: dict, result: dict | None) -> dict:
    doc_id = gt["document_id"]
    if result is None:
        result = {"action": "missing_result"}

    link = result.get("link") or {}
    got_account = link.get("matched_account_id")
    got_link_status = LINK_STATUS.get(link.get("decision"))
    expected_link_status = gt["expected_field_statuses"]["account_link"]

    fields = [_compare_field(name, gt, result) for name in FIELD_MAP]
    mismatches = [f"{f['field']}: expected {f['expected_status']} {f['expected_value']!r}, "
                  f"got {f['got_status']} {f['got_value']!r}" for f in fields if not f["ok"]]

    crm_ok = True
    if "crm_value_consistency" in gt["expected_field_statuses"]:
        crm_ok = bool((result.get("crm") or {}).get("flagged")) == (gt["expected_field_statuses"]["crm_value_consistency"] == "flagged")
        if not crm_ok:
            mismatches.append("crm: expected the CRM value mismatch to be flagged")

    action_ok = result.get("action") == gt["expected_action"]
    account_ok = got_account == gt["expected_account_id"] and (got_link_status == expected_link_status or not link)
    if not action_ok:
        mismatches.insert(0, f"action: expected {gt['expected_action']}, got {result.get('action')}")
    if not account_ok:
        mismatches.insert(0, f"account: expected {gt['expected_account_id']} ({expected_link_status}), "
                             f"got {got_account} ({got_link_status})")

    return {
        "doc_id": doc_id,
        "challenge": gt["challenge_type"],
        "expected_action": gt["expected_action"],
        "got_action": result.get("action"),
        "action_ok": action_ok,
        "expected_account": gt["expected_account_id"],
        "got_account": got_account,
        "account_ok": account_ok,
        "crm_ok": crm_ok,
        "fields": fields,
        "mismatches": mismatches,
    }


def _compare_field(name: str, gt: dict, result: dict) -> dict:
    section, pipeline_name, gt_key = FIELD_MAP[name]
    expected_status = gt["expected_field_statuses"][name]
    expected_value = gt[gt_key]
    got = (result.get(section) or {}).get(pipeline_name) or {}
    got_status, got_value = got.get("status"), got.get("value")

    ok = got_status == expected_status
    if ok and expected_status == "valid":
        ok = _same_value(expected_value, got_value)
    return {"field": name, "expected_status": expected_status, "expected_value": expected_value,
            "got_status": got_status, "got_value": got_value, "ok": ok}


def _same_value(expected, got) -> bool:
    if expected is None or got is None:
        return expected is got
    if isinstance(expected, (int, float)):
        try:
            return abs(float(expected) - float(got)) < 0.01
        except (TypeError, ValueError):
            return False
    return " ".join(str(expected).split()).casefold() == " ".join(str(got).split()).casefold()


# ---------------------------------------------------------------------------
def render_markdown(report: dict) -> str:
    s = report["summary"]

    def pct(item):
        return f"{item['correct']}/{item['total']} ({item['rate']:.0%})" if item["total"] else "n/a"

    lines = [
        "# Evaluation results", "",
        f"{s['documents']} documents, compared with `data/ground_truth.json`.", "",
        "| Measure | Result |", "|---|---|",
        f"| Correct action | {pct(s['action'])} |",
        f"| Correct account (or correctly none) | {pct(s['account'])} |",
        f"| Fields correct (status, and value when valid) | {pct(s['fields'])} |",
        f"| Field values correct, where a valid value was expected | {pct(s['field_values'])} |",
        f"| Flag recall: problem fields that were flagged | {pct(s['flag_recall'])} |",
        f"| Flag precision: flagged fields that were real problems | {pct(s['flag_precision'])} |",
        f"| Incorrect automatic links (lower is better) | {pct(s['incorrect_auto_links'])} |",
        f"| Documents sent to a human (review, no match, or flags) | {pct(s['sent_to_human'])} |",
        "", "## Per field", "", "| Field | Correct |", "|---|---|",
    ]
    lines += [f"| {name} | {pct(item)} |" for name, item in report["per_field"].items()]
    lines += ["", "## Per document", "", "| Document | Challenge | Expected | Got | Account | Result |", "|---|---|---|---|---|---|"]
    for d in report["documents"]:
        verdict = "pass" if not d["mismatches"] else f"{len(d['mismatches'])} mismatch(es)"
        lines.append(f"| {d['doc_id']} | {d['challenge']} | {d['expected_action']} | {d['got_action']} | "
                     f"{d['got_account'] or '-'} | {verdict} |")
    failures = [d for d in report["documents"] if d["mismatches"]]
    lines += ["", "## Mismatches", ""]
    if not failures:
        lines.append("None.")
    for d in failures:
        lines.append(f"**{d['doc_id']}** ({d['challenge']})")
        lines += [f"- {m}" for m in d["mismatches"]]
        lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    from pipeline.pipeline import process_documents   # the pipeline itself never reads the ground truth

    ground_truth = json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))
    results = process_documents()
    report = evaluate(results, ground_truth)

    (EVAL_DIR / "results.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    (EVAL_DIR / "results.md").write_text(render_markdown(report), encoding="utf-8")

    s = report["summary"]
    print(f"Actions {s['action']['correct']}/{s['action']['total']}, accounts {s['account']['correct']}/{s['account']['total']}, "
          f"fields {s['fields']['correct']}/{s['fields']['total']}, "
          f"incorrect auto-links {s['incorrect_auto_links']['correct']}/{s['incorrect_auto_links']['total']}")
    for d in report["documents"]:
        for mismatch in d["mismatches"]:
            print(f"  {d['doc_id']}: {mismatch}")
    print(f"Wrote {EVAL_DIR / 'results.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())