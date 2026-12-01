"""Duplicate detection tests: an exact re-upload (same hash), a rescan (same contract,
different file), and a same-number-different-terms conflict."""
import shutil

from pipeline.duplicate import check_by_hash, check_by_order_form, new_registry
from pipeline.ingest import file_sha256, list_documents

DOC001 = next(p for p in list_documents() if p.stem == "DOC001")
TERMS = {"customer_name": "Calder Ridge Health Network", "total_contract_value": 150000.0, "start_date": "2025-01-01"}


def test_new_document():
    seen = new_registry()
    result = check_by_hash(file_sha256(DOC001), "DOC001", seen)
    assert result["status"] == "new" and result["duplicate_of"] is None


def test_exact_copy_is_a_duplicate(tmp_path):
    copy = tmp_path / "DOC013.docx"
    shutil.copy(DOC001, copy)                                   # same bytes, different file name
    seen = new_registry()
    check_by_hash(file_sha256(DOC001), "DOC001", seen)
    result = check_by_hash(file_sha256(copy), "DOC013", seen)
    assert result["is_duplicate"] and result["duplicate_of"] == "DOC001"
    assert result["matched_on"] == "file_hash"


def test_same_document_processed_again_is_not_its_own_duplicate():
    seen = new_registry()
    check_by_hash("abc123", "DOC001", seen)
    assert check_by_hash("abc123", "DOC001", seen)["status"] == "new"


def test_rescan_is_caught_by_order_form_number():
    seen = new_registry()                                       # DOC012 is a rescan of DOC007:
    check_by_order_form("OF-2024-208", TERMS, "DOC007", seen)   # different hash, same contract
    result = check_by_order_form("OF-2024-208", TERMS, "DOC012", seen)
    assert result["is_duplicate"] and result["duplicate_of"] == "DOC007"
    assert result["matched_on"] == "order_form_number"


def test_same_number_but_different_terms_goes_to_a_human():
    seen = new_registry()
    check_by_order_form("OF-2024-208", TERMS, "DOC007", seen)
    revised = dict(TERMS, total_contract_value=165000.0)
    result = check_by_order_form("OF-2024-208", revised, "DOC013", seen)
    assert result["status"] == "conflict" and not result["is_duplicate"]
    assert "total_contract_value" in result["reason"]


def test_missing_order_form_number_is_treated_as_new():
    assert check_by_order_form(None, TERMS, "DOC014", new_registry())["status"] == "new"