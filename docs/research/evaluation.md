# Evaluation

> Do not make accessibility claims solely from automated metrics.
> Never fabricate benchmark values. Publish measured results. ([project plan](../project-plan.md), sections 17 and 30)

## What exists in v0.1

**Metrics** (`services/api/accesslayer/evaluation/metrics.py`):

| Metric | Meaning |
|---|---|
| Reading-order pairwise accuracy | Share of annotated snippet pairs that appear in the right relative order. 1.0 is perfect. |
| Normalized edit distance | Edit distance between annotated and observed order, divided by length. 0 is perfect. |
| Snippet recall | Share of annotated snippets found in the output at all (catches lost text). |
| Heading precision / recall / F1 | Annotated headings vs detected headings (text match). |
| Heading level accuracy | Among matched headings, the share with the annotated level. |

**Runner**: `accesslayer-bench <suite-folder>` runs the pipeline (without AI)
on every annotated PDF and prints per-document and aggregate scores. See
[benchmarks/README.md](../../benchmarks/README.md) for the annotation format.

**Regression tests**: `services/api/tests/test_pipeline.py` scores a generated
two-column paper with the same metrics, so a change that breaks reading order
fails CI.

## Building the corpus (README week 2)

Target 30–50 PDFs, categorized:

`simple` · `multi-column` · `scanned` · `tables` · `figures` · `math` · `mixed`

For each, write an annotation file: the reading order (one snippet per block
in the order a careful reader would follow) and the headings with levels.
Only include PDFs whose license allows it. Otherwise keep them out of git and
record where they came from.

## Still to build

- Table metrics: cell, row and column accuracy, header associations, exact value preservation.
- Figure descriptions: human ratings for correctness, coverage, usefulness and hallucination.
  The `feedback` and `predictions` tables already link each rating to the model and prompt version.
- Equation accuracy against hand-written LaTeX.
- Task-based user studies, with appropriate approval ([project plan](../project-plan.md), section 17): "Find Section 4",
  "Locate the main result in Table 2", and so on, comparing the original PDF with AccessLayer
  on completion, time, errors and perceived usefulness.

## Failure categories to track

From the [project plan](../project-plan.md), section 32: hallucinated figure descriptions, incorrect equations,
table corruption, reading-order failure, heading hallucination, overconfident
output. Each maps to a pipeline rule or a prompt, so a regression can be
traced to its cause.
