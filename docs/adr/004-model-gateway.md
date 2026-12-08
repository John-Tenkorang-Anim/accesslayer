# ADR 004: All AI calls go through a model gateway

**Status:** accepted (v0.1)

## Context
AI is needed for what rules cannot do (figure descriptions, notation
explanations). Model calls are slow, can fail or refuse, cost money, can be
wrong, and can leak private content. The README asks for a provider interface,
a model registry, caching, and traceability of every output.

## Decision
- `ModelProvider` protocol (`describe_figure`, `explain_equation`) with an Anthropic
  implementation; tests use a fake provider.
- `ModelGateway` wraps every call: content-hash cache, a `predictions` row per call
  (model, prompt version, input hash, output, latency, tokens, status), and
  failure isolation (one failed figure never fails a document).
- Prompts are versioned constants. Outputs are validated with structured outputs.
- AI is opt-in by the operator **and** the uploader.
- Default model: Claude Opus 5.5 (`claude-opus-5-5`) with adaptive thinking, effort
  configurable (`ACCESSLAYER_MODEL_EFFORT`, default `high`, because correctness of
  descriptions matters more than speed). Server-side refusal fallback is enabled.

## Alternatives
- *Calling the SDK directly from pipeline code.* Fast to write, impossible to audit, cache or swap.
- *A local VLM.* Desirable for the privacy-preserving mode ([project plan](../project-plan.md), section 24); fits behind the same protocol later.

## Consequences
- Any AI text in the reader can be traced to an exact model, prompt and input.
- Adding a provider (local model, another vendor) is one class.
