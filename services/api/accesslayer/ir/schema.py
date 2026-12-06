"""Semantic Intermediate Representation (IR), version 0.1.

The IR is the center of AccessLayer. The pipeline parses a PDF once and writes
an IR document; every reader view (screen-reader friendly HTML, large-print,
linearized tables, ...) is rendered from the IR without reprocessing the PDF.

Design rules, enforced by the types below:

1. Nodes are a flat list in reading order. Section structure is implied by
   ``heading`` nodes (like HTML), which keeps renderers simple.
2. Every node keeps provenance (``source``): the page and bounding box it came
   from, so a reader can always show the original.
3. Exact source content and AI-generated content are never mixed. Anything a
   model wrote lives in a ``GeneratedText`` field that names the model and the
   prompt version. ``Equation.text`` is what the PDF contained; an AI
   explanation can sit next to it but never replaces it.
4. Uncertainty is explicit: ``confidence`` on every node, ``issues`` on the
   document.

The human-readable specification is docs/architecture/semantic-ir.md. The TypeScript mirror
used by the web reader is apps/web/lib/ir.ts. Change all three together.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "0.1"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BBox(_Model):
    """A rectangle in PDF points (1/72 inch), origin at the top-left of the page."""

    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0


class SourceRef(_Model):
    page: int = Field(ge=1, description="1-based page number in the original PDF.")
    bbox: BBox


Origin = Literal["text_layer", "ocr", "inferred"]
"""How the node's content was obtained:
text_layer  copied from the PDF's embedded text
ocr         recognized from a page image
inferred    reconstructed by layout analysis (e.g. a figure region)"""


class GeneratedText(_Model):
    """Content written by an AI model. Always shown to users as AI-written."""

    text: str
    detail: str | None = None
    uncertain: list[str] = Field(default_factory=list)
    model: str
    prompt_version: str
    prediction_id: str


class SymbolDefinition(_Model):
    symbol: str
    meaning: str


class _Node(_Model):
    id: str
    source: list[SourceRef] = Field(default_factory=list)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    origin: Origin = "text_layer"


class Heading(_Node):
    type: Literal["heading"] = "heading"
    level: int = Field(ge=1, le=6)
    text: str
    number: str | None = None
    """Section number as printed, e.g. "2.1"."""


class Mark(_Model):
    """A styled range of a paragraph's text (offsets into ``text``)."""

    start: int = Field(ge=0)
    end: int = Field(ge=0)
    style: Literal["sub", "sup", "var"]


class Paragraph(_Node):
    type: Literal["paragraph"] = "paragraph"
    text: str
    role: Literal["body", "abstract", "authors"] = "body"
    marks: list[Mark] = Field(default_factory=list)
    """Subscripts, superscripts and math variables inside the sentence."""


class ListBlock(_Node):
    type: Literal["list"] = "list"
    ordered: bool = False
    role: Literal["body", "references"] = "body"
    items: list[str]


class Figure(_Node):
    type: Literal["figure"] = "figure"
    origin: Origin = "inferred"
    number: str | None = None
    caption: str | None = None
    region_detected: bool = True
    """False when only the caption was found; "view original" then shows the whole page."""
    labels: list[str] = Field(default_factory=list)
    """Text printed inside the figure (axis labels, legends), verbatim."""
    labels_from: Literal["text", "ocr", "not_read"] = "text"
    """Where ``labels`` came from: the PDF's own text (exact), text recognition on a
    picture (may misread a letter), or nowhere: a picture whose words could not be
    read because no OCR engine is installed."""
    title: str | None = None
    """The title printed inside the figure, when it is a picture with one (read by OCR)."""
    description: GeneratedText | None = None


class Table(_Node):
    type: Literal["table"] = "table"
    number: str | None = None
    caption: str | None = None
    structure_detected: bool = True
    """False when a table caption was found but its grid could not be recovered."""
    header: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    """Cell values exactly as extracted. Never rewritten by a model."""


class Equation(_Node):
    type: Literal["equation"] = "equation"
    number: str | None = None
    """The printed number; "34–35" for a system whose rows are numbered one by one."""
    row_numbers: list[str | None] = Field(default_factory=list)
    """For such a system, each row's own number in order (None for an unnumbered row).

    The rows' numbers are also typeset in ``mathml`` and ``tex``, beside their rows.
    """
    text: str
    """The expression exactly as it appears in the PDF's text layer."""
    spoken: str
    """A deterministic spoken rendering of ``text`` (no AI involved)."""
    mathml: str | None = None
    """The equation rebuilt from the page's glyph layout, as MathML (no AI involved)."""
    tex: str | None = None
    """The same rebuilt equation as LaTeX, for copying."""
    latex: GeneratedText | None = None
    """AI reconstruction of the notation from the image (``text`` is LaTeX)."""
    explanation: GeneratedText | None = None
    symbols: list[SymbolDefinition] = Field(default_factory=list)
    """AI-provided symbol meanings; only present alongside ``explanation``."""


class Code(_Node):
    """A code listing, or the output it printed, exactly as the document shows it.

    ``text`` keeps the indentation and blank lines. Readers may let people
    edit and run a copy; the document's own text never changes.
    """

    type: Literal["code"] = "code"
    text: str
    language: str | None = None
    """A guess from the code itself ("r", "python", ...); None when unsure."""
    role: Literal["code", "output"] = "code"


class Footnote(_Node):
    type: Literal["footnote"] = "footnote"
    marker: str | None = None
    text: str


class PageMarker(_Node):
    """Marks where a new page of the original starts (useful for citing pages)."""

    type: Literal["page_marker"] = "page_marker"
    page: int = Field(ge=1)


class Notice(_Node):
    """A message from AccessLayer to the reader, e.g. a page with no recoverable text."""

    type: Literal["notice"] = "notice"
    origin: Origin = "inferred"
    severity: Literal["info", "warning"] = "warning"
    text: str


Node = Annotated[
    Heading
    | Paragraph
    | ListBlock
    | Figure
    | Table
    | Equation
    | Code
    | Footnote
    | PageMarker
    | Notice,
    Field(discriminator="type"),
]


class Issue(_Model):
    """A finding about the conversion, shown to users in "About this conversion"."""

    code: str
    severity: Literal["info", "warning", "error"]
    message: str
    node_id: str | None = None
    page: int | None = None


class SemanticDocument(_Model):
    schema_version: str = SCHEMA_VERSION
    document_id: str
    title: str
    language: str = "en"
    page_count: int
    source_kind: Literal["native", "scanned", "mixed"]
    page_sizes: list[tuple[float, float]] = Field(default_factory=list)
    """(width, height) of each page in points, for "view original" crops."""
    nodes: list[Node]
    issues: list[Issue] = Field(default_factory=list)
    pipeline_version: str
