"""Step 9: write the results. output/results.json (everything, for tools and the eval) and
output/report.md (for people: one table, then each document's summary, flags and evidence)."""

import json

from .config import OUTPUT_DIR, REFERENCE_DATE


def write_outputs(results: list[dict], output_dir=OUTPUT_DIR) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path, md_path = output_dir / "results.json", output_dir / "report.md"
    json_path.write_text(json.dumps(results, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    md_path.write_text(render_report(results), encoding="utf-8")
    return {"json": json_path, "report": md_path}


def render_report(results: list[dict]) -> str:
    lines = [f"# Order form run (reference date {REFERENCE_DATE.isoformat()})", "",
             "| Document | Action | Account | Total | Flagged fields |", "|---|---|---|---|---|"]
    for r in results:
        account = (r.get("link") or {}).get("matched_account_id") or "-"
        total = (r.get("derived") or {}).get("total_contract_value") or {}
        currency = ((r.get("fields") or {}).get("currency") or {}).get("value") or ""
        total_text = f"{currency} {total['value']:,.2f}" if total.get("status") == "valid" else "-"
        flagged = ", ".join(sorted({f["field"] for f in r.get("flags", [])})) or "-"
        lines.append(f"| {r['doc_id']} | **{r['action']}** | {account} | {total_text} | {flagged} |")

    for r in results:
        lines += ["", f"## {r['doc_id']} ({r['file']}): {r['action']}", "", f"> {r['summary'][0]}  ", f"> {r['summary'][1]}", ""]
        if r.get("flags"):
            lines += ["**Flagged fields**", "", "| Field | Why | Evidence |", "|---|---|---|"]
            for flag in r["flags"]:
                field = (r.get("fields") or {}).get(flag["field"]) or {}
                evidence = (f"line {field['line_start']}: \"{field['quote']}\"" if field.get("quote") else "-")
                lines.append(f"| {flag['field']} | {flag['reason']} | {evidence.replace('|', '/')} |")
            lines.append("")
        if r.get("link"):
            link = r["link"]
            lines.append(f"**Account:** {link['decision']}: {link['reason']}")
            lines += [f"- {e}" for e in link["evidence"]]
            lines.append("")
        if r.get("crm"):
            lines.append(f"**CRM:** {r['crm']['status']}: {r['crm']['reason']}")
        if not r.get("link"):
            lines += [f"- {reason}" for reason in r["reasons"]]
    return "\n".join(lines) + "\n"