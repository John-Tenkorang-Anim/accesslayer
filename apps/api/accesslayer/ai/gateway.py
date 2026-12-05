"""The model gateway: the only path from AccessLayer to an AI model.

    pipeline ──> ModelGateway ──> ModelProvider (Anthropic, a local model, a fake in tests)
                     │
                     ├── cache        identical input + model + prompt version -> stored answer
                     ├── registry     every call recorded in the ``predictions`` table
                     └── isolation    a failed or refused call returns None; the
                                      document is still delivered without that description

Callers get ``GeneratedText`` objects ready to put in the IR. Each names its
model, prompt version and prediction id, so any AI output a user sees can be
traced back to exactly how it was produced.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Protocol

from pydantic import BaseModel
from sqlalchemy import select

from accesslayer.ai import prompts
from accesslayer.ai.types import (
    EquationExplanation,
    EquationRequest,
    FigureDescription,
    FigureRequest,
    ModelCall,
    ModelRefusal,
)
from accesslayer.config import Settings
from accesslayer.db import Prediction, new_id, session_scope
from accesslayer.ir.schema import GeneratedText, SymbolDefinition

log = logging.getLogger(__name__)


class ModelProvider(Protocol):
    name: str
    model: str

    def describe_figure(self, req: FigureRequest) -> ModelCall[FigureDescription]: ...
    def explain_equation(self, req: EquationRequest) -> ModelCall[EquationExplanation]: ...


class EquationResult(BaseModel):
    latex: GeneratedText
    explanation: GeneratedText
    symbols: list[SymbolDefinition]


class ModelGateway:
    def __init__(self, provider: ModelProvider) -> None:
        self.provider = provider

    # --- Tasks -------------------------------------------------------------------

    def describe_figure(
        self, *, document_id: str, node_id: str, req: FigureRequest
    ) -> GeneratedText | None:
        key = _hash(
            "describe_figure",
            self.provider.name,
            self.provider.model,
            prompts.FIGURE_PROMPT_VERSION,
            req.image_png,
            json.dumps([req.caption, req.labels, req.mentions], ensure_ascii=False),
        )
        result = self._run(
            task="describe_figure",
            prompt_version=prompts.FIGURE_PROMPT_VERSION,
            document_id=document_id,
            node_id=node_id,
            input_hash=key,
            call=lambda: self.provider.describe_figure(req),
            output_type=FigureDescription,
        )
        if result is None:
            return None
        output, prediction_id, model = result
        return GeneratedText(
            text=output.concise,
            detail=output.detailed,
            uncertain=output.uncertain,
            model=model,
            prompt_version=prompts.FIGURE_PROMPT_VERSION,
            prediction_id=prediction_id,
        )

    def explain_equation(
        self, *, document_id: str, node_id: str, req: EquationRequest
    ) -> EquationResult | None:
        key = _hash(
            "explain_equation",
            self.provider.name,
            self.provider.model,
            prompts.EQUATION_PROMPT_VERSION,
            req.image_png,
            json.dumps([req.text, req.number, req.context], ensure_ascii=False),
        )
        result = self._run(
            task="explain_equation",
            prompt_version=prompts.EQUATION_PROMPT_VERSION,
            document_id=document_id,
            node_id=node_id,
            input_hash=key,
            call=lambda: self.provider.explain_equation(req),
            output_type=EquationExplanation,
        )
        if result is None:
            return None
        output, prediction_id, model = result
        common = {
            "model": model,
            "prompt_version": prompts.EQUATION_PROMPT_VERSION,
            "prediction_id": prediction_id,
        }
        return EquationResult(
            latex=GeneratedText(text=output.latex, **common),
            explanation=GeneratedText(
                text=output.explanation, uncertain=output.uncertain, **common
            ),
            symbols=[SymbolDefinition(symbol=s.symbol, meaning=s.meaning) for s in output.symbols],
        )

    # --- Cache + registry ------------------------------------------------------

    def _run(self, *, task, prompt_version, document_id, node_id, input_hash, call, output_type):
        record = {
            "document_id": document_id,
            "node_id": node_id,
            "task": task,
            "provider": self.provider.name,
            "prompt_version": prompt_version,
            "input_hash": input_hash,
        }

        cached = _find_cached(input_hash)
        if cached is not None:
            prediction_id = _record(
                **record,
                model=cached.model,
                status="cache_hit",
                output=cached.output,
                latency_ms=0.0,
            )
            return output_type.model_validate(cached.output), prediction_id, cached.model

        try:
            result: ModelCall = call()
        except ModelRefusal as exc:
            _record(**record, model=self.provider.model, status="refused", error=str(exc))
            log.info("Model declined %s for %s/%s: %s", task, document_id, node_id, exc)
            return None
        except Exception as exc:  # ModelOutputError, network, ...: never sink the whole document
            _record(**record, model=self.provider.model, status="error", error=repr(exc)[:2000])
            log.warning("Model call %s failed for %s/%s: %r", task, document_id, node_id, exc)
            return None

        prediction_id = _record(
            **record,
            model=result.model,
            status="ok",
            output=result.output.model_dump(),
            latency_ms=result.latency_ms,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
        )
        return result.output, prediction_id, result.model


def _hash(*parts: str | bytes) -> str:
    digest = hashlib.sha256()
    for part in parts:
        data = part if isinstance(part, bytes) else part.encode("utf-8")
        digest.update(len(data).to_bytes(8, "big"))  # length-prefix: no ambiguous joins
        digest.update(data)
    return digest.hexdigest()


def _find_cached(input_hash: str) -> Prediction | None:
    with session_scope() as session:
        return session.scalars(
            select(Prediction)
            .where(Prediction.input_hash == input_hash, Prediction.status == "ok")
            .order_by(Prediction.created_at.desc())
            .limit(1)
        ).first()


def _record(**fields) -> str:
    prediction_id = new_id("pred")
    with session_scope() as session:
        session.add(Prediction(id=prediction_id, **fields))
    return prediction_id


def build_gateway(settings: Settings) -> ModelGateway | None:
    if settings.model_provider == "anthropic":
        from accesslayer.ai.anthropic_provider import AnthropicProvider

        return ModelGateway(AnthropicProvider(settings.anthropic_model, settings.model_effort))
    return None
