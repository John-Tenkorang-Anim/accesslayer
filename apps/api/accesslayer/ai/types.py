"""Inputs and outputs of every AI task, independent of any provider.

Output models double as the structured-output schema sent to the model, so the
model's reply is validated before anything else sees it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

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
