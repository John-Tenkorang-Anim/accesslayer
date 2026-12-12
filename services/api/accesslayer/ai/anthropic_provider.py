"""ModelProvider implementation backed by Claude (Anthropic API).

Credentials are a key saved on the Settings page, or else the environment
(``ANTHROPIC_API_KEY``, or a profile from ``ant auth login``); see
``connection.py``. Nothing here is called unless a model is connected, and
only for what a reader asks for or an uploader opts in to.
"""

from __future__ import annotations

import base64
import time
from typing import TypeVar

import anthropic
from pydantic import BaseModel

from accesslayer.ai import prompts
from accesslayer.ai.types import (
    Answer,
    AskRequest,
    EquationExplanation,
    EquationRequest,
    ExplainRequest,
    Explanation,
    FigureDescription,
    FigureMatches,
    FigureRequest,
    FindFigureRequest,
    ModelCall,
    ModelOutputError,
    ModelRefusal,
    ModelUnavailable,
    PracticeRequest,
    PracticeSet,
    Source,
)

T = TypeVar("T", bound=BaseModel)

# On a policy decline, the API retries the request on a fallback model itself.
_FALLBACK_BETA = "server-side-fallback-2026-07-01"
_WEB_SEARCH_TOOL = {"type": "web_search_20260318", "name": "web_search", "max_uses": 3}
_MAX_RESUMES = 3


def _unavailable(exc: anthropic.APIError) -> ModelUnavailable | None:
    """A reason the reader can act on, for errors that retrying won't fix."""
    if isinstance(exc, anthropic.AuthenticationError):
        return ModelUnavailable(
            "Anthropic no longer accepts the saved API key. Connect a new key in Settings."
        )
    if isinstance(exc, anthropic.PermissionDeniedError):
        return ModelUnavailable(
            "The saved API key isn't allowed to use this model. Check the key in Settings."
        )
    if isinstance(exc, anthropic.BadRequestError) and "credit balance" in str(exc).lower():
        # Anthropic reports an empty balance as a 400 with no separate error type.
        return ModelUnavailable(
            "The Anthropic account for the saved key has run out of credit. Add credit "
            "under Plans & Billing at console.anthropic.com, then try again."
        )
    if isinstance(exc, anthropic.RateLimitError):
        return ModelUnavailable("The AI is busy right now. Try again in a minute.")
    return None


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        model: str,
        effort: str,
        client: anthropic.Anthropic | None = None,
        api_key: str | None = None,
    ) -> None:
        self.model = model
        self.effort = effort
        # With no key given, the SDK finds credentials in the environment.
        self._client = client or anthropic.Anthropic(api_key=api_key, max_retries=3, timeout=180.0)

    def describe_figure(self, req: FigureRequest) -> ModelCall[FigureDescription]:
        return self._call(
            system=prompts.FIGURE_SYSTEM,
            image_png=req.image_png,
            text=prompts.figure_user_text(req),
            output=FigureDescription,
        )

    def explain_equation(self, req: EquationRequest) -> ModelCall[EquationExplanation]:
        return self._call(
            system=prompts.EQUATION_SYSTEM,
            image_png=req.image_png,
            text=prompts.equation_user_text(req),
            output=EquationExplanation,
        )

    def explain(self, req: ExplainRequest) -> ModelCall[Explanation]:
        return self._call(
            system=prompts.EXPLAIN_SYSTEM,
            image_png=None,
            text=prompts.explain_user_text(req),
            output=Explanation,
        )

    def practice(self, req: PracticeRequest) -> ModelCall[PracticeSet]:
        return self._call(
            system=prompts.PRACTICE_SYSTEM,
            image_png=None,
            text=prompts.practice_user_text(req),
            output=PracticeSet,
        )

    def find_figures(self, req: FindFigureRequest) -> ModelCall[FigureMatches]:
        return self._call(
            system=prompts.FIND_FIGURE_SYSTEM,
            image_png=None,
            text=prompts.find_figure_user_text(req),
            output=FigureMatches,
        )

    def ask(self, req: AskRequest) -> ModelCall[Answer]:
        """Answer a question about a paper, optionally searching the web.

        The paper's text goes first with a cache breakpoint, so follow-up
        questions about the same paper reuse the cached prefix.
        """
        started = time.perf_counter()
        turns = [*req.history, None]  # None marks the new question
        messages: list[dict] = []
        for i, turn in enumerate(turns):
            text = prompts.ask_user_text(req) if turn is None else turn.text
            role = "user" if turn is None else turn.role
            content: list[dict] = [{"type": "text", "text": text}]
            if i == 0:
                content.insert(
                    0,
                    {
                        "type": "text",
                        "text": prompts.ask_document_text(req),
                        "cache_control": {"type": "ephemeral"},
                    },
                )
            messages.append({"role": role, "content": content})

        params = {
            "model": self.model,
            "max_tokens": 16000,
            "system": prompts.ASK_SYSTEM,
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": self.effort},
            "betas": [_FALLBACK_BETA],
            "fallbacks": "default",
        }
        if req.web_search:
            params["tools"] = [_WEB_SEARCH_TOOL]

        response = self._create(messages=messages, **params)
        # A long server-side search can pause; send the turn back to resume it.
        resumes = 0
        while response.stop_reason == "pause_turn" and resumes < _MAX_RESUMES:
            messages.append({"role": "assistant", "content": response.content})
            response = self._create(messages=messages, **params)
            resumes += 1

        if response.stop_reason == "refusal":
            raise ModelRefusal(getattr(response.stop_details, "category", None) or "refused")
        text_parts: list[str] = []
        sources: dict[str, Source] = {}
        for block in response.content:
            if getattr(block, "type", None) != "text":
                continue
            text_parts.append(block.text)
            for citation in getattr(block, "citations", None) or []:
                url = getattr(citation, "url", None)
                if url and url not in sources:
                    sources[url] = Source(title=getattr(citation, "title", None) or url, url=url)
        answer = "".join(text_parts).strip()
        if not answer:
            raise ModelOutputError(f"No answer (stop_reason={response.stop_reason})")

        return ModelCall(
            output=Answer(text=answer, sources=list(sources.values())),
            model=response.model,
            latency_ms=(time.perf_counter() - started) * 1000,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )

    def _create(self, **params):
        try:
            return self._client.beta.messages.create(**params)
        except anthropic.APIError as exc:
            raise (_unavailable(exc) or exc) from exc

    def _parse(self, **params):
        try:
            return self._client.beta.messages.parse(**params)
        except anthropic.APIError as exc:
            raise (_unavailable(exc) or exc) from exc

    def _call(
        self, *, system: str, image_png: bytes | None, text: str, output: type[T]
    ) -> ModelCall[T]:
        started = time.perf_counter()
        content: list[dict] = [{"type": "text", "text": text}]
        if image_png is not None:
            content.insert(
                0,
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": base64.standard_b64encode(image_png).decode("ascii"),
                    },
                },
            )
        response = self._parse(
            model=self.model,
            max_tokens=16000,
            system=system,
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            betas=[_FALLBACK_BETA],
            fallbacks="default",
            output_format=output,
            messages=[{"role": "user", "content": content}],
        )
        latency_ms = (time.perf_counter() - started) * 1000

        if response.stop_reason == "refusal":
            raise ModelRefusal(getattr(response.stop_details, "category", None) or "refused")
        if response.stop_reason == "max_tokens" or response.parsed_output is None:
            raise ModelOutputError(f"No usable output (stop_reason={response.stop_reason})")

        return ModelCall(
            output=response.parsed_output,
            model=response.model,
            latency_ms=latency_ms,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
