"""Versioned prompts.

Every prediction is stored with the prompt version that produced it, so when
you change a prompt, bump its version. Old outputs then stay traceable, and the
cache will not serve answers written for the old prompt.
"""

from __future__ import annotations

from accesslayer.ai.types import EquationRequest, FigureRequest

FIGURE_PROMPT_VERSION = "figure-v1"
EQUATION_PROMPT_VERSION = "equation-v1"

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
