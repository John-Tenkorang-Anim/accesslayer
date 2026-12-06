"""Benchmark runner.

    accesslayer-bench ../../benchmarks/accessbench            # from services/api
    python -m accesslayer.evaluation ../../benchmarks/accessbench

Reads every ``annotations/*.json`` file in the benchmark folder, runs the
pipeline on the PDF it names (no AI), and prints measured scores. See
benchmarks/README.md for the annotation format. Never copy numbers into the
README by hand; publish what this prints.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

from accesslayer.evaluation.metrics import heading_score, reading_order_score
from accesslayer.pipeline import run_pipeline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score the pipeline against annotated PDFs.")
    parser.add_argument("suite", type=Path, help="Benchmark folder (contains annotations/)")
    args = parser.parse_args(argv)

    annotation_files = sorted((args.suite / "annotations").glob("*.json"))
    if not annotation_files:
        print(f"No annotations found in {args.suite / 'annotations'}", file=sys.stderr)
        return 1

    rows, durations, pages = [], [], 0
    for path in annotation_files:
        annotation = json.loads(path.read_text())
        pdf_path = (args.suite / annotation["pdf"]).resolve()
        if not pdf_path.exists():
            print(f"skip {path.name}: {pdf_path} not found", file=sys.stderr)
            continue
        started = time.perf_counter()
        doc = run_pipeline(
            document_id="doc_benchmark",
            pdf_bytes=pdf_path.read_bytes(),
            filename=pdf_path.name,
            max_pages=1000,
        )
        durations.append(time.perf_counter() - started)
        pages += doc.page_count
        order = reading_order_score(annotation.get("reading_order", []), doc)
        heads = heading_score(annotation.get("headings", []), doc)
        rows.append((path.stem, order, heads))

    if not rows:
        print("No documents could be scored.", file=sys.stderr)
        return 1

    print(f"{'document':30} {'order':>7} {'edit':>6} {'found':>6} {'head F1':>8} {'levels':>7}")
    for name, order, heads in rows:
        print(
            f"{name[:30]:30} {order.pairwise_accuracy:7.3f} {order.normalized_edit_distance:6.3f} "
            f"{order.recall:6.3f} {heads.f1:8.3f} {heads.level_accuracy:7.3f}"
        )
    mean = statistics.fmean
    print()
    print(f"Documents:               {len(rows)}")
    print(f"Pages:                   {pages}")
    print(f"Reading-order accuracy:  {mean(r[1].pairwise_accuracy for r in rows):.3f}")
    print(f"Heading F1:              {mean(r[2].f1 for r in rows):.3f}")
    print(f"Median processing time:  {statistics.median(durations):.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
