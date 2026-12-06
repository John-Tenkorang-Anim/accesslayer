"""Plain-text views of a Semantic IR document.

Used to give a model the words of the paper, the way a reader would meet them:
headings, paragraphs, lists, figure and table captions, in reading order.
Page markers and notices are left out; they are about the PDF, not the paper.
"""

from __future__ import annotations

from accesslayer.ir.schema import (
    Code,
    Equation,
    Figure,
    Footnote,
    Heading,
    ListBlock,
    Node,
    Paragraph,
    SemanticDocument,
    Table,
)

DOCUMENT_TEXT_LIMIT = 120_000
"""Characters of paper text sent with a question (roughly 30k tokens)."""
CONTEXT_LIMIT = 6_000


def node_text(node: Node) -> str:
    """The words a reader sees for one node."""
    match node:
        case Heading():
            return node.text
        case Paragraph() | Footnote():
            return node.text
        case ListBlock():
            return "\n".join(node.items)
        case Figure():
            parts = [node.caption or node.title or f"Figure {node.number or ''}".strip()]
            if node.labels:
                parts.append(f"(words in it: {' · '.join(node.labels)[:600]})")
            if node.description:
                parts.append(f"(AI description: {node.description.text})")
            return " ".join(parts)
        case Table():
            rows = [" | ".join(row) for row in [node.header, *node.rows] if row]
            return "\n".join([node.caption or "Table", *rows])
        case Equation():
            return f"Equation {node.number or ''}: {node.text}".strip()
        case Code():
            fence = "```"
            kind = (
                "Printed output"
                if node.role == "output"
                else f"Code ({node.language or 'unknown language'})"
            )
            return f"{kind}:\n{fence}{node.language or ''}\n{node.text}\n{fence}"
    return ""


def _render(node: Node) -> str:
    if isinstance(node, Heading):
        return f"\n{'#' * node.level} {node.text}"
    return node_text(node)


def document_text(doc: SemanticDocument, limit: int = DOCUMENT_TEXT_LIMIT) -> str:
    """The whole paper as plain text, cut at ``limit`` characters if it is very long."""
    parts = [f"# {doc.title}"]
    size = len(parts[0])
    for node in doc.nodes:
        text = _render(node)
        if not text:
            continue
        if size + len(text) > limit:
            parts.append("[The rest of the paper is not included because it is very long.]")
            break
        parts.append(text)
        size += len(text) + 1
    return "\n".join(parts).strip()


def section_context(doc: SemanticDocument, node_id: str, limit: int = CONTEXT_LIMIT) -> str:
    """The section around a node: from the heading before it to the next heading."""
    nodes = [n for n in doc.nodes if _render(n)]
    index = next((i for i, n in enumerate(nodes) if n.id == node_id), None)
    if index is None:
        return ""
    start = index
    while start > 0 and not isinstance(nodes[start], Heading):
        start -= 1
    end = index + 1
    while end < len(nodes) and not isinstance(nodes[end], Heading):
        end += 1
    text = "\n".join(_render(n) for n in nodes[start:end]).strip()
    return text[:limit]


def study_passages(
    doc: SemanticDocument, heading_id: str | None = None, limit: int = 40_000
) -> list[tuple[str, str]]:
    """(id, text) of the passages worth studying: the whole paper, or one section.

    Paragraphs, lists and figure and table captions. Author lists, references
    and footnotes are left out: nobody needs to be quizzed on them.
    """
    nodes = doc.nodes
    if heading_id is not None:
        start = next((i for i, n in enumerate(nodes) if n.id == heading_id), None)
        if start is None or not isinstance(nodes[start], Heading):
            return []
        level = nodes[start].level
        end = start + 1
        while end < len(nodes) and not (
            isinstance(nodes[end], Heading) and nodes[end].level <= level
        ):
            end += 1
        nodes = nodes[start + 1 : end]
    out: list[tuple[str, str]] = []
    size = 0
    for node in nodes:
        if isinstance(node, Paragraph) and node.role != "authors":
            text = node.text
        elif isinstance(node, ListBlock) and node.role == "body":
            text = "\n".join(node.items)
        elif isinstance(node, Figure | Table) and node.caption:
            text = node.caption
        else:
            continue
        if size + len(text) > limit:
            break
        out.append((node.id, text))
        size += len(text)
    return out
