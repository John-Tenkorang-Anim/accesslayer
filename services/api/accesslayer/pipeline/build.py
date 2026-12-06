"""Assemble the Semantic IR from extracted, ordered and classified page content.

Steps, in order:

1. Put every text block, table and figure of a page into reading order.
2. Classify text blocks (classify.py).
3. Find the document title.
4. Attach "Figure N:" / "Table N:" captions to the nearest figure or table.
5. Emit IR nodes, with a page marker at the start of every page.
6. Repair structure that the page layout broke apart:
   * paragraphs split across columns or pages are joined
   * list items split across blocks are joined into one list
   * the reference section becomes a list of references
   * the abstract and the author block get their roles
   * heading levels are assigned and made consistent
"""

from __future__ import annotations

import itertools
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Literal

from accesslayer.ir.schema import (
    Code,
    Equation,
    Figure,
    Footnote,
    Heading,
    Issue,
    ListBlock,
    Mark,
    Node,
    Notice,
    PageMarker,
    Paragraph,
    SemanticDocument,
    Table,
)
from accesslayer.pipeline.classify import (
    KNOWN_SECTIONS,
    Classified,
    DocStats,
    body_font_name,
    body_font_size,
    classify,
)
from accesslayer.pipeline.code import CodeRegion, code_role
from accesslayer.pipeline.display_math import DisplayMath
from accesslayer.pipeline.figures import FigureRegion
from accesslayer.pipeline.math_speech import speak
from accesslayer.pipeline.primitives import PageContent, Rect, join_lines, join_marked
from accesslayer.pipeline.reading_order import reading_order
from accesslayer.pipeline.tables import DetectedTable

CAPTION_MAX_DISTANCE_SHARE = 0.25
"""A caption is attached to a figure/table at most this share of the page height away."""

_REFERENCES = re.compile(
    r"^(references( and notes)?|bibliography|works cited|literature cited|notes and references)$",
    re.I,
)
_REFERENCE_START = re.compile(r"(?=\[\d{1,3}\]\s)")
_CAPTION_LABEL_ONLY = re.compile(r"^\s*(fig(ure)?|table|tab)\.?\s*(\d+[a-z]?|[IVX]+)\.?\s*$", re.I)
_TERMINAL = re.compile(r"[.!?:\"”’)\]]$")


@dataclass
class FlowItem:
    """Something with a position on the page that takes part in reading order."""

    rect: Rect
    kind: Literal["text", "table", "figure", "math", "code"]
    classified: Classified | None = None
    code: CodeRegion | None = None
    math: DisplayMath | None = None
    table: DetectedTable | None = None
    figure: FigureRegion | None = None
    caption: Classified | None = None


@dataclass
class PageLayout:
    content: PageContent
    tables: list[DetectedTable] = field(default_factory=list)
    figures: list[FigureRegion] = field(default_factory=list)
    equations: list[DisplayMath] = field(default_factory=list)
    code: list[CodeRegion] = field(default_factory=list)


@dataclass
class _Meta:
    """Facts about a node used while building, but not stored in the IR."""

    size: float = 0.0
    depth: int | None = None
    page: int = 1
    italic: bool = False
    distinct: bool = False
    """Set in a typeface unlike the body text (bold, or another size)."""
    entry: bool = False
    """The name of an entry (a job, a project) in a list of entries, like a résumé."""


class _Ids:
    def __init__(self) -> None:
        self._counter = itertools.count(1)

    def __call__(self) -> str:
        return f"n{next(self._counter)}"


def build_document(
    *,
    document_id: str,
    layouts: list[PageLayout],
    fallback_title: str,
    source_kind: Literal["native", "scanned", "mixed"],
    pipeline_version: str,
    issues: list[Issue],
) -> SemanticDocument:
    pages = [layout.content for layout in layouts]
    stats = DocStats(body_size=body_font_size(pages), body_font=body_font_name(pages))
    ordered_pages = [_order_page(layout, stats) for layout in layouts]

    title = _extract_title(ordered_pages, layouts, stats) or fallback_title
    _classify_code(layouts)
    for page_items, layout in zip(ordered_pages, layouts, strict=True):
        _attach_captions(page_items, layout.content)

    ids = _Ids()
    meta: dict[str, _Meta] = {}
    nodes: list[Node] = []
    for page_items, layout in zip(ordered_pages, layouts, strict=True):
        nodes.extend(_emit_page(page_items, layout.content, ids, meta))

    nodes = _merge_continuations(nodes)
    nodes = _join_code_across_pages(nodes)
    nodes = _join_drop_caps(nodes)
    nodes = _merge_split_headings(nodes)
    nodes = _merge_lists(nodes)
    nodes = _build_references(nodes, ids)
    nodes = _mark_abstract_and_authors(nodes, ids, meta, title_from_page=title != fallback_title)
    level_fixes = _assign_heading_levels(nodes, meta)
    if level_fixes:
        issues = [
            *issues,
            Issue(
                code="heading_levels_adjusted",
                severity="info",
                message=f"{level_fixes} heading level(s) were adjusted so that levels never skip.",
            ),
        ]

    return SemanticDocument(
        document_id=document_id,
        title=title,
        page_count=len(pages),
        source_kind=source_kind,
        page_sizes=[(round(p.width, 2), round(p.height, 2)) for p in pages],
        nodes=nodes,
        issues=issues,
        pipeline_version=pipeline_version,
    )


# --- 1-2. Order and classify -----------------------------------------------------


def _order_page(layout: PageLayout, stats: DocStats) -> list[FlowItem]:
    page = layout.content
    claimed = {id(b) for fig in layout.figures for b in fig.label_blocks}
    items: list[FlowItem] = []

    for block in page.blocks:
        if id(block) in claimed:
            continue
        if block.rotated:
            continue  # sideways text outside a figure: margin watermarks ("Downloaded from...")
        inside_table = any(block.rect.overlap_ratio(t.rect) > 0.5 for t in layout.tables)
        classified = classify(block, page, stats)
        classified.distinct = stats.is_distinct(block)
        if inside_table and classified.kind != "caption":
            continue  # its text is already in the table's cells
        items.append(FlowItem(rect=block.rect, kind="text", classified=classified))

    items += [FlowItem(rect=t.rect, kind="table", table=t) for t in layout.tables]
    items += [FlowItem(rect=f.rect, kind="figure", figure=f) for f in layout.figures]
    items += [FlowItem(rect=e.rect, kind="math", math=e) for e in layout.equations]
    items += [FlowItem(rect=c.rect, kind="code", code=c) for c in layout.code]
    ordered = reading_order(items)
    _mark_entries(ordered)
    return ordered


_ENTRY_SEPARATORS = " |–—-:·,"


def _mark_entries(items: list[FlowItem]) -> None:
    """Find the names of entries in a list of entries (a résumé, a CV, a programme).

    An entry is a short block that starts with bold words ("Carmauto",
    "PharmaBoard | Go, PostgreSQL") and is followed by bullet points, perhaps
    after one line of details ("Software Engineering Intern · Remote"). The
    bold words become a heading, so each job or project is its own section
    and can be found in the outline; the rest of the line stays as text.
    """
    for i, item in enumerate(items):
        c = item.classified
        if c is None or c.kind not in ("paragraph", "heading") or len(c.block.lines) > 3:
            continue
        lead = c.block.lines[0].lead_bold
        if not lead or lead.endswith(":") or len(lead.split()) > 12:
            continue
        following = [it for it in items[i + 1 : i + 3] if it.classified is not None]
        if not following:
            continue
        nxt = following[0].classified
        assert nxt is not None
        details: Classified | None = None
        if nxt.kind != "list":
            after = following[1].classified if len(following) > 1 else None
            if nxt.kind != "paragraph" or len(nxt.block.lines) > 2 or after is None:
                continue
            if after.kind != "list":
                continue
            details = nxt
        name = lead.strip(_ENTRY_SEPARATORS)
        first = c.block.lines[0].text.strip()
        parts = [first[len(lead) :].strip(_ENTRY_SEPARATORS) if first.startswith(lead) else ""]
        parts += [line.text.strip() for line in c.block.lines[1:]]
        rest = " · ".join(p for p in parts if p)
        if details is not None:
            rest = " · ".join(part for part in (rest, details.text) if part)
            items.remove(following[0])
        c.kind = "entry"
        c.text = name
        c.entry_details = rest or None


# --- 3. Title ----------------------------------------------------------------------


def _extract_title(
    ordered_pages: list[list[FlowItem]], layouts: list[PageLayout], stats: DocStats
) -> str | None:
    """The largest text near the top of page 1, if it is clearly larger than body text."""
    if not ordered_pages:
        return None
    first_page = layouts[0].content
    candidates = [
        item
        for item in ordered_pages[0]
        if item.classified is not None
        and item.rect.y0 < first_page.height * 0.45
        and item.classified.block.size >= stats.body_size * 1.3
        and item.classified.block.word_count >= 2
    ]
    if not candidates:
        return None
    best = max(candidates, key=lambda it: it.classified.block.size)  # type: ignore[union-attr]
    ordered_pages[0].remove(best)
    title = best.classified.block.text  # type: ignore[union-attr]
    # A long title wraps: the next line, in the same type just below, is part of it.
    size = best.classified.block.size  # type: ignore[union-attr]
    rect = best.rect
    for item in list(ordered_pages[0]):
        c = item.classified
        if (
            c is not None
            and abs(c.block.size - size) < 0.6
            and 0 <= item.rect.y0 - rect.y1 < size
            and item.rect.horizontal_overlap(rect) > 0
        ):
            title = join_lines([title, c.block.text])
            rect = rect.union(item.rect)
            ordered_pages[0].remove(item)
    best.rect = rect
    # Labels printed above the title ("RESEARCH", "POLITICAL SCIENCE") are not
    # section headings: outlining them would put them before the paper starts.
    for item in ordered_pages[0]:
        c = item.classified
        if c is not None and c.kind == "heading" and item.rect.y1 <= best.rect.y0:
            c.kind = "paragraph"
    return title


# --- 4. Captions ------------------------------------------------------------------


def _attach_captions(items: list[FlowItem], page: PageContent) -> None:
    """Pair each caption with its figure/table on the page.

    Captions sit above, below, or beside (in the margin column next to) what
    they describe. A caption that runs on into the next column is joined first.

    The nearest figure is not always the right one: in a stack of figures, a
    figure caption (set below its figure) can be closer to the next figure's
    top. Each page follows one convention, so both are tried, captions below
    and captions above, and the one that pairs more captions wins (ties go to
    the usual one: figure captions below, table captions above).

    Short label text left between a figure and its caption (a legend set
    under the plot) is part of the figure, not of the reading flow.
    """
    captions = [it for it in items if it.classified is not None and it.classified.kind == "caption"]
    for cap in captions:
        _join_caption_continuation(cap, items)

    max_distance = page.height * CAPTION_MAX_DISTANCE_SHARE
    for kind in ("figure", "table"):
        mine = [
            c for c in captions if c.classified is not None and c.classified.caption_kind == kind
        ]
        targets = [it for it in items if it.kind == kind]
        if not mine or not targets:
            continue
        usual_below = kind == "figure"  # caption below its figure, above its table
        options = [
            _pair_captions(mine, targets, max_distance, caption_below=usual_below),
            _pair_captions(mine, targets, max_distance, caption_below=not usual_below),
        ]
        pairs = max(options, key=len)  # the first (usual) wins a tie
        for cap, target in pairs:
            target.caption = cap.classified
            items.remove(cap)
            if kind == "figure":
                _absorb_figure_text(target, cap, items)


def _pair_captions(
    captions: list[FlowItem], targets: list[FlowItem], max_distance: float, *, caption_below: bool
) -> list[tuple[FlowItem, FlowItem]]:
    """Greedy nearest pairing, preferring targets on the given side of the caption."""
    scored: list[tuple[int, float, int, int]] = []
    for ci, cap in enumerate(captions):
        for ti, target in enumerate(targets):
            if cap.rect.horizontal_overlap(target.rect) > 0:
                distance = cap.rect.vertical_gap(target.rect)
                below = cap.rect.y0 >= target.rect.y1 - 2  # the caption is under the target
                side = 0 if below == caption_below else 1
            elif _vertical_overlap(cap.rect, target.rect) > 0:
                distance = _horizontal_gap(cap.rect, target.rect)  # a side caption
                side = 0
            else:
                continue
            if distance <= max_distance:
                scored.append((side, distance, ci, ti))
    pairs: list[tuple[FlowItem, FlowItem]] = []
    used_c: set[int] = set()
    used_t: set[int] = set()
    for _, _, ci, ti in sorted(scored):
        if ci in used_c or ti in used_t:
            continue
        pairs.append((captions[ci], targets[ti]))
        used_c.add(ci)
        used_t.add(ti)
    return pairs


_LEGEND_MAX_WORDS = 6


def _absorb_figure_text(figure: FlowItem, caption: FlowItem, items: list[FlowItem]) -> None:
    """Move short labels between a figure and its caption into the figure.

    Only when everything in that gap is label-like (a few words, no sentence),
    so a paragraph set between them is never swallowed.
    """
    f, c = figure.rect, caption.rect
    if c.y0 >= f.y1:
        top, bottom = f.y1, c.y0
    elif f.y0 >= c.y1:
        top, bottom = c.y1, f.y0
    else:
        return
    between = [
        it
        for it in items
        if it is not figure
        and it.rect.center[1] > top
        and it.rect.center[1] < bottom
        and it.rect.horizontal_overlap(f.union(c)) > 0
    ]
    if not between:
        return
    for it in between:
        cl = it.classified
        if it.kind != "text" or cl is None or cl.kind == "caption":
            return
        words = cl.text.split()
        if len(words) > _LEGEND_MAX_WORDS or _TERMINAL.search(cl.text.strip()) and len(words) > 2:
            return
    assert figure.figure is not None
    for it in between:
        figure.rect = figure.rect.union(it.rect)
        figure.figure.labels.append(it.classified.text)  # type: ignore[union-attr]
        items.remove(it)
    figure.figure.rect = figure.rect


def _join_caption_continuation(cap: FlowItem, items: list[FlowItem]) -> None:
    """A long caption under a wide figure often continues at the top of the next column.

    IEEE puts only the label on the first line ("TABLE I") and the title on
    the next ("MAIN NOTATION"); the title is joined to the label.
    """
    c = cap.classified
    assert c is not None
    if _CAPTION_LABEL_ONLY.match(c.text):
        below = [
            it
            for it in items
            if it is not cap
            and it.classified is not None
            and it.classified.kind in ("heading", "paragraph")
            and 0 <= cap.rect.vertical_gap(it.rect) <= 6
            and it.rect.y0 >= cap.rect.y0
            and cap.rect.horizontal_overlap(it.rect) > 0
        ]
        if below:
            title = min(below, key=lambda it: it.rect.y0)
            c.text = f"{c.text.strip()}. {title.classified.text}"
            cap.rect = cap.rect.union(title.rect)
            items.remove(title)
        return
    if _TERMINAL.search(c.text):
        return
    for item in items:
        n = item.classified
        if (
            n is not None
            and n.kind == "paragraph"
            and n.text[:1].islower()
            and abs(item.rect.y0 - cap.rect.y0) <= 3
            and 0 <= item.rect.x0 - cap.rect.x1 <= 40
        ):
            c.text = join_lines([c.text, n.text])
            cap.rect = cap.rect.union(item.rect)
            items.remove(item)
            return


def _vertical_overlap(a: Rect, b: Rect) -> float:
    return max(0.0, min(a.y1, b.y1) - max(a.y0, b.y0))


def _horizontal_gap(a: Rect, b: Rect) -> float:
    return max(0.0, max(a.x0, b.x0) - min(a.x1, b.x1))


# --- 5. Emit nodes ----------------------------------------------------------------


def _emit_page(
    items: list[FlowItem], page: PageContent, ids: _Ids, meta: dict[str, _Meta]
) -> list[Node]:
    n = page.number
    nodes: list[Node] = [PageMarker(id=ids(), page=n, source=[page.rect.to_source(n)])]

    if page.cover_sheet:
        nodes.append(
            Notice(
                id=ids(),
                severity="info",
                text=f"Page {n} is the publisher's download page (links, copyright and terms "
                "of use), so it is not repeated here. Use “View original” to see it.",
                source=[page.rect.to_source(n)],
            )
        )

    if page.ocr_unavailable:
        nodes.append(
            Notice(
                id=ids(),
                text=f"Page {n} looks like a scanned image. Its text could not be read because "
                "text recognition (OCR) is not available on this server. "
                "Use “View original” to see the page.",
                source=[page.rect.to_source(n)],
            )
        )

    for item in items:
        c = item.classified
        if c is not None and c.kind == "entry":
            nodes.extend(_entry_nodes(item, page, ids, meta))
            continue
        node = _node_for(item, page, ids, meta, previous=nodes[-1])
        if node is not None:
            nodes.append(node)
    return nodes


def _entry_nodes(
    item: FlowItem, page: PageContent, ids: _Ids, meta: dict[str, _Meta]
) -> list[Node]:
    c = item.classified
    assert c is not None
    source = [item.rect.to_source(page.number)]
    common = {"source": source, "confidence": 0.7, "origin": c.block.origin}
    heading_id = ids()
    meta[heading_id] = _Meta(size=c.block.size, page=page.number, entry=True)
    out: list[Node] = [Heading(id=heading_id, level=3, text=c.text, **common)]
    if c.entry_details:
        details_id = ids()
        meta[details_id] = _Meta(size=c.block.size, page=page.number)
        out.append(Paragraph(id=details_id, text=c.entry_details, **common))
    return out


def _node_for(
    item: FlowItem, page: PageContent, ids: _Ids, meta: dict[str, _Meta], previous: Node
) -> Node | None:
    n = page.number
    source = [item.rect.to_source(n)]

    if item.kind == "figure":
        assert item.figure is not None
        return Figure(
            id=ids(),
            source=source,
            confidence=0.8 if item.caption else 0.6,
            number=item.caption.number if item.caption else None,
            caption=item.caption.text if item.caption else None,
            labels=item.figure.labels,
            labels_from=item.figure.labels_from,  # type: ignore[arg-type]
            title=item.figure.title,
        )

    if item.kind == "code":
        assert item.code is not None
        return Code(
            id=ids(),
            source=source,
            confidence=0.9,
            text=item.code.text,
            language=item.code.language,
            role=item.code.role,
        )

    if item.kind == "math":
        assert item.math is not None
        m = item.math
        return Equation(
            id=ids(),
            source=source,
            confidence=0.85,
            number=m.number,
            row_numbers=m.row_numbers,
            text=m.text,
            spoken=m.spoken,
            mathml=m.mathml,
            tex=m.latex,
        )

    if item.kind == "table":
        assert item.table is not None
        return Table(
            id=ids(),
            source=source,
            confidence=0.7,
            number=item.caption.number if item.caption else None,
            caption=item.caption.text if item.caption else None,
            header=item.table.header,
            rows=item.table.rows,
        )

    c = item.classified
    assert c is not None
    origin = c.block.origin
    common = {"source": source, "confidence": c.confidence, "origin": origin}
    if origin == "ocr":
        common["confidence"] = min(c.confidence, 0.6)

    match c.kind:
        case "heading":
            node_id = ids()
            meta[node_id] = _Meta(
                size=c.block.size,
                depth=c.heading_depth,
                page=n,
                italic=all(line.italic for line in c.block.lines),
            )
            return Heading(id=node_id, level=2, text=c.text, number=c.number, **common)
        case "caption" if c.caption_kind == "figure":
            # A figure caption with no detectable figure region (e.g. a figure we
            # could not isolate). Keep it as a figure so it stays navigable.
            return Figure(
                id=ids(),
                source=source,
                confidence=0.4,
                number=c.number,
                caption=c.text,
                region_detected=False,
            )
        case "caption":
            return Table(
                id=ids(),
                source=source,
                confidence=0.4,
                number=c.number,
                caption=c.text,
                structure_detected=False,
            )
        case "list":
            return ListBlock(id=ids(), ordered=c.ordered, items=c.items, **common)
        case "footnote":
            return Footnote(id=ids(), marker=c.marker, text=c.text, **common)
        case "equation":
            return Equation(id=ids(), number=c.number, text=c.text, spoken=speak(c.text), **common)
        case "equation_number" if isinstance(previous, Equation) and previous.number is None:
            previous.number = c.number
            previous.source.extend(source)
            return None
        case _:
            meta_id = ids()
            meta[meta_id] = _Meta(size=c.block.size, page=n, distinct=c.distinct)
            return Paragraph(id=meta_id, text=c.text, marks=_marks_for(c), **common)


# --- 6. Structural repairs ---------------------------------------------------------


def _merge_continuations(nodes: list[Node]) -> list[Node]:
    """Join a paragraph that was cut by a column or page break.

    The previous paragraph must not end a sentence and the next must start in
    lowercase. If a page marker sits between the two halves, it moves after
    the joined paragraph, so page markers never split a sentence.
    """
    out: list[Node] = []
    for node in nodes:
        if isinstance(node, Paragraph):
            prev_index = _previous_paragraph_index(out)
            if prev_index is not None:
                prev = out[prev_index]
                assert isinstance(prev, Paragraph)
                if _continues(prev.text, node.text):
                    joined = join_lines([prev.text, node.text])
                    offset = _offset_of_second(prev.text, node.text, joined)
                    prev.marks = prev.marks if offset is not None else []
                    if offset is not None:
                        prev.marks += [
                            m.model_copy(update={"start": m.start + offset, "end": m.end + offset})
                            for m in node.marks
                        ]
                    prev.text = joined
                    prev.source.extend(node.source)
                    prev.confidence = min(prev.confidence, node.confidence)
                    # Page markers and footnotes between the halves now follow it.
                    _move_after(out, prev_index, len(out) - prev_index - 1)
                    continue
        out.append(node)
    return out


def _classify_code(layouts: list[PageLayout]) -> None:
    """Tell code from output, and give unlabelled code the document's main language."""
    regions = [r for layout in layouts for r in layout.code]
    any_highlighted = any(r.highlighted for r in regions)
    languages = Counter(r.language for r in regions if r.language)
    main = languages.most_common(1)[0][0] if languages else None
    for r in regions:
        r.role = code_role(r, any_highlighted, main)
    if main:
        for r in regions:
            if r.role == "code" and r.language is None:
                r.language = main


def _join_code_across_pages(nodes: list[Node]) -> list[Node]:
    """A listing cut by a page break is one listing.

    Joined when only a page marker lies between the two parts and both are the
    same kind (code or output). The page marker moves after the listing.
    """
    out: list[Node] = []
    first_on_page = False
    for node in nodes:
        if isinstance(node, PageMarker):
            first_on_page = True
            out.append(node)
            continue
        if isinstance(node, Code) and first_on_page:
            i = len(out) - 1
            while i >= 0 and isinstance(out[i], PageMarker):
                i -= 1
            prev = out[i] if i >= 0 else None
            if (
                isinstance(prev, Code)
                and prev.role == node.role
                and (prev.language == node.language or node.language is None)
            ):
                prev.text = f"{prev.text}\n{node.text}"
                prev.source.extend(node.source)
                first_on_page = False
                continue  # page markers stay after the listing, which began on the earlier page
        first_on_page = False
        out.append(node)
    return out


_HEADING_TAIL = re.compile(
    r"\b(to|of|the|and|for|in|on|with|a|an|from|by|via|under|over|between)$", re.I
)


def _merge_split_headings(nodes: list[Node]) -> list[Node]:
    """Join a long heading that wrapped onto a second line.

    "SOLUTION TO THE RELIABILITY-ORIENTED AGENTIC" + "WORKFLOW ORCHESTRATION
    PROBLEM" is one heading. Joined only when the second part has no number,
    both are in capitals (or the first ends with a word like "to" or "of"),
    and the two came from the same page.
    """
    out: list[Node] = []
    for node in nodes:
        prev = out[-1] if out else None
        if (
            isinstance(node, Heading)
            and isinstance(prev, Heading)
            and node.number is None
            and node.level == prev.level
            and prev.source
            and node.source
            and prev.source[-1].page == node.source[0].page
            and (
                (prev.text.isupper() and node.text.isupper() and len(prev.text) >= 25)
                or _HEADING_TAIL.search(prev.text.strip())
            )
        ):
            prev.text = f"{prev.text.rstrip()} {node.text.lstrip()}"
            prev.source.extend(node.source)
            continue
        out.append(node)
    return out


def _marks_for(c: Classified) -> list[Mark]:
    """Styled ranges for a paragraph, if its text is exactly its lines joined."""
    text, marks = join_marked(c.block.lines)
    if text != c.text:
        return []
    return [Mark(start=a, end=b, style=style) for a, b, style in marks]


def _offset_of_second(first: str, second: str, joined: str) -> int | None:
    """Where ``second`` starts inside ``joined`` (None if it was changed)."""
    for offset in (len(first) + 1, len(first), len(first) - 1):
        if offset >= 0 and joined[offset:] == second:
            return offset
    return None


def _previous_paragraph_index(nodes: list[Node]) -> int | None:
    """Index of the last paragraph, if only page markers and footnotes follow it.

    Footnotes sit at the bottom of a column, so they often fall between the
    two halves of a paragraph that continues in the next column.
    """
    for i in range(len(nodes) - 1, -1, -1):
        if isinstance(nodes[i], PageMarker | Footnote):
            continue
        return i if isinstance(nodes[i], Paragraph) else None
    return None


def _move_after(nodes: list[Node], index: int, count: int) -> None:
    """Move nodes[index] to after the ``count`` nodes that follow it."""
    if count:
        node = nodes.pop(index)
        nodes.insert(index + count, node)


def _continues(previous: str, current: str) -> bool:
    return (
        bool(previous)
        and bool(current)
        and not _TERMINAL.search(previous)
        and (
            current[0].islower()
            or previous.endswith("-")
            # A sentence broken right after math: "for each edge (i, j) ∈" + "E, each ..."
            or previous.rstrip()[-1] in "∈=≤≥<>+−×·,∀∃⊆⊂→≜"
        )
    )


def _merge_lists(nodes: list[Node]) -> list[Node]:
    out: list[Node] = []
    for node in nodes:
        prev = out[-1] if out else None
        if (
            isinstance(node, ListBlock)
            and isinstance(prev, ListBlock)
            and prev.ordered == node.ordered
            and prev.role == node.role
        ):
            prev.items.extend(node.items)
            prev.source.extend(node.source)
            prev.confidence = max(prev.confidence, node.confidence)
            continue
        out.append(node)
    return out


_DROP_CAP = re.compile(r"^\s*[A-ZÀ-ÖØ-Þ]\s*$")
_DROP_CAP_REST = re.compile(r"^(?:[A-ZÀ-ÖØ-Þ]{2,}|[a-zß-öø-ÿ])")


def _join_drop_caps(nodes: list[Node]) -> list[Node]:
    """Put a drop cap back on its word: "D" + "RIVEN by ..." -> "DRIVEN by ...".

    A large first letter is its own block on the page, so it arrives as a
    one-letter paragraph, sometimes with footnotes between it and the rest.
    It is joined only to a paragraph that continues the word: more capitals
    (small caps) or a lowercase letter.
    """
    out: list[Node] = []
    for i, node in enumerate(nodes):
        if isinstance(node, Paragraph) and _DROP_CAP.match(node.text):
            for j in range(i + 1, min(i + 6, len(nodes))):
                nxt = nodes[j]
                if isinstance(nxt, Footnote | PageMarker):
                    continue
                if isinstance(nxt, Paragraph) and _DROP_CAP_REST.match(nxt.text):
                    letter = node.text.strip()
                    nodes[j] = nxt.model_copy(
                        update={
                            "text": letter + nxt.text,
                            "marks": [
                                m.model_copy(update={"start": m.start + 1, "end": m.end + 1})
                                for m in nxt.marks
                            ],
                            "source": [*node.source, *nxt.source],
                        }
                    )
                    node = None
                break
        if node is not None:
            out.append(node)
    return out


def _build_references(nodes: list[Node], ids: _Ids) -> list[Node]:
    """Turn everything under a "References" heading into one list of references.

    References are set in small type, so the classifier often reads the ones
    near the foot of a page as footnotes, and reading order may have moved
    those footnotes to the end of the page. So every text fragment in the
    section (paragraphs, list items and those "footnotes") is put back in page
    and column order first, then joined and split into entries once. Both
    "[12] Author..." and "12. Author..." styles are split. Page markers and
    anything else in the section follow the list.
    """
    out: list[Node] = []
    i = 0
    while i < len(nodes):
        node = nodes[i]
        i += 1
        out.append(node)
        if not (isinstance(node, Heading) and _REFERENCES.match(node.text)):
            continue
        fragments: list[Paragraph | ListBlock | Footnote] = []
        held: list[Node] = []
        while i < len(nodes) and not isinstance(nodes[i], Heading):
            n = nodes[i]
            i += 1
            if isinstance(n, Paragraph | ListBlock) or (
                isinstance(n, Footnote) and _comes_after(node, n, fragments)
            ):
                fragments.append(n)
            else:
                held.append(n)
        references = _reference_list(node, fragments, ids)
        if references is not None:
            out.append(references)
        out.extend(held)
    return out


def _fragment_text(node: Paragraph | ListBlock | Footnote) -> str:
    if isinstance(node, ListBlock):
        # A line that happens to start with "4." may have been read as a list item.
        return join_lines(node.items)
    if isinstance(node, Footnote) and node.marker and node.marker.isdigit():
        # The footnote reader took "12." off the front; put the label back.
        return f"{node.marker}. {node.text}"
    return node.text


def _position(node: Node, column_split: dict[int, float]) -> tuple[int, int, float]:
    """(page, column, top) of a node, for putting fragments back in reading order."""
    if not node.source:
        return (0, 0, 0.0)
    ref = node.source[0]
    split = column_split.get(ref.page)
    column = 1 if split is not None and ref.bbox.x0 >= split else 0
    return (ref.page, column, ref.bbox.y0)


def _column_splits(nodes: list[Node]) -> dict[int, float]:
    """Per page, the x that separates the left column from the right one."""
    spans: dict[int, tuple[float, float]] = {}
    for n in nodes:
        for ref in n.source[:1]:
            lo, hi = spans.get(ref.page, (ref.bbox.x0, ref.bbox.x1))
            spans[ref.page] = (min(lo, ref.bbox.x0), max(hi, ref.bbox.x1))
    return {page: (lo + hi) / 2 - 1 for page, (lo, hi) in spans.items()}


def _comes_after(heading: Heading, footnote: Footnote, fragments: list) -> bool:
    """Is this small text below the heading (a reference), not a footnote above it?"""
    if not heading.source or not footnote.source:
        return False
    h, f = heading.source[0], footnote.source[0]
    if f.page != h.page:
        return f.page > h.page
    splits = _column_splits([heading, footnote, *fragments])
    return _position(footnote, splits) >= _position(heading, splits)


def _reference_list(
    heading: Heading, fragments: list[Paragraph | ListBlock | Footnote], ids: _Ids
) -> ListBlock | None:
    if not fragments:
        return None
    splits = _column_splits([heading, *fragments])
    ordered = sorted(fragments, key=lambda n: _position(n, splits))
    items: list[str] = []
    for fragment in ordered:
        entries = _split_references(_fragment_text(fragment), expected=len(items) + 1)
        if items and entries and not _REFERENCE_LABEL.match(entries[0]):
            # A reference that continued into a new block, column or page.
            items[-1] = join_lines([items[-1], entries.pop(0)])
        items.extend(entries)
    if not items:
        return None
    return ListBlock(
        id=ids(),
        role="references",
        items=items,
        confidence=0.8,
        source=[ref for f in ordered for ref in f.source],
    )


_REFERENCE_LABEL = re.compile(r"^(\[\d{1,3}\]|\d{1,3}\.)\s")


def _split_references(text: str, expected: int) -> list[str]:
    """Split running text into references.

    "[n]" labels are unambiguous. "n." labels are only trusted when they count
    up in order (1., 2., 3. ...), so a number inside a reference ("Vol. 3.")
    does not start a new one.
    """
    if re.search(r"\[\d{1,3}\]\s", text):
        return [e.strip() for e in _REFERENCE_START.split(text) if e.strip()]
    labels = [
        (m.start(), int(m[1])) for m in re.finditer(r"(?:^|(?<=\s))(\d{1,3})\.\s+(?=\S)", text)
    ]
    cuts: list[int] = []
    number, after = expected, -1
    while True:
        here = [pos for pos, n in labels if n == number and pos > after]
        if not here:
            break
        following = [pos for pos, n in labels if n == number + 1 and pos > here[0]]
        # "3. C. Person, Vol. 4. Big Book. 4. D. Last": of two "4."s, the real
        # label is the one closest before "5." (or the last one).
        before_next = [pos for pos in here if not following or pos < following[0]]
        after = before_next[-1] if before_next else here[0]
        cuts.append(after)
        number += 1
    if not cuts:
        return [text.strip()] if text.strip() else []
    bounds = [*cuts, len(text)]
    head = text[: cuts[0]].strip()
    entries = [text[a:b].strip() for a, b in zip(bounds, bounds[1:], strict=False)]
    return ([head] if head else []) + [e for e in entries if e]


def _mark_abstract_and_authors(
    nodes: list[Node], ids: _Ids, meta: dict[str, _Meta], *, title_from_page: bool
) -> list[Node]:
    """Give the abstract and the author line their roles.

    The abstract is the text under an "Abstract" heading, or after "Abstract."
    at the start of a paragraph. Many journals print it without a label; then
    it is the first substantial paragraph on page 1, set apart from the body
    typeface (usually bold), before any section heading.
    """
    out: list[Node] = []
    seen_heading = seen_body = False
    expect_abstract = False
    has_abstract = any(isinstance(n, Heading) and n.text.lower() == "abstract" for n in nodes)
    for node in nodes:
        if isinstance(node, Heading):
            seen_heading = True
            expect_abstract = node.text.lower() == "abstract"
            out.append(node)
            continue

        if isinstance(node, Paragraph):
            m = meta.get(node.id, _Meta())
            match = re.match(r"^abstract\s*[.:—–-]?\s*", node.text, re.I)
            words = len(node.text.split())
            if match and len(node.text) > match.end() + 20:
                # "Abstract. We study..." -> a real heading plus the abstract text.
                heading_id = ids()
                meta[heading_id] = _Meta(page=m.page)
                out.append(
                    Heading(id=heading_id, level=2, text="Abstract", source=list(node.source))
                )
                cut = match.end()
                node.text = node.text[cut:]
                node.marks = [
                    m.model_copy(update={"start": m.start - cut, "end": m.end - cut})
                    for m in node.marks
                    if m.start >= cut
                ]
                node.role = "abstract"
                seen_heading = has_abstract = True
            elif expect_abstract:
                node.role = "abstract"
            elif (
                not has_abstract
                and not seen_heading
                and not seen_body
                and m.page == 1
                and m.distinct
                and words >= 40
            ):
                node.role = "abstract"
                has_abstract = True
            elif (
                title_from_page
                and not seen_heading
                and not seen_body
                and m.page == 1
                and words <= 40
                and _looks_like_names(node.text)
            ):
                node.role = "authors"
            if node.role == "body" and words > 40:
                seen_body = True
        if not isinstance(node, PageMarker):
            expect_abstract = expect_abstract and isinstance(node, Paragraph)
        out.append(node)
    return out


def _looks_like_names(text: str) -> bool:
    """ "Ada Lovelace, Alan Turing and Grace Hopper" rather than a label or a sentence."""
    capitalized = re.findall(r"\b[A-Z][a-z]+", text)
    return len(capitalized) >= 2 and ("," in text or " and " in text) and not text.isupper()


def _assign_heading_levels(nodes: list[Node], meta: dict[str, _Meta]) -> int:
    """Give every heading a level from 2 to 6 (level 1 is the document title).

    * Numbered headings: "2" -> 2, "2.1" -> 3, "2.1.4" -> 4.
    * Well-known unnumbered sections (Abstract, References) -> 2.
    * Other unnumbered headings: the level used by numbered headings of the same
      font size, otherwise ranked by font size.
    * Finally, a heading may go at most one level deeper than the one before it.

    Returns how many headings were changed by that last rule.
    """
    headings = [n for n in nodes if isinstance(n, Heading)]
    size_levels: dict[float, Counter[int]] = {}
    for h in headings:
        m = meta.get(h.id, _Meta())
        if m.depth is not None:
            size_levels.setdefault(m.size, Counter())[min(6, m.depth + 1)] += 1

    # Unnumbered headings rank by style: larger first, and at the same size an
    # upright heading outranks an italic one ("Results" > "Prevalence and ...").
    other_styles = sorted(
        {
            _style(meta.get(h.id, _Meta()))
            for h in headings
            if meta.get(h.id, _Meta()).depth is None
            and not meta.get(h.id, _Meta()).entry
            and meta.get(h.id, _Meta()).size not in size_levels
        },
        reverse=True,
    )

    section = 1
    for h in headings:
        m = meta.get(h.id, _Meta())
        if m.entry:
            # An entry sits one level below the section it is listed in.
            h.level = min(6, section + 1)
            continue
        if m.depth is not None:
            h.level = min(6, m.depth + 1)
        elif KNOWN_SECTIONS.match(h.text):
            h.level = 2
        elif m.size in size_levels:
            h.level = size_levels[m.size].most_common(1)[0][0]
        else:
            style = _style(m)
            h.level = min(6, 2 + other_styles.index(style)) if style in other_styles else 2
        section = h.level

    fixes = 0
    previous = 1
    for h in headings:
        if h.level > previous + 1:
            h.level = previous + 1
            fixes += 1
        previous = h.level
    return fixes


def _style(m: _Meta) -> tuple[float, bool]:
    return (m.size, not m.italic)
