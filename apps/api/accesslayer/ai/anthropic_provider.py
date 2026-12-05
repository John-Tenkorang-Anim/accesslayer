"""ModelProvider implementation backed by Claude (Anthropic API).

Credentials come from the environment (``ANTHROPIC_API_KEY``, or a profile
from ``ant auth login``). Nothing here is called unless the operator sets
``ACCESSLAYER_MODEL_PROVIDER=anthropic`` and the uploader opts in.
"""

from __future__ import annotations

import base64
import time
from typing import TypeVar

import anthropic
from pydantic import BaseModel

from accesslayer.ai import prompts
from accesslayer.ai.types import (
    EquationExplanation,
    EquationRequest,
    FigureDescription,
    FigureRequest,
    ModelCall,
    ModelOutputError,
    ModelRefusal,
)

T = TypeVar("T", bound=BaseModel)

# On a policy decline, the API retries the request on a fallback model itself.
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, model: str, effort: str, client: anthropic.Anthropic | None = None) -> None:
        self.model = model
        self.effort = effort
        self._client = client or anthropic.Anthropic(max_retries=3, timeout=180.0)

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

    def _call(self, *, system: str, image_png: bytes, text: str, output: type[T]) -> ModelCall[T]:
        started = time.perf_counter()
        response = self._client.beta.messages.parse(
            model=self.model,
            max_tokens=16000,
            system=system,
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            betas=[_FALLBACK_BETA],
            fallbacks="default",
            output_format=output,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": base64.standard_b64encode(image_png).decode("ascii"),
                            },
                        },
                        {"type": "text", "text": text},
                    ],
                }
            ],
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
