"""IR validation: the "Checking accessibility structure" stage.

Two kinds of checks:

* Integrity errors mean the pipeline produced a broken IR (duplicate ids, a
  source page that does not exist). These raise ``IRIntegrityError``; the job
  fails rather than showing users a corrupt document.
* Accessibility findings describe what the reader should know (no headings
  found, a table whose rows are uneven). These become ``Issue`` entries and are
  shown in the reader's "About this conversion" panel.
"""

from __future__ import annotations

from accesslayer.ir.schema import (
    Equation,
    Figure,
    Heading,
    Issue,
    Notice,
    SemanticDocument,
    Table,
)

LOW_CONFIDENCE = 0.5


class IRIntegrityError(ValueError):
    pass


def check_integrity(doc: SemanticDocument) -> None:
    seen: set[str] = set()
    for node in doc.nodes:
        if node.id in seen:
            raise IRIntegrityError(f"Duplicate node id {node.id!r}")
        seen.add(node.id)
        for ref in node.source:
            if ref.page > doc.page_count:
                raise IRIntegrityError(
                    f"Node {node.id} cites page {ref.page} of a {doc.page_count}-page document"
                )
            if ref.bbox.x1 < ref.bbox.x0 or ref.bbox.y1 < ref.bbox.y0:
                raise IRIntegrityError(f"Node {node.id} has an inverted bounding box")


def accessibility_findings(doc: SemanticDocument) -> list[Issue]:
    issues: list[Issue] = []
    headings = [n for n in doc.nodes if isinstance(n, Heading)]

    if not headings:
        issues.append(
            Issue(
                code="no_headings",
                severity="warning",
                message="No headings were detected, so jumping between sections is not available.",
            )
        )

    previous_level = 0
    for heading in headings:
        if previous_level and heading.level > previous_level + 1:
            issues.append(
                Issue(
                    code="heading_level_skip",
                    severity="info",
                    message=f'Heading "{heading.text}" skips from level {previous_level} '
                    f"to {heading.level}.",
                    node_id=heading.id,
                )
            )
        previous_level = heading.level

    for node in doc.nodes:
        page = node.source[0].page if node.source else None
        if isinstance(node, Figure) and not node.caption and not node.description:
            issues.append(
                Issue(
                    code="figure_without_text",
                    severity="warning",
                    message="A figure has no caption and no description. "
                    "Use “View original” to see it.",
                    node_id=node.id,
                    page=page,
                )
            )
        elif isinstance(node, Table):
            if not node.structure_detected:
                issues.append(
                    Issue(
                        code="table_structure_missing",
                        severity="warning",
                        message=f"The rows and columns of {_label('Table', node.number)} "
                        "could not be recovered. Use “View original” to see it.",
                        node_id=node.id,
                        page=page,
                    )
                )
            elif _has_uneven_rows(node):
                issues.append(
                    Issue(
                        code="table_uneven_rows",
                        severity="warning",
                        message=f"{_label('Table', node.number)} has rows of different lengths; "
                        "some cells may be misaligned.",
                        node_id=node.id,
                        page=page,
                    )
                )
        elif isinstance(node, Equation) and node.confidence < LOW_CONFIDENCE:
            issues.append(
                Issue(
                    code="equation_uncertain",
                    severity="info",
                    message=f"{_label('Equation', node.number)} was read from the PDF text layer, "
                    "which often loses math layout. Compare with the original.",
                    node_id=node.id,
                    page=page,
                )
            )
        elif isinstance(node, Notice) and node.severity == "warning":
            issues.append(
                Issue(
                    code="notice",
                    severity="warning",
                    message=node.text,
                    node_id=node.id,
                    page=page,
                )
            )

    return issues


def validate(doc: SemanticDocument) -> SemanticDocument:
    """Check integrity, then return a copy of ``doc`` with findings appended."""
    check_integrity(doc)
    return doc.model_copy(update={"issues": [*doc.issues, *accessibility_findings(doc)]})


def _has_uneven_rows(table: Table) -> bool:
    widths = {len(row) for row in table.rows}
    if table.header:
        widths.add(len(table.header))
    return len(widths) > 1


def _label(kind: str, number: str | None) -> str:
    return f"{kind} {number}" if number else f"A {kind.lower()}"
