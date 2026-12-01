"""Human review decisions are saved, appended (never overwritten) and read back."""
from pipeline.review import latest_review, load_reviews, save_review


def test_save_and_read_back(tmp_path):
    path = tmp_path / "review_decisions.json"
    assert load_reviews(path) == []

    save_review("DOC004", "needs_review", "ACC002", {}, "Signer confirmed by phone.", path=path)
    save_review("DOC007", "link_with_flags", "ACC004", {"payment_terms": "Net 30", "renewal": ""}, "", path=path)
    save_review("DOC004", "needs_review", "ACC001", {}, "Correction: it was ACC001.", path=path)

    reviews = load_reviews(path)
    assert len(reviews) == 3                                            # appended, nothing overwritten
    assert latest_review("DOC004", reviews)["account_id"] == "ACC001"    # newest decision wins
    assert reviews[1]["field_corrections"] == {"payment_terms": "Net 30"}  # empty answers are not saved
    assert latest_review("DOC001", reviews) is None