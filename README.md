# Kaboom AI take-home: 2.1 Order form terms extraction and account linking

- **Name: Abhijeet Singh**
- **College and roll number: NIT Warangal and 23MMB0A05**
- **Problem: 2.1 Order form terms extraction and account linking**

## Demo video



[Watch the demo](https://www.loom.com/share/b04242090d8b42f3bfd39167178dd8da)

## Setup

Tested on Windows 11 with Python 3.13, from a fresh clone.

**1. System tools** (needed only to read scanned PDFs):
- [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) (`winget install UB-Mannheim.TesseractOCR`)
- [Poppler](https://github.com/oschwartz10612/poppler-windows/releases), with its `bin` folder on PATH or set as `POPPLER_PATH`

**2. Python environment**
```cmd
git clone https://github.com/AbhijeetSingh2004/kaboom-2.1-nitw-23mmb0a05.git
cd kaboom-2.1-nitw-23mmb0a05
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
```

**3. Settings:** copy `.env.example` to `.env` and fill in the values:
```
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
POPPLER_PATH=            # only if Poppler is not on PATH
GOOGLE_API_KEY=          # Gemini key, only needed for documents not in the cache
GEMINI_MODEL=gemini-3.5-flash
```

Every extraction for the 12 sample documents is committed in `cache/`, so the pipeline, eval and tests reproduce the reported results **without an API key**. A key is only needed for a new document.

## How to run the demo

Run all commands from the repo root.

```cmd
python -m pipeline run                     :: all documents in data/documents -> output/report.md + output/results.json
python -m pipeline run path\to\file.pdf    :: one document
python -m pipeline read path\to\file.pdf   :: show the numbered text the LLM sees
streamlit run app\streamlit_app.py         :: review UI
```

**The UI (`localhost:8501`):**
- An overview of every document with its action, account and "why it matters" line.
- A **review queue** of documents handed to a human.
- For each document: every field with its status, reason and the source line it came from, plus the account, CRM and duplicate checks.
- A **human review form**: pick the account, correct flagged or missing fields, add a note. Decisions are saved to `output/review_decisions.json`; the pipeline's own result is never overwritten.
- A sidebar **upload** for adding a new order form, which goes through the same pipeline.

**Example two-line summary** (DOC010, from `output/report.md`):
> Larkmont Mutual Financial (ACC006): USD 45,000.00, 12-month term from 1 Feb 2026.
> Renewal terms are unclear, and the term ends in 61 days (31 Jan 2027). Check: renewal, notice_period_days.

`output/report.md` is the flagged-fields report: for every document, its action, its two-line summary, and each flagged or missing field with the reason.

**Adding a new case:**
1. Put a PDF or DOCX into `data/documents/` (or upload it in the UI sidebar).
2. Run `python -m pipeline run`. New documents are extracted with Gemini, so `GOOGLE_API_KEY` is needed.
3. To score it, add an entry to `data/ground_truth.json` in the same format as the existing ones, then run `python eval\run_eval.py`.

New CRM accounts or contacts go in `data/accounts.json` and `data/contacts.json`. `data/README.md` describes every field.

## How to run the evaluation set and your results

```cmd
python eval\run_eval.py      :: writes eval/results.md and eval/results.json
python -m pytest             :: 48 unit tests
```

The eval compares pipeline output with `data/ground_truth.json` (12 cases with expected outcomes). The pipeline itself never reads that file.

| Metric | Result |
|---|---|
| Final action correct | **12 / 12** |
| Account link correct | **12 / 12** |
| Field status and value correct (8 fields × 12 documents) | **96 / 96** |
| Incorrect auto-links (wrong account linked without a human) | **0 / 9** linked |
| Documents sent to a human | 7 / 12 (by design, see below) |

| Doc | Case | Pipeline result |
|---|---|---|
| DOC001 | Clean standard form | `link` ACC001 |
| DOC002 | Legal-style form; fee stated only per year (USD 44,000/yr × 24 months) | `link` ACC007, total 88,000 computed |
| DOC003 | Customer name misspelt ("Kestral & Finch Foods") | `link` ACC008 via fuzzy name and signer email domain |
| DOC004 | "Northwind Freight Logistics Ltd." is close to two accounts (scores 82.6 vs 81.5), no email anywhere | `needs_review`: won't pick between them |
| DOC005 | Customer not in the CRM | `no_match` |
| DOC006 | Table-heavy, EUR, European number format (96.000,00) | `link` ACC003 |
| DOC007 | Scanned form with tick boxes | `link_with_flags`: ticked boxes can't be confirmed from OCR |
| DOC008 | Payment terms missing entirely | `link_with_flags`: payment_terms |
| DOC009 | Summary box says 72,000, pricing table says 76,000; customer under its trading name (Pellmore Assurance) | `link_with_flags` ACC010: contract_value |
| DOC010 | Self-contradicting renewal clause, no notice period | `link_with_flags`: renewal and notice |
| DOC011 | Signed value 68,500 vs CRM opportunity 75,000 | `link_with_flags`: CRM mismatch |
| DOC012 | Rescan of DOC007 (different file, same order form number) | `no_action`: duplicate |

**Read this score with care.** The 12 cases were designed together with the pipeline, so a perfect score shows the rules do what they were built to do. It does not show how well they generalise. The honest test is unseen documents from templates I didn't write (see limitations).

## Architecture

```
document ─► 1 hash duplicate check
         ─► 2 read: DOCX / text PDF / scanned PDF (OCR) ─► numbered lines "[n] text"
         ─► 3 extract (Gemini via LangChain, structured output): value + exact quote + line number per field
         ─► 4 verify (plain Python): quote really in those lines? value follows from quote? conflicts?
         ─► 5 order-form-number duplicate check
         ─► 6 match CRM account (exact / alias / email domain / fuzzy, with thresholds)
         ─► 7 compare with CRM opportunity value
         ─► 8 decide action + two-line summary ─► report / UI / human review
```

The LLM is used only for step 3, reading the document. Everything that decides something (verification, derived values, matching, the final action) is deterministic Python, with every threshold in `src/pipeline/config.py`.

| Module (`src/pipeline/`) | Job |
|---|---|
| `ingest.py` | Read any DOCX/PDF/scan into numbered lines (table-aware, OCR with deskew) |
| `schemas.py`, `extract.py` | Pydantic schema, prompt, Gemini call, extraction cache |
| `verify.py` | Check each field against the source, compute total and end date, find conflicts |
| `account_match.py` | Link to a CRM account or hand to a human |
| `duplicate.py`, `crm_checks.py` | Duplicate uploads; CRM value consistency |
| `decide.py`, `pipeline.py`, `report.py` | Final action, summary, orchestration, report |
| `review.py`, `app/streamlit_app.py` | Human review decisions and UI |

## Assumptions

- Each file contains one order form, and the provider is always Kaboom Software, Inc.
- "Contract value" means the **total** value. If the form only states an annual or monthly fee, the total is computed (annual × term ÷ 12) and the calculation is shown.
- Dates are judged against a fixed reference date of **2026-12-01** (`data/config.json`), so "renews in N days" is reproducible.
- The opt-out deadline is the end date minus the notice period.
- A contract is compared with the account's closed-won opportunity. A value difference beyond `CRM_VALUE_TOLERANCE` is flagged, not corrected.
- An email domain is evidence for an account only if it belongs to that account or one of its contacts.

## Key design decisions and trade-offs

- **The LLM reads; Python decides.** The model must return each field with its exact quote and line number, and nulls when a field is missing. Python then checks the quote really appears in those lines and that the value follows from it (e.g. "Net 45" → 45). It also computes derived values instead of trusting the model's arithmetic. A wrong field is flagged on its own, and the rest of the document still goes through.
- **Never guess silently.** Anything uncertain gets a reason and goes to a human: two similar accounts, two different totals, contradictory renewal wording, unconfirmable tick boxes. The cost is more human reviews (7/12 here). I preferred that to a confident wrong link (0/9 wrong auto-links).
- **Deterministic account matching.** Exact name and aliases, then email domain, then fuzzy name score. To auto-link, the best score must be ≥ 85 and at least 10 points ahead of the runner-up. Anything from 60 up goes to review. I checked the thresholds for sensitivity: every case still gives the same result for match scores 80–89, margins 0–40 and review cutoffs 45–70, so the results don't hinge on one exact number.
- **Reproducibility.** Results are reproducible because every extraction is cached and committed. `temperature=0` alone was not enough: re-running DOC001 produced different (though equally valid) quotes. The cache key is the prompt version plus a hash of the document text, so changing the prompt or the document forces a fresh extraction. OCR text is cached too, because different Tesseract versions read scans slightly differently.
- **Template-independent.** No template-specific rules. The reader turns any layout into numbered lines, and tables keep their cells together on one line (`cell | cell`), so the same prompt and checks work on all templates.
- **Deliberately simple stack:** LangChain + Gemini for extraction, plain functions everywhere else.
  - No RAG: each order form fits in the context window, and conflicts can only be caught by seeing the whole document.
  - No LangGraph: the flow is a straight line.
  - No database: JSON files are enough at this scale and easy to inspect.
- **Duplicates:** an exact file hash catches re-uploads before any LLM call. The order form number catches rescans, but only counts as a duplicate if the key terms also match. Otherwise it's reported as a conflict.
- **Every claim is traceable.**
  - Each field in the report and UI shows its status, the reason for it, and the exact quote and line number it came from.
  - The two-line summary is built only from verified fields, never from raw LLM output.
  - Derived values (total, end date, renewal and opt-out dates) show their calculation.
  - Account links list their evidence (matched name, alias or email domain, and scores).
  - `output/results.json` keeps a trace for each document: the file hash, the reader used, OCR confidence, and the cache file holding the exact text sent to Gemini and its raw response.

## Synthetic data

Everything in `data/` is fictional (`.example` email domains). Details are in `data/README.md` and `data/TEMPLATES.md`.

- `accounts.json` (10), `contacts.json`, `opportunities.json`: a small CRM, with traps built in. Two "Northwind" accounts; Verabrook trading as Pellmore Assurance under a different domain; a CRM value that disagrees with the signed form.
- `ground_truth.json`: the expected values and action for each document. The cases were designed first, then the documents were generated from them.
- `documents/`: 12 order forms in four templates, generated by `generation/generate_contracts.py`.
  - Every template is written with python-docx and converted to PDF with LibreOffice.
  - Template A is delivered as DOCX; B and C as text PDFs.
  - D is rendered to an image with scan effects (rotation, noise, blur, JPEG artefacts) and saved as an image-only PDF.
- `generation/update_ground_truth.py`: a recorded correction to the answer key (explained under AI usage notes).

**Minimum mess required by the brief, and where it is:**

| Requirement | Document(s) |
|---|---|
| At least four different templates (PDF and DOCX) | A standard (DOCX): DOC001, 003, 005, 008 · B table-heavy (PDF): DOC006, 009, 011 · C legal-heavy (PDF): DOC002, 004, 010 · D scanned (image PDF): DOC007, 012 |
| Scanned-looking document | DOC007, DOC012 (skewed, noisy scans read with OCR) |
| Table-heavy document | DOC006, DOC009, DOC011 (pricing grids) |
| Merged header cells | Template B pricing table: "Item" spans two header rows, "Annual Fees" spans the year columns |
| Totals or footnote row | Template B: Subtotal, Discount and TOTAL rows plus a footnote row merged across all columns |
| Company not in the account list | DOC005 (Quillfeather Analytics) |
| "Nothing to do" / "ask a human" cases | DOC012 (duplicate, nothing to do); DOC004 and DOC005, plus the `link_with_flags` documents |
| Nicknames, typos, missing fields, contradictions | Pellmore / Verabrook alias (DOC009), "Kestral" typo (DOC003), two Northwind accounts (DOC004), missing payment terms (DOC008), conflicting totals (DOC009), contradictory renewal clause (DOC010), CRM mismatch (DOC011) |
| Distractor numbers | Quote numbers, subtotals, per-year totals, MSA dates, liability lookback, "RECEIVED" stamp dates |

## AI usage notes

- **Claude** helped design the dataset and cases, write the generator, and write and review the pipeline modules, tests and this README. I built it stage by stage, ran each stage on my machine and read every module so I can explain it.
- **ChatGPT** gave early plans and first drafts of some modules (extract, verify, matching), which I reviewed against my constraints. Several were rewritten: the draft `verify.py` only checked that a quote existed, not that the value followed from it, and the draft extraction cache included the model name in its key.
- **Gemini** (`gemini-3.5-flash`) is the extraction model at runtime.

**Where the AI was wrong, and how I caught it:**
- **The extraction model read a tick that may not be there.** On the scanned DOC007, OCR turned the checkbox marks into characters like `&)`. Gemini read that as "Net 30 is ticked" and returned it as found. On DOC012, a rescan of the same page, it did not.
- I caught this by comparing the two scans of the same form. The same input gave different answers, so the model was guessing.
- **Fix:** a deterministic rule that flags payment, renewal or notice terms when the cited lines list several options (e.g. Net 15 / Net 30 / Net 45 / Net 60). This sends the field to a human instead.
- **This also exposed a mistake in the AI-generated answer key,** which had assumed OCR would read tick boxes perfectly and so expected those fields to be "valid".
- `update_ground_truth.py` changes those fields to "flagged" in a visible, recorded step. The true values are kept in a note in the ground truth.
- The rule came first (the brief says never guess silently), and I would keep it even if it lowered the score. The score now separates "the system was wrong" from "the system correctly asked a human".

## Known limitations and what you would build next

**Limitations**
- **Small, co-designed eval set** (12 cases), so the perfect score is optimistic. The next step is a held-out set of order forms from templates I haven't seen.
- **Tick boxes in scans** can't be read from OCR text, so they are always sent to a human. **Next:** detect ticked boxes from the image, by checking how much of each box area is filled with ink.
- **Account matching uses only names, aliases and email domains,** not addresses or tax IDs. A company that rebrands with no alias recorded will go to review (which is the safe failure).
- **Human decisions are recorded, not applied.** `review_decisions.json` sits next to the pipeline result, but nothing writes it back to the CRM.
- **No amendments** (the stretch goal) **or multi-document contracts,** and one order form per file.
- **The Gemini free tier is rate-limited**, so large batches of new documents would need retries or a paid key.

**What I would build next**
1. A held-out eval set with templates I did not write.
2. Image-based checkbox detection.
3. Feeding human corrections back into the result and a CRM update step, with an audit trail.
4. Amendment handling: link an amendment to its original order form and apply the changes.