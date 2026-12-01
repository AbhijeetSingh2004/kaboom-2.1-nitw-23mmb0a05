# Evaluation

The evaluation set is the 12 cases in `data/ground_truth.json` (expected values,
field statuses, account and action for every document; see `data/README.md`).

Run it from the repo root:

    python eval/run_eval.py

It runs the full pipeline (using the committed caches, so no API key is needed),
compares each result with the ground truth, and writes:

- `eval/results.md`: scores and every mismatch, in plain words
- `eval/results.json`: every comparison, field by field

Scored: correct action, correct account (or correctly none), field status and value
for the 8 brief fields, flag precision and recall, incorrect automatic links, and
how many documents are sent to a human. The ground truth is read only here; the
pipeline never sees it.