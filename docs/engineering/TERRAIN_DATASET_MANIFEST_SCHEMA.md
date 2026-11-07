# Terrain dataset manifest schema

`TerrainDatasetManifest` is schema version 1. It describes a terrain asset independently of its machine-local location. It contains identity, spatial metadata, file information, scientific metadata, provenance, governance, and an explicit `synthetic` flag.

The storage reference is relative to a configured data root. Public reports retain that relative reference and omit absolute paths. The manifest requires an ID, name, version, provider, product ID, description, storage reference, file format, source URL, and CRS. Size and SHA-256 are strongly expected; their absence becomes an integrity warning rather than a fabricated pass.

Governance is independent of technical validity. `usage_status`, `redistribution_status`, `acquisition_status`, and `verification_status` are enums. A structurally validated candidate can remain blocked from acquisition or redistribution.

The schema deliberately has no NASA defaults. Real product values require authoritative evidence after the current permission block is resolved.
