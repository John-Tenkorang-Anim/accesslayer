# AccessLayer Bench

Annotated PDFs for measuring the pipeline. See [docs/research/evaluation.md](../docs/research/evaluation.md).

```
benchmarks/
  accessbench/
    documents/    PDFs (only those whose license allows redistribution)
    annotations/  one JSON file per PDF
```

Run from `services/api`:

```bash
.venv/bin/accesslayer-bench ../../benchmarks/accessbench
```

## Annotation format

```json
{
  "pdf": "documents/example-two-column.pdf",
  "category": ["multi-column", "tables"],
  "source": "Where the PDF came from and its license",
  "reading_order": [
    "First words of the first block",
    "First words of the next block in reading order"
  ],
  "headings": [
    { "text": "Introduction", "level": 2 },
    { "text": "Related Work", "level": 2 }
  ]
}
```

- `reading_order`: short snippets (5 or more words is safest) copied from each block, in
  the order a careful human reader would read them. Headings can be single words:
  an exact match with a whole heading wins over a match inside a paragraph.
- `headings`: heading text without its number ("Introduction", not "1 Introduction").
  Level 2 is a top-level section (level 1 is the document title).

The included example, `documents/example-two-column.pdf`, is generated from the test
fixture. To regenerate it:

```bash
cd services/api
.venv/bin/python -c "import sys; sys.path.insert(0,'tests'); from pdf_factory import two_column_paper; open('../../benchmarks/accessbench/documents/example-two-column.pdf','wb').write(two_column_paper())"
```
