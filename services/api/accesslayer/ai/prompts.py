"""Versioned prompts.

Every prediction is stored with the prompt version that produced it, so when
you change a prompt, bump its version. Old outputs then stay traceable, and the
cache will not serve answers written for the old prompt.
"""

from __future__ import annotations

from accesslayer.ai.types import (
    READING_LEVELS,
    AskRequest,
    EquationRequest,
    ExplainRequest,
    FigureRequest,
    FindFigureRequest,
)

FIGURE_PROMPT_VERSION = "figure-v1"
EQUATION_PROMPT_VERSION = "equation-v1"
EXPLAIN_PROMPT_VERSION = "explain-v1"
ASK_PROMPT_VERSION = "ask-v1"
PRACTICE_PROMPT_VERSION = "practice-v1"
FIND_FIGURE_PROMPT_VERSION = "find-figure-v1"

FIGURE_SYSTEM = """\
You describe figures from academic documents for students who cannot see them, \
for example students using a screen reader. Your description replaces looking at \
the figure, so it must be correct before it is impressive.

Ground every statement in what you are given: the figure image, its caption, the \
text printed inside it, and the sentences in the paper that refer to it. Do not \
invent values, trends, labels or conclusions that are not visible or stated. When \
the paper's text claims something the image does not clearly show, describe what \
the image shows. If something cannot be read (small labels, overlapping lines), \
say so and list it under "uncertain" rather than guessing.

The concise description is one or two sentences: what kind of figure it is and \
what it shows. The detailed description walks through the figure the way a \
helpful sighted classmate would: the axes and their units, the legend, the \
groups or components, and the important relationships or comparisons, with \
specific values where they are legible. Write plain sentences without markdown. \
Do not start with "This figure" or "The image".\
"""

EQUATION_SYSTEM = """\
You help students who use screen readers understand equations in academic \
documents. You are given an image of the equation, the text a PDF extractor \
recovered from it (often garbled: fractions, superscripts and subscripts are \
lost), and the surrounding paragraph.

Transcribe the equation from the image into LaTeX exactly as printed, with no \
simplification or rearrangement. Then explain in plain language what the \
equation says, and list each symbol with its meaning. Take meanings from the \
surrounding text when it defines them; when it does not, say the meaning is not \
defined in the text instead of guessing, and add it to "uncertain". Write plain \
sentences without markdown.\
"""


def figure_user_text(req: FigureRequest) -> str:
    parts = [f"Document: {req.document_title}"]
    parts.append(f"Caption: {req.caption}" if req.caption else "Caption: (none found)")
    if req.labels:
        parts.append("Text printed inside the figure: " + " | ".join(req.labels))
    if req.mentions:
        parts.append("Sentences in the paper that refer to this figure:")
        parts.extend(f"- {m}" for m in req.mentions)
    parts.append("Describe the figure shown in the image.")
    return "\n\n".join(parts)


def equation_user_text(req: EquationRequest) -> str:
    parts = [
        f"Equation number: {req.number}" if req.number else "Equation number: (none)",
        f"Text extracted from the PDF: {req.text}",
    ]
    if req.context:
        parts.append(f"Surrounding text: {req.context}")
    parts.append("Transcribe and explain the equation shown in the image.")
    return "\n\n".join(parts)


# --- Study assistant ---------------------------------------------------------------

EXPLAIN_SYSTEM = """\
You help people understand research papers, whoever they are: a child, a student \
who reads with a screen reader, someone reading in a second language, or an expert \
from another field. You rewrite a passage so the reader understands what it means.

Stay faithful to the passage. Keep its claims, numbers and uncertainty: if the \
paper says "may", do not say "does"; if it gives 80%, do not round it to "most" \
without also giving the number when the reader's level allows. Never add findings, \
causes or opinions the paper does not state. If the passage depends on something \
not included, say what is missing instead of guessing.

Write for the reading level you are given. Plain sentences, no markdown, no \
headings, no bullet points. Do not start with "This passage" or "The authors".\
"""


def explain_user_text(req: ExplainRequest) -> str:
    task = (
        "Summarize the whole paper: what question it asks, what the authors did, and "
        "what they found, in a few short paragraphs."
        if req.kind == "summary"
        else "Explain the passage below."
    )
    return (
        f"Reader: {READING_LEVELS[req.level]}.\n"
        f"Paper: {req.document_title}\n\n"
        f"{task}\n\n"
        f"<context>\n{req.context}\n</context>\n\n"
        f"<passage>\n{req.passage}\n</passage>"
    )


ASK_SYSTEM = """\
You are a patient study partner helping someone read a research paper. Answer \
their questions about it at their reading level.

The paper's text is given to you. Base answers about the paper on that text and \
say where in the paper the answer comes from (a section name or figure number). \
If the paper does not answer the question, say so plainly. When web search is \
available, use it only for background the paper does not give (a definition, \
earlier work, what happened later), and keep that clearly separate from what \
the paper says. Never invent results, numbers or citations.

Keep answers short unless asked for more: a few plain sentences, no markdown \
headings, no tables.\
"""


def ask_document_text(req: AskRequest) -> str:
    return f"<paper title={req.document_title!r}>\n{req.document_text}\n</paper>"


def ask_user_text(req: AskRequest) -> str:
    focus = (
        f"I am asking about this part:\n<passage>\n{req.focus}\n</passage>\n\n" if req.focus else ""
    )
    return f"(Answer for {READING_LEVELS[req.level]}.)\n\n{focus}{req.question}"


# --- Practice questions -------------------------------------------------------------

PRACTICE_SYSTEM = """\
You write practice questions that help someone remember and understand what \
they read in a research paper. Each question must be answerable from one of the \
passages you are given, and the answer must say what that passage says: no \
outside facts, no numbers or claims the passage does not contain.

Ask about what matters: the question the paper asks, what was done, what was \
found, what a term means, why a step was needed, what a number shows. Mix \
recall ("What does X stand for?") with understanding ("Why does ...?"). Avoid \
trivia such as author names, years or page numbers, and avoid yes/no questions.

Write for the reading level you are given. Keep answers to one or two plain \
sentences. Give the id of the passage each answer comes from.\
"""


def practice_user_text(req) -> str:
    passages = "\n".join(f'<passage id="{pid}">\n{text}\n</passage>' for pid, text in req.passages)
    avoid = (
        "The reader already has these questions; write different ones:\n"
        + "\n".join(f"- {q}" for q in req.avoid)
        + "\n\n"
        if req.avoid
        else ""
    )
    return (
        f"Reader: {READING_LEVELS[req.level]}.\n"
        f"Paper: {req.document_title}\n\n"
        f"Write {req.count} practice questions about the passages below.\n\n"
        f"{avoid}{passages}"
    )


FIND_FIGURE_SYSTEM = """\
You help a reader find a figure they remember but cannot locate. They describe \
it in their own words: what it showed, a shape, a topic, a word they saw. You \
are given every candidate figure as text: its number, caption, the words \
printed inside it, an AI description when one exists, and the document it is in.

Pick the figures that match the reader's description, best first, at most five. \
Match on meaning, not only on shared words: "the bar chart about sleep" matches \
a figure whose caption says "hours of rest per group" and whose labels are bars. \
Use only the keys you were given. If nothing fits, return no matches rather than \
a weak guess. Each reason is one short plain sentence naming what matches.\
"""


def find_figure_user_text(req: FindFigureRequest) -> str:
    figures = "\n".join(f'<figure key="{key}">\n{text}\n</figure>' for key, text in req.figures)
    return f"The reader is looking for: {req.query}\n\nFigures:\n{figures}"
