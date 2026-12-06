"""Deterministic spoken rendering of math text.

Turns "T = C + αN + βM" into "T equals C plus alpha N plus beta M".

This is rule-based on purpose: the spoken form must say exactly what the
expression says, so no model is involved. AI explanations are a separate,
clearly labeled layer (see ai/).
"""

from __future__ import annotations

import re

SYMBOLS: dict[str, str] = {
    # Greek
    "α": "alpha",
    "β": "beta",
    "γ": "gamma",
    "δ": "delta",
    "ε": "epsilon",
    "ϵ": "epsilon",
    "ζ": "zeta",
    "η": "eta",
    "θ": "theta",
    "ϑ": "theta",
    "ι": "iota",
    "κ": "kappa",
    "λ": "lambda",
    "μ": "mu",
    "ν": "nu",
    "ξ": "xi",
    "π": "pi",
    "ρ": "rho",
    "σ": "sigma",
    "τ": "tau",
    "υ": "upsilon",
    "φ": "phi",
    "ϕ": "phi",
    "χ": "chi",
    "ψ": "psi",
    "ω": "omega",
    "Γ": "capital gamma",
    "Δ": "capital delta",
    "Θ": "capital theta",
    "Λ": "capital lambda",
    "Ξ": "capital xi",
    "Π": "capital pi",
    "Σ": "capital sigma",
    "Φ": "capital phi",
    "Ψ": "capital psi",
    "Ω": "capital omega",
    # Relations
    "=": "equals",
    "≠": "is not equal to",
    "≈": "is approximately",
    "≡": "is equivalent to",
    "<": "is less than",
    ">": "is greater than",
    "≤": "is less than or equal to",
    "≥": "is greater than or equal to",
    "≪": "is much less than",
    "≫": "is much greater than",
    "∝": "is proportional to",
    "∼": "is distributed as",
    "~": "is distributed as",
    "→": "goes to",
    "↦": "maps to",
    "⇒": "implies",
    "⇔": "if and only if",
    "∈": "is in",
    "∉": "is not in",
    "⊂": "is a subset of",
    "⊆": "is a subset of or equal to",
    "∪": "union",
    "∩": "intersection",
    "∀": "for all",
    "∃": "there exists",
    # Operators
    "+": "plus",
    "−": "minus",
    "-": "minus",
    "±": "plus or minus",
    "×": "times",
    "·": "times",
    "∗": "times",
    "*": "times",
    "÷": "divided by",
    "/": "over",
    "√": "square root of",
    "∑": "sum of",
    "∏": "product of",
    "∫": "integral of",
    "∂": "partial",
    "∇": "gradient of",
    "∞": "infinity",
    "′": "prime",
    "'": "prime",
    "|": "bar",
    "‖": "norm",
    "!": "factorial",
    "∘": "composed with",
    "⊗": "tensor product",
    "⊕": "direct sum",
    "⊤": "transpose",
    "^": "to the power",
    "_": "sub",
    # Grouping
    "(": "open paren",
    ")": "close paren",
    "[": "open bracket",
    "]": "close bracket",
    "{": "open brace",
    "}": "close brace",
    "⟨": "open angle",
    "⟩": "close angle",
    ",": "comma",
    ";": "semicolon",
    ":": "colon",
}

SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹ⁿⁱ⁺⁻", "0123456789ni+-")
SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉ᵢⱼₖₙₜ", "0123456789ijknt")

FUNCTION_WORDS = {
    "log": "log",
    "ln": "natural log",
    "exp": "exp",
    "sin": "sine",
    "cos": "cosine",
    "tan": "tangent",
    "max": "max",
    "min": "min",
    "arg": "arg",
    "argmax": "arg max",
    "argmin": "arg min",
    "lim": "limit",
    "det": "determinant",
    "softmax": "softmax",
    "sup": "supremum",
    "inf": "infimum",
    "var": "variance",
    "tr": "trace",
}

_TOKEN = re.compile(
    r"(?P<sup>[⁰¹²³⁴⁵⁶⁷⁸⁹ⁿⁱ⁺⁻]+)"
    r"|(?P<sub>[₀₁₂₃₄₅₆₇₈₉ᵢⱼₖₙₜ]+)"
    r"|(?P<number>\d+(?:\.\d+)?)"
    r"|(?P<word>[A-Za-z]+)"
    r"|(?P<space>\s+)"
    r"|(?P<other>.)"
)


def _power(exponent: str) -> str:
    return {"2": "squared", "3": "cubed", "-1": "inverse", "T": "transpose"}.get(
        exponent, f"to the power {exponent}"
    )


def _word(word: str) -> str:
    if word.lower() in FUNCTION_WORDS:
        return FUNCTION_WORDS[word.lower()]
    # Single-letter variables are the norm in math; read "xy" as "x y".
    return " ".join(word) if len(word) <= 3 else word


def speak(text: str) -> str:
    parts: list[str] = []
    tokens = [m for m in _TOKEN.finditer(text) if m.lastgroup != "space"]
    i = 0
    while i < len(tokens):
        kind, value = tokens[i].lastgroup, tokens[i].group()
        nxt = tokens[i + 1].group() if i + 1 < len(tokens) else None

        if kind == "sup":
            parts.append(_power(value.translate(SUPERSCRIPTS)))
        elif kind == "sub":
            parts.append(f"sub {value.translate(SUBSCRIPTS)}")
        elif kind == "number":
            parts.append(value)
        elif kind == "word":
            parts.append(_word(value))
        elif value == "^" and nxt is not None and nxt not in "({":
            parts.append(_power(nxt))
            i += 1
        elif value == "_" and nxt is not None and nxt not in "({":
            parts.append(f"sub {_word(nxt)}")
            i += 1
        else:
            parts.append(SYMBOLS.get(value, value))
        i += 1

    return re.sub(r"\s+", " ", " ".join(parts)).strip()


MATH_CHARS = set("=≠≈≡<>≤≥∝∼→⇒∈∉⊂⊆∪∩∀∃+−±×·÷√∑∏∫∂∇∞‖^_") | set(
    k for k in SYMBOLS if len(k) == 1 and "Ͱ" <= k <= "Ͽ"
)


def math_density(text: str) -> float:
    """Share of non-space characters that are math symbols or Greek letters."""
    chars = [c for c in text if not c.isspace()]
    return sum(c in MATH_CHARS for c in chars) / len(chars) if chars else 0.0
