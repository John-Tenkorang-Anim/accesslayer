"""Inputs and outputs of every AI task, independent of any provider.

Output models double as the structured-output schema sent to the model, so the
model's reply is validated before anything else sees it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field

# --- Task inputs ---------------------------------------------------------------


@dataclass(frozen=True)
class FigureRequest:
    image_png: bytes
    caption: str | None
    labels: list[str]
    """Text printed inside the figure, extracted verbatim from the PDF."""
    mentions: list[str]
    """Sentences in the document that refer to this figure."""
    document_title: str


@dataclass(frozen=True)
class EquationRequest:
    image_png: bytes
    text: str
    """The expression as extracted from the PDF text layer (may be lossy)."""
    number: str | None
    context: str
    """The paragraph before the equation, which usually defines its symbols."""


ReadingLevel = Literal["grade1", "grade5", "high_school", "university"]
"""Who an explanation is written for. "grade1" is a 6-year-old; "university" a
first-year student who is new to the field."""

READING_LEVELS: dict[str, str] = {
    "grade1": "a 6-year-old in Grade 1: very short sentences, everyday words, one idea at a "
    "time, and a familiar comparison from a child's life",
    "grade5": "a 10-year-old in Grade 5: short sentences, simple words, and a concrete example",
    "high_school": "a high-school student: clear sentences; technical words only when "
    "they are explained",
    "university": "a first-year university student who is new to this field: keep the "
    "important technical terms and explain each one",
}


@dataclass(frozen=True)
class ExplainRequest:
    level: ReadingLevel
    document_title: str
    passage: str
    """The text to explain: a paragraph, a selection, or the whole paper (for a summary)."""
    context: str
    """Nearby text (the section around the passage) to ground the explanation."""
    kind: Literal["passage", "summary"] = "passage"


@dataclass(frozen=True)
class PracticeRequest:
    level: ReadingLevel
    document_title: str
    passages: tuple[tuple[str, str], ...]
    """(passage id, text) pairs, in reading order: what the questions may be about."""
    count: int = 5
    avoid: tuple[str, ...] = ()
    """Questions the reader already has, so new ones are different."""


@dataclass(frozen=True)
class ChatTurn:
    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class AskRequest:
    level: ReadingLevel
    document_title: str
    document_text: str
    question: str
    focus: str | None = None
    """A passage the reader is asking about, if they started from one."""
    history: tuple[ChatTurn, ...] = ()
    web_search: bool = False


# --- Task outputs ----------------------------------------------------------------


class FigureDescription(BaseModel):
    figure_type: str = Field(description="e.g. line chart, bar chart, diagram, photograph, table")
    concise: str = Field(description="One or two sentences: what the figure shows and its point.")
    detailed: str = Field(
        description="A fuller description: axes, legend, groups, and the relationships shown."
    )
    uncertain: list[str] = Field(
        description="Anything that could not be read or determined with confidence."
    )


class Symbol(BaseModel):
    symbol: str
    meaning: str


class EquationExplanation(BaseModel):
    latex: str = Field(description="The equation in LaTeX, transcribed from the image.")
    explanation: str = Field(description="Plain-language explanation of what the equation says.")
    symbols: list[Symbol] = Field(description="Each symbol and what it stands for.")
    uncertain: list[str] = Field(
        description="Anything that could not be read or determined with confidence."
    )


class Term(BaseModel):
    term: str
    meaning: str = Field(description="A one-sentence meaning at the requested reading level.")


class Explanation(BaseModel):
    explanation: str = Field(
        description="The passage explained at the requested reading level, in plain sentences."
    )
    key_terms: list[Term] = Field(
        description="Up to five words from the passage that the reader may not know."
    )


class PracticeQuestion(BaseModel):
    question: str = Field(description="A question a reader can answer from the passage alone.")
    answer: str = Field(description="A short answer, in the passage's own terms.")
    passage_id: str = Field(description="The id of the passage that holds the answer.")


class PracticeSet(BaseModel):
    questions: list[PracticeQuestion]


@dataclass(frozen=True)
class FindFigureRequest:
    query: str
    """What the reader remembers about the figure, in their own words."""
    figures: tuple[tuple[str, str], ...]
    """(key, everything known about the figure as text), for every candidate."""


class FigureMatch(BaseModel):
    key: str = Field(description="The key of a figure from the list.")
    why: str = Field(description="One short sentence: what in the figure matches the request.")


class FigureMatches(BaseModel):
    matches: list[FigureMatch] = Field(
        description="Up to five figures, best match first. Empty when nothing fits."
    )


class Source(BaseModel):
    title: str
    url: str


class Answer(BaseModel):
    text: str
    sources: list[Source] = Field(default_factory=list)


# --- Provider result ---------------------------------------------------------------

T = TypeVar("T", bound=BaseModel)


@dataclass
class ModelCall(Generic[T]):
    output: T
    model: str
    latency_ms: float
    input_tokens: int | None = None
    output_tokens: int | None = None


class ModelRefusal(Exception):
    """The model declined the request (a safety policy decision, not an error)."""


class ModelOutputError(Exception):
    """The model answered, but not in a usable form (truncated, unparseable)."""


class ModelUnavailable(Exception):
    """The model can't be used until someone acts: no credit, a revoked key, a busy account.

    The message is written for the reader, who sees it instead of a generic
    "try again", since trying again won't help.
    """
