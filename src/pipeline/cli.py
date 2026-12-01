"""Command line: python -m pipeline <command>

    python -m pipeline run                              # every document in data/documents
    python -m pipeline run data/documents/DOC011.pdf    # one or more files
    python -m pipeline read data/documents/DOC006.pdf   # show the numbered lines the LLM sees
"""

import argparse

from . import ingest


def cmd_run(args) -> None:
    from .pipeline import process_documents          # imported here so 'read' works without an API setup
    from .report import write_outputs

    results = process_documents(args.paths or None)
    paths = write_outputs(results)
    print(f"{'Document':<10} {'Action':<16} {'Account':<8} Summary")
    for r in results:
        account = (r.get("link") or {}).get("matched_account_id") or "-"
        print(f"{r['doc_id']:<10} {r['action']:<16} {account:<8} {r['summary'][0]}")
        print(f"{'':<36} {r['summary'][1]}")
    print(f"\nWrote {paths['report']} and {paths['json']}")


def cmd_read(args) -> None:
    doc = ingest.read_document(args.path)
    print(f"{doc['doc_id']}  readers={doc['readers']}  lines={len(doc['lines'])}")
    for warning in doc["warnings"]:
        print(f"  ! {warning}")
    print(ingest.numbered_text(doc))


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="process order forms and write output/report.md")
    run.add_argument("paths", nargs="*", help="documents to process (default: all in data/documents)")
    run.set_defaults(func=cmd_run)

    read = sub.add_parser("read", help="show a document as numbered lines")
    read.add_argument("path")
    read.set_defaults(func=cmd_read)

    args = parser.parse_args()
    args.func(args)