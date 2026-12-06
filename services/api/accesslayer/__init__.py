"""AccessLayer: academic PDF -> semantic IR -> accessible reader.

Package map (read in this order if you are new):

    ir/          The Semantic Intermediate Representation: the contract between
                 the pipeline (producer) and every renderer (consumer).
    pipeline/    Deterministic document understanding: PDF -> IR.
    ai/          Model gateway: the only place that talks to AI models.
    jobs/        Durable job queue and the worker process that runs the pipeline.
    api/         HTTP API used by the web reader.
    evaluation/  Metrics for measuring the pipeline against annotated documents.
"""

__version__ = "0.1.0"
