# Terrain dataset registry

The in-memory `TerrainDatasetRegistry` contains manifests that passed the supplied structural pipeline report. It is deterministic, has no database or network dependency, lists entries in ID order, and rejects duplicate IDs and ID/version conflicts.

Registration means only that a declared local asset passed the selected structural checks. It does not grant data rights, mark a dataset scientifically approved, or make it available through the API.
