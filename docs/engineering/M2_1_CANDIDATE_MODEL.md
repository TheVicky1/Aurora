# M2.1 candidate identity and validation

M2.1 adds an internal candidate-domain boundary only. It does not execute a
horizon calculation, select a terrain manifest, aggregate results, compare
candidates, expose an API, or create persistent history.

`CandidateSite` uses the existing `LunarCoordinate` unchanged. Its
`candidate_id` is caller-provided, case-sensitive identity; it is neither
generated nor derived from the label or coordinate. Empty, whitespace-only,
leading/trailing-whitespace, and control-character IDs are rejected. Labels
are optional display text: absent or blank labels become `null` and do not
participate in identity.

`validate_candidates()` validates every source entry independently in original
order. Every exact duplicate of a recoverable valid ID is rejected, including
an occurrence that also has another validation error. A rejected outcome never
contains an executable candidate. `VALIDATED` means input validation only; it
does not mean that M1 ran or that a horizon calculation completed.

Coordinate height remains `LunarCoordinate.height_m`. A later M2.2 mapping
will pass it to `HorizonRequest.observer`, and will pass separately configured
observer height to `HorizonRequest.observer_height_m`; M2.1 neither combines
nor interprets those values.

The domain remains synthetic-only. The M1 fixture convention is not a real
lunar coordinate transformation, and M2.1 makes no terrain-accuracy, landing
suitability, safety, or scientific-certification claim.
