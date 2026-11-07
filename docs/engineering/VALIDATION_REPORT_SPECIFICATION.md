# Validation report specification

Each pipeline report includes a run ID, UTC timestamp, pipeline/validator version, dataset ID/version, manifest schema version/reference, declared input SHA-256, findings, overall status, coverage, registration result, and known limitations. Findings preserve individual check status, severity, observed/expected values, and source reference.

`PipelineReport.to_dict()` is JSON-ready and deliberately strips absolute `path` values. Callers may write deterministic report payloads to a configured output directory; timestamps and generated run IDs are the only runtime-variable fields, and tests can supply fixed values for reproducibility.
