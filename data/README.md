# Synthetic dataset

A small fictional world for **Problem 2.1: Order form terms extraction and account linking**. It holds CRM records for a fictional B2B software vendor and 12 order form documents, and for every document it records the answer the pipeline should give.

Everything here is fictional: companies, people, addresses and contracts. All email addresses and company domains use the reserved `.example` top-level domain, so none can belong to a real organisation. No real people, signatures or scraped data are included.

---

## 1. What's in this folder

| Path | What it is | Who uses it |
|---|---|---|
| `accounts.json` | 10 CRM accounts (`ACC001`–`ACC010`) | pipeline (linking) |
| `contacts.json` | 20 CRM contacts (`CON001`–`CON020`) | pipeline (linking) |
| `opportunities.json` | 10 CRM opportunities (`OPP001`–`OPP010`) | pipeline (CRM consistency checks) |
| `config.json` | the fixed reference date (`2026-12-01`) | pipeline and eval |
| `documents/` | **the pipeline's input**: 12 order forms (`DOC001`–`DOC012`), 4 as `.docx` and 8 as `.pdf` | pipeline |
| `documents/docx/` | editable Word sources of all 12 documents | people only, **not** the pipeline |
| `documents/manifest.json` | per document: input file, format, template, SHA-256, scan settings, generated or external | reference |
| `ground_truth.json` | the expected answer for every document | eval **only**, never the pipeline |
| `generation/generate_contracts.py` | rebuilds `documents/` from `ground_truth.json` | maintainers |
| `TEMPLATES.md` | design notes for the four document templates | people |

**Rules for the pipeline:**
- Read only the top level of `documents/` (`*.pdf`, `*.docx`).
- Never read `documents/docx/`. It contains clean text versions of the scanned documents, which would bypass the OCR challenge.
- Never read `ground_truth.json` or anything in `generation/`. They are the answer key.
- Find documents by listing the folder, not from `manifest.json`, so documents added by hand are picked up too.
- Use `config.json`'s `reference_date` as "today" for every date calculation, never the system clock.

---

## 2. The scenario

- **Seller:** *Kaboom Software, Inc.*, a fictional vendor of enterprise workflow automation software. It is the seller on every order form.
- **Reference date:** **2026-12-01**, stored in `config.json`. "Renews in N days" and "notice deadline passed" are measured from this date, so results are the same on any machine and any day.

---

## 3. CRM data

### Accounts (10)
Spread across logistics, manufacturing, healthcare, retail, financial services, energy, food manufacturing and life sciences, in tiers 1–3. Each account has a name, aliases, a domain, an industry and a tier.

Built-in linking difficulty:

| Account | Difficulty |
|---|---|
| ACC001 *Northwind Logistics Group* / ACC002 *Northwind Freight Solutions* | Deliberately similar names. ACC002's domain (`nwfreight.example`) doesn't spell out the name. |
| ACC004 *Calder Ridge Health Network* (`crhn.example`), ACC008 *Kestrel & Finch Foods* (`kfoods.example`) | Domain matches only through an abbreviation. |
| ACC009 *Solenne Biologics* | No aliases at all. |
| ACC010 *Verabrook Insurance Group* | Rebranded. The domain (`pellmore.example`) and one alias still use the former name *Pellmore Assurance*. |

### Contacts (20)
A mix of decision makers, champions, procurement and technical evaluators, with deliberate messiness:

| Contact | Mess |
|---|---|
| CON012 | Missing job title |
| CON016 | Duplicate of CON015 (same person): title written as "Dir. Operations", email capitalised differently |
| CON020 | Email on `verabrook.example`, while the account domain is still `pellmore.example` |
| CON006 | Name spelled "Jonathon", email spells "jonathan" |

ACC008 has 3 records (2 people plus the duplicate) and ACC009 has 1. Every other account has 2.

### Opportunities (10)
7 `closed_won`, 1 `legal_review` (OPP006), 1 `closed_lost` (OPP009) and 1 `proposal` (OPP010). `expected_value` means the expected **total** contract value. Deliberate inconsistency: **OPP005 (Brightcart) says USD 75,000, but the signed contract (DOC011) totals USD 68,500.**

Contracts link to **accounts**, not opportunities, and an opportunity is optional context. Four documents deliberately have no opportunity:
- DOC004: the account is ambiguous.
- DOC005: the company is not in the CRM.
- DOC009: an older contract signed before the rebrand.
- DOC010: a departmental contract that predates OPP006, which is still in legal review.

---

## 4. The 12 documents and their expected outcomes

| Doc | Template | Format | Buyer as written | Expected account | Value | Challenge | Expected outcome |
|---|---|---|---|---|---|---|---|
| DOC001 | A | docx | Northwind Logistics Group | ACC001 | USD 120,000 / 36 mo | Clean baseline | `link` |
| DOC002 | C | pdf | Ember Coast Energy, L.L.C. | ACC007 | USD 88,000 / 24 mo | Legal suffix not in the CRM; fee stated **only per year** (USD 44,000), so the total must be computed | `link` |
| DOC003 | A | docx | Kestral & Finch Foods | ACC008 | USD 42,000 / 24 mo | Typo in company name ("Kestral") | `link` |
| DOC004 | C | pdf | Northwind Freight Logistics Ltd. | **none** (candidates ACC001, ACC002) | USD 60,000 / 12 mo | Name fits two accounts; no email, domain or known contact | `needs_review` |
| DOC005 | A | docx | Quillfeather Analytics Ltd | **none** | USD 30,000 / 12 mo | Company not in the CRM | `no_match` |
| DOC006 | B | pdf | Halvorsen Precision Manufacturing AS | ACC003 | EUR 96,000 / 36 mo | Pricing table: merged headers, discount, totals and footnote rows; European number format | `link` |
| DOC007 | D | pdf (scan) | Calder Ridge Health Network | ACC004 | GBP 150,000 / 24 mo | Image-only PDF (OCR); UK dates; checkboxes. **Ends 2026-12-31 (30 days after the reference date) and the 60-day opt-out deadline has passed** | `link` |
| DOC008 | A | docx | Northwind Freight Solutions | ACC002 | USD 54,000 / 12 mo | **Payment terms missing**; no auto-renew; exact name despite the similar ACC001 | `link` |
| DOC009 | B | pdf | Pellmore Assurance Ltd. | ACC010 | **flagged**: 72,000 vs 76,000 | Summary box and pricing table disagree; signed under the former company name | `link_with_flags` |
| DOC010 | C | pdf | Larkmont Mutual Financial | ACC006 | USD 45,000 / 12 mo | **Renewal clause contradicts itself**, with no notice period; ends 2027-01-31 (61 days) | `link_with_flags` |
| DOC011 | B | pdf | Brightcart Retail Holdings | ACC005 | USD 68,500 / 24 mo | Subscription + one-time implementation − discount; **CRM opportunity says 75,000** | `link_with_flags` |
| DOC012 | D | pdf (scan) | Calder Ridge Health Network | ACC004 | GBP 150,000 / 24 mo | **Second scan of DOC007**: same contract and order form number, different file | `no_action` (duplicate of DOC007) |

### The four kinds of outcome
| `expected_action` | Meaning |
|---|---|
| `link` | Account and fields are confident; save the contract against the account. |
| `link_with_flags` | The account is certain, but one or more fields failed the self-check. Link it, and send only those fields to a person. |
| `needs_review` / `no_match` | **Ask a human.** The account can't be determined confidently (two candidates, or none). Never auto-link. |
| `no_action` | **Nothing to do.** The document was understood, and the correct response is to change nothing (a duplicate). |

### Total vs annual value
`contract_value` is always the **total contract value** (what the customer pays over the whole term), and it is the value to extract. `annual_contract_value` is recorded separately and excludes one-time fees: DOC011's annual value is 25,000 because the implementation fee is one-time.

---

## 5. `ground_truth.json` field reference

One record per document. All records have the same 26 fields; fields that don't apply are `null`.

| Field | Meaning |
|---|---|
| `document_id` | `DOC001`… Matches the input file name. Never changes once assigned. |
| `template_id` | `TEMPLATE_A`–`TEMPLATE_D`, or any label (e.g. `EXTERNAL`) for documents added by hand |
| `buyer_name_as_written` | The buyer exactly as printed, typos included (`null` if absent) |
| `seller_name` | Always `Kaboom Software, Inc.` |
| `expected_account_id` | The correct account, or `null` when the pipeline must not link |
| `candidate_account_ids` | Accounts a reviewer should consider (two for DOC004) |
| `account_match_expected` | How the match should be found: `exact_name`, `legal_suffix_variant`, `fuzzy_typo`, `alias_former_name`, `ambiguous`, `no_match` |
| `opportunity_id` | Related CRM opportunity, or `null` |
| `signer_name_as_written`, `signer_contact_id` | Customer signatory, and their CRM contact if they exist in the CRM |
| `contract_value` | **Total** contract value to extract; `null` when the field is flagged |
| `value_candidates` | The conflicting values when the document disagrees with itself (DOC009) |
| `annual_contract_value` | Recurring annual value (excludes one-time fees) |
| `duplicate_of` | The original document for a duplicate upload (DOC012 → DOC007) |
| `currency` | ISO code: USD, EUR or GBP |
| `value_type` | How the document states the value: `stated_total`, `annual_fee_times_term`, `line_items_total`, `conflicting` |
| `start_date`, `end_date` | ISO dates; `end_date` = start + term − 1 day |
| `term_months` | Initial term length |
| `renewal_type` | `auto_renew`, `no_auto_renew`, or `null` if ambiguous |
| `renewal_notice_days` | Days of notice needed to stop renewal, or `null` |
| `payment_terms` | e.g. `Net 30`, or `null` if missing |
| `expected_field_statuses` | Per field: `valid`, `missing`, `flagged`, `not_applicable`. For `account_link`: `linked`, `needs_review`, `no_match`. DOC011 also has `crm_value_consistency: flagged` |
| `expected_action` | See section 4 |
| `challenge_type` | Short label for the scenario |
| `notes_for_document_generation` | What the document must look like, in plain words |

**Convention:** when a field is `missing` or `flagged`, its expected value is `null`. The pipeline should output nothing for that field and raise a flag, never a guess.

---

## 6. The four templates

| Template | Style | Delivered as | Documents | What makes it hard |
|---|---|---|---|---|
| A | Standard order form: party block, label/value table, short clauses | `.docx` | DOC001, 003, 005, 008 | Easy layout; difficulty comes from the content (typo, unknown company, missing field) |
| B | Table-heavy quote: pricing table with merged headers ("Item" spans two rows, "Annual Fees" spans the year columns), subtotal, discount, **TOTAL** and **footnote** rows, plus an order summary box | `.pdf` | DOC006, 009, 011 | Choosing the right total; per-year totals and subtotals act as decoys; European number format |
| C | Legal prose: numbered clauses, every term inside a sentence, no tables | `.pdf` | DOC002, 004, 010 | Terms in words ("twenty-four (24) months"); decoy numbers (12-month liability lookback, MSA date, 12-month renewal period) |
| D | Pre-printed boxed paper form, then **scanned**: rotation, noise, blur, JPEG artefacts, no text layer | `.pdf` (image only) | DOC007, 012 | Needs OCR; payment and renewal are **checkboxes**; "RECEIVED" stamp date as a decoy |

Fuller layout and wording notes are in `TEMPLATES.md`.

---

## 7. How the data was generated

The dataset was built in reviewed stages, with AI assistance (Claude) under the author's direction:

1. **Case design first:** the hard, negative and human-review cases were decided before any data, and the CRM world was built to produce exactly those cases.
2. **CRM records** (`accounts`, `contacts`, `opportunities`): drafted as JSON, reviewed, then frozen. IDs never change once assigned.
3. **Ground truth** (`ground_truth.json`): the true terms and the expected outcome for every document. This is the single source of truth.
4. **Template design** (`TEMPLATES.md`).
5. **Documents:** rendered by `generate_contracts.py` from the ground truth. **No LLM writes contract text**, because an LLM can paraphrase and silently change a value, which would corrupt the answer key.

**How the generator keeps documents faithful to the ground truth:**
- Every buyer, value, date, term, renewal clause and payment term is read from `ground_truth.json`; nothing is typed in by hand.
- Layout-only details (addresses, order form numbers, signature dates, table line items, scan settings) live in a `RENDER` dictionary inside the script. Line items are **asserted** to add up to the ground-truth total.
- Fields the ground truth marks missing are not printed at all. DOC008 has no payment wording of any kind.
- After rendering, each document's text is read back and checked against the ground truth, including that missing values do **not** appear. The two scans are checked for having no text layer, and are OCR'd for an informational report.
- A fixed seed (`20261201`) and pinned PDF timestamps make the scanned documents byte-identical across runs on the same machine.

---

## 8. Regenerating the documents

**Requirements**
- Python packages: `pip install python-docx Pillow numpy`
- LibreOffice (`soffice`), used for DOCX → PDF conversion
- poppler (`pdftoppm`, `pdftotext`): `brew install poppler` / `apt install poppler-utils`
- Optional: Tesseract, for the OCR report on the scanned documents

**Run** (from the repo root):
```bash
python data/generation/generate_contracts.py                 # all documents
python data/generation/generate_contracts.py --only DOC006   # selected documents
```
Each document prints `ok` or `FAIL`. The script exits with code 1 if any generated document fails its ground-truth check. It never modifies the JSON files in `data/`.

---

## 9. Adding your own case

A case is **a document file plus one ground-truth record**. There are two ways to add one.

### A. Bring your own document (no code changes)
1. Save the file as `data/documents/DOC013.pdf` or `data/documents/DOC013.docx`. The next free ID becomes the file name.
2. Add a record for `DOC013` to `ground_truth.json` with all 26 fields (copy an existing record and edit it). Set `template_id` to any label, e.g. `"EXTERNAL"`.
3. Optional sanity check: `python data/generation/generate_contracts.py --only DOC013`. The generator **never builds, changes or deletes** a document that has no `RENDER` entry. It only checks the file against your record and prints `ext` (matches), `WARN` (disagrees, usually a typo in the record) or "image-only, not checkable".
4. Run the pipeline and the eval. The new case is included automatically.

### B. Generate a document with one of the four templates
1. Add the ground-truth record (as above), with `template_id` set to one of `TEMPLATE_A`–`TEMPLATE_D`.
2. Add a `"DOC013": dict(...)` entry to `RENDER` in `generate_contracts.py`:

   | Template | Required RENDER keys |
   |---|---|
   | A | `order_form_no`, `effective_date`, `address`, `product` |
   | B | the above, plus `quote_no`, `years`, `line_items`, `discount_rows`, `footnote` |
   | C | the above, plus `msa_date` |
   | D | the above, plus `scan` (`rotation`, `seed_offset`, `crop`); `stamp` is optional |

   A signer who isn't in the CRM also needs `signer_title` (and `contact_email` if an email should be printed).
3. Run `python data/generation/generate_contracts.py --only DOC013`. Mistakes are caught with a clear message, for example a signature date after the start date, line items that don't add up, a signer from another account, or a payment term the scanned form can't show (only Net 15/30/45/60).

---

## 10. Assumptions and known limitations

- **One seller.** Kaboom Software, Inc. is the seller on every document; only the buyer varies.
- **No currency conversion.** Values are compared in the contract's own currency.
- **Reference date is fixed** at 2026-12-01 (see `config.json`).
- **The generator's read-back check confirms presence, not position.** It proves each ground-truth value appears in the document, not that it appears in the right field. For DOC009 it confirms both conflicting values exist, but not which one sits in which box.
- **Layout can vary slightly between machines** if fonts differ (LibreOffice substitutes missing fonts), so file hashes of text PDFs are only stable on the same setup.
- **OCR is imperfect by design.** On the scans, Tesseract misses some fields (e.g. the ticked payment checkbox), which is what makes them a real test.
- **CRM files are JSON**, not CSV exports.
- **Not included yet:** the stretch-goal amendment and an unsigned-draft negative case.
