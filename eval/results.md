# Evaluation results

12 documents, compared with `data/ground_truth.json`.

| Measure | Result |
|---|---|
| Correct action | 12/12 (100%) |
| Correct account (or correctly none) | 12/12 (100%) |
| Fields correct (status, and value when valid) | 96/96 (100%) |
| Field values correct, where a valid value was expected | 85/85 (100%) |
| Flag recall: problem fields that were flagged | 10/10 (100%) |
| Flag precision: flagged fields that were real problems | 10/10 (100%) |
| Incorrect automatic links (lower is better) | 0/9 (0%) |
| Documents sent to a human (review, no match, or flags) | 7/12 (58%) |

## Per field

| Field | Correct |
|---|---|
| buyer_name | 12/12 (100%) |
| contract_value | 12/12 (100%) |
| currency | 12/12 (100%) |
| start_date | 12/12 (100%) |
| term_months | 12/12 (100%) |
| renewal_type | 12/12 (100%) |
| renewal_notice_days | 12/12 (100%) |
| payment_terms | 12/12 (100%) |

## Per document

| Document | Challenge | Expected | Got | Account | Result |
|---|---|---|---|---|---|
| DOC001 | clean | link | link | ACC001 | pass |
| DOC002 | legal_suffix_variation | link | link | ACC007 | pass |
| DOC003 | name_typo | link | link | ACC008 | pass |
| DOC004 | ambiguous_account_match | needs_review | needs_review | - | pass |
| DOC005 | unknown_company | no_match | no_match | - | pass |
| DOC006 | complex_pricing_table | link | link | ACC003 | pass |
| DOC007 | scanned_document | link_with_flags | link_with_flags | ACC004 | pass |
| DOC008 | missing_payment_terms | link_with_flags | link_with_flags | ACC002 | pass |
| DOC009 | conflicting_contract_values | link_with_flags | link_with_flags | ACC010 | pass |
| DOC010 | ambiguous_renewal_clause | link_with_flags | link_with_flags | ACC006 | pass |
| DOC011 | subscription_plus_implementation_with_discount | link_with_flags | link_with_flags | ACC005 | pass |
| DOC012 | duplicate_upload | no_action | no_action | ACC004 | pass |

## Mismatches

None.
