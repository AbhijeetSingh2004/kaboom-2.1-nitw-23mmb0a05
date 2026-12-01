"""Human review decisions: what a person decided for a document the pipeline handed over.

Saved to output/review_decisions.json as a simple list, newest last. The pipeline's own
result is never overwritten: the human decision is recorded next to it, with who-what-when,
so both stay traceable.
"""

import json
from datetime import datetime

from .config import OUTPUT_DIR

REVIEW_FILE = OUTPUT_DIR / "review_decisions.json"


def load_reviews(path=REVIEW_FILE) -> list[dict]:
    """All saved review decisions (empty list if none yet)."""
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def save_review(doc_id: str, pipeline_action: str, account_id, field_corrections: dict, note: str,
                path=REVIEW_FILE) -> dict:
    """Record one human decision.

    account_id:        the account the reviewer chose, or None for 'no existing account'
    field_corrections: {field name: value typed by the reviewer} for flagged/missing fields
    """
    decision = {
        "doc_id": doc_id,
        "reviewed_at": datetime.now().isoformat(timespec="seconds"),
        "pipeline_action": pipeline_action,
        "account_id": account_id,
        "field_corrections": {k: v for k, v in field_corrections.items() if v not in (None, "")},
        "note": note.strip(),
    }
    reviews = load_reviews(path) + [decision]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(reviews, indent=2, ensure_ascii=False), encoding="utf-8")
    return decision


def latest_review(doc_id: str, reviews: list[dict]) -> dict | None:
    """The most recent decision for a document, if any."""
    matching = [r for r in reviews if r["doc_id"] == doc_id]
    return matching[-1] if matching else None