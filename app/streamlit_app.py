"""Minimal demo UI: see every result, and let a human finish what the pipeline handed over.

    streamlit run app/streamlit_app.py

The page has no logic of its own: it calls the pipeline and shows its output.
Human decisions are saved to output/review_decisions.json (see pipeline/review.py).
"""

import json
from pathlib import Path

import streamlit as st

from pipeline.account_match import load_crm
from pipeline.config import ACTION_FIELDS, DOCUMENTS_DIR, REFERENCE_DATE
from pipeline.pipeline import process_documents
from pipeline.review import latest_review, load_reviews, save_review

NEEDS_A_HUMAN = ("needs_review", "no_match", "link_with_flags")
STATUS_ICON = {"valid": "✅ valid", "flagged": "⚠️ flagged", "missing": "❌ missing", "not_applicable": "– n/a"}
SHOW_FIELDS = ("order_form_number", "customer_name", "provider_name", "customer_signer_name", *[
    f for f in ACTION_FIELDS if f not in ("customer_name", "provider_name")])

st.set_page_config(page_title="Order form review", layout="wide")


@st.cache_data(show_spinner="Running the pipeline (cached extractions, so this is quick)...")
def run_pipeline():
    return process_documents()


results = run_pipeline()
accounts, _ = load_crm()
account_names = {a["account_id"]: a["company_name"] for a in accounts}

# ---------------------------------------------------------------------------
# Sidebar: add a new document (the interview's "add a new case")
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("Add a document")
    upload = st.file_uploader("PDF or DOCX order form", type=["pdf", "docx"])
    if upload and st.button("Save to data/documents and re-run"):
        (DOCUMENTS_DIR / upload.name).write_bytes(upload.getvalue())
        st.cache_data.clear()
        st.rerun()
    st.caption("New documents are extracted with Gemini (needs GOOGLE_API_KEY in .env). "
               "Existing ones come from the cache.")

# ---------------------------------------------------------------------------
# 1) Overview of all documents
# ---------------------------------------------------------------------------
st.title("Order form extraction and account linking")
st.caption(f"Reference date {REFERENCE_DATE.isoformat()} · {len(results)} documents")

reviews = load_reviews()


def review_state(r):
    """What a person still has to do for this document.

    blocked:      no account linked yet (needs_review, no_match) - nothing happens until a person decides
    check fields: already linked, a person only confirms the flagged fields (link_with_flags)
    done:         a person has saved a decision
    -:            nothing to do (link, no_action)
    """
    if r["action"] not in NEEDS_A_HUMAN:
        return "-"
    if latest_review(r["doc_id"], reviews):
        return "done"
    return "check fields" if r["action"] == "link_with_flags" else "blocked"


st.dataframe(
    [{
        "Document": r["doc_id"],
        "Action": r["action"],
        "Account": (r.get("link") or {}).get("matched_account_id") or "-",
        "Human review": review_state(r),
        "Why it matters": r["summary"][1],
    } for r in results],
    hide_index=True,
    height=36 * (len(results) + 1) + 3,
)

# Review queue: make it obvious which documents are waiting for a person
blocked = [r["doc_id"] for r in results if review_state(r) == "blocked"]
to_check = [r["doc_id"] for r in results if review_state(r) == "check fields"]
done = [r["doc_id"] for r in results if review_state(r) == "done"]
waiting = blocked + to_check
automatic = len(results) - len(waiting) - len(done)
if waiting:
    lines = [f"**Review queue: {len(blocked)} blocked, {len(to_check)} to check** "
             f"({automatic} of {len(results)} documents needed no one)"]
    if blocked:
        lines.append(f"Blocked, no account linked yet: {', '.join(blocked)}")
    if to_check:
        lines.append(f"Linked, confirm the flagged fields: {', '.join(to_check)}")
    if done:
        lines.append(f"Already reviewed: {', '.join(done)}")
    st.warning("  \n".join(lines))
else:
    st.success("Review queue is empty: every handed-over document has a human decision.")

# ---------------------------------------------------------------------------
# 2) One document in detail
# ---------------------------------------------------------------------------
doc_ids = [r["doc_id"] for r in results]
first_waiting = doc_ids.index(waiting[0]) if waiting else 0   # open the first waiting document by default
state_by_doc = {r["doc_id"]: review_state(r) for r in results}
doc_id = st.selectbox(
    "Open a document", doc_ids, index=first_waiting,
    format_func=lambda d: f"{d}  ({next(r['action'] for r in results if r['doc_id'] == d)}"
                          f"{', ' + state_by_doc[d] if state_by_doc[d] in ('blocked', 'check fields') else ''})",
)
result = next(r for r in results if r["doc_id"] == doc_id)
action = result["action"]

show = {"link": st.success, "link_with_flags": st.warning, "no_action": st.info}.get(action, st.error)
show(f"**{action}**  \n{result['summary'][0]}  \n{result['summary'][1]}")

if result.get("fields"):
    rows = []
    for name in SHOW_FIELDS:
        field = result["fields"][name]
        rows.append({"Field": name, "Value": "" if field["value"] is None else str(field["value"]), "Status": STATUS_ICON.get(field["status"], field["status"]),
                     "Reason": field["reason"] or "",
                     "Evidence": f"line {field['line_start']}: {field['quote']}" if field.get("quote") else ""})
    total = result["derived"]["total_contract_value"]
    rows.append({"Field": "total_contract_value (computed)", "Value": "" if total["value"] is None else f"{total['value']:,.2f}",
                 "Status": STATUS_ICON.get(total["status"], total["status"]),
                 "Reason": total["reason"] or total.get("computation") or "", "Evidence": ""})
    st.dataframe(rows, hide_index=True)

left, right = st.columns(2)
with left:
    link = result.get("link")
    if link:
        st.subheader("Account")
        st.write(f"**{link['decision']}**: {link['reason']}")
        for line in link["evidence"]:
            st.write(f"- {line}")
        if link["candidates"]:
            st.caption("Candidates: " + ", ".join(f"{c['account_id']} (score {c['name_score']})" for c in link["candidates"]))
with right:
    if result.get("crm"):
        st.subheader("CRM check")
        st.write(f"**{result['crm']['status']}**: {result['crm']['reason']}")
    if result.get("duplicate"):
        st.subheader("Duplicate check")
        st.write(f"**{result['duplicate']['status']}**: {result['duplicate']['reason']}")

# ---------------------------------------------------------------------------
# 3) Human review: finish what the pipeline handed over
# ---------------------------------------------------------------------------
if action in NEEDS_A_HUMAN:
    st.divider()
    st.header("Human review")
    previous = latest_review(doc_id, reviews)
    if previous:
        st.success(f"Reviewed {previous['reviewed_at']}: account {previous['account_id'] or 'none'}, "
                   f"corrections {previous['field_corrections'] or 'none'}. {previous['note']}")

    with st.form(f"review_{doc_id}"):
        # Account: candidates first, then every account, then 'none'
        candidate_ids = [c["account_id"] for c in (result.get("link") or {}).get("candidates", [])]
        options = candidate_ids + [a for a in account_names if a not in candidate_ids] + ["NONE"]
        current = (result.get("link") or {}).get("matched_account_id")
        chosen = st.selectbox(
            "Which account does this contract belong to?", options,
            index=options.index(current) if current in options else 0,
            format_func=lambda a: "No existing account (create a new one)" if a == "NONE" else f"{a} - {account_names[a]}",
        )

        # Fields the pipeline could not confirm
        corrections = {}
        problem_fields = [n for n in ACTION_FIELDS if result.get("fields") and result["fields"][n]["status"] in ("flagged", "missing")]
        if problem_fields:
            st.write("Fields the pipeline could not confirm (leave empty if still unknown):")
        for name in problem_fields:
            field = result["fields"][name]
            corrections[name] = st.text_input(f"{name} ({field['status']}: {field['reason']})", key=f"{doc_id}_{name}")

        note = st.text_area("Note", placeholder="e.g. Checked the scan: Net 30 is ticked.")
        if st.form_submit_button("Save decision"):
            save_review(doc_id, action, None if chosen == "NONE" else chosen, corrections, note)
            st.rerun()
else:
    st.divider()
    st.header("Human review")
    st.info(f"Not needed for {doc_id}: the pipeline's action is **{action}**, so nothing was handed to a person. "
            "Pick a document marked 'blocked' or 'check fields' above to see the review form.")

# ---------------------------------------------------------------------------
with st.expander("Document text the LLM saw (numbered lines)"):
    cited = {f["line_start"] for f in (result.get("fields") or {}).values() if f.get("line_start")}
    if result.get("trace", {}).get("cache_file"):
        text = json.loads(Path(result["trace"]["cache_file"]).read_text(encoding="utf-8"))["document_text"]
        for line in text.splitlines():
            number = int(line[1:line.index("]")])
            st.text(("► " if number in cited else "  ") + line)     # ► = a line cited as evidence
    else:
        st.write("Not available for this document.")