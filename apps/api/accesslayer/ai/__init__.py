"""AI layer. Everything that talks to a model goes through gateway.ModelGateway.

types.py               task inputs/outputs (provider-independent)
prompts.py             versioned prompts
gateway.py             caching, prediction registry, failure isolation
anthropic_provider.py  Claude implementation of ModelProvider
enrich.py              pipeline stage that adds descriptions to the IR
"""
