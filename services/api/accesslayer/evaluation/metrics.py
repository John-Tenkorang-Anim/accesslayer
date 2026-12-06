"""Metrics for comparing pipeline output with human annotations.

Annotations name blocks by a short snippet of their text instead of by node
id, so they stay valid when the pipeline changes how it splits blocks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import combinations

from accesslayer.ir.schema import Heading, SemanticDocument


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def node_texts(doc: SemanticDocument) -> list[str]:
    """Searchable text of every node, in output order."""
    texts = []
    for node in doc.nodes:
        parts = [getattr(node, attr, None) for attr in ("text", "caption")]
        parts += getattr(node, "items", []) or []
        texts.append(_norm(" ".join(p for p in parts if isinstance(p, str))))
    return texts


def locate(snippets: list[str], texts: list[str]) -> list[int | None]:
    """Position of each snippet in the output (None if it was not found).

    A node whose whole text equals the snippet wins over a substring match, so a
    heading snippet like "Method" is not found inside "...our method recovers...".
    The position includes the offset inside the node, so two snippets that end
    up in the same merged paragraph still have an order.
    """
    positions: list[int | None] = []
    for snippet in snippets:
        needle = _norm(snippet)
        exact = next((i for i, text in enumerate(texts) if text == needle), None)
        if exact is not None:
            positions.append(exact * 1_000_000)
            continue
        found = None
        for index, text in enumerate(texts):
            offset = text.find(needle)
            if offset >= 0:
                found = index * 1_000_000 + offset
                break
        positions.append(found)
    return positions


@dataclass
class ReadingOrderScore:
    pairwise_accuracy: float
    """Share of snippet pairs that appear in the annotated relative order."""
    normalized_edit_distance: float
    """Levenshtein distance between annotated and observed order, divided by length."""
    recall: float
    """Share of annotated snippets found in the output at all."""


def reading_order_score(expected: list[str], doc: SemanticDocument) -> ReadingOrderScore:
    positions = locate(expected, node_texts(doc))
    found = [(i, p) for i, p in enumerate(positions) if p is not None]
    recall = len(found) / len(expected) if expected else 1.0

    pairs = list(combinations(found, 2))
    correct = sum(1 for (_, pa), (_, pb) in pairs if pa < pb)
    pairwise = correct / len(pairs) if pairs else 1.0

    observed = [i for i, _ in sorted(found, key=lambda item: item[1])]
    reference = [i for i, _ in found]
    distance = _levenshtein(reference, observed) / len(reference) if reference else 0.0
    return ReadingOrderScore(pairwise, distance, recall)


@dataclass
class HeadingScore:
    precision: float
    recall: float
    f1: float
    level_accuracy: float
    """Among correctly found headings, the share with the annotated level."""


def heading_score(expected: list[dict], doc: SemanticDocument) -> HeadingScore:
    """``expected`` items look like {"text": "Introduction", "level": 2}."""
    predicted = {_norm(n.text): n.level for n in doc.nodes if isinstance(n, Heading)}
    wanted = {_norm(h["text"]): h.get("level") for h in expected}
    matched = set(predicted) & set(wanted)
    precision = len(matched) / len(predicted) if predicted else 1.0
    recall = len(matched) / len(wanted) if wanted else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    levels = [predicted[t] == wanted[t] for t in matched if wanted[t] is not None]
    level_accuracy = sum(levels) / len(levels) if levels else 1.0
    return HeadingScore(precision, recall, f1, level_accuracy)


def _levenshtein(a: list[int], b: list[int]) -> int:
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]
