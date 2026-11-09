# R5 leap-boundary analytical bound — proposal for independent review

**Not approved, not executable reference data, not scientific acceptance.**
This research addresses #20's missing R5 behavior/bound decision. It introduces no
runtime code, kernel, observed ET, frozen tolerance or accepted fixture change.
Real input handling and execution remain gated by #19/#20. Sources inspected
2026-11-09; derivation below is Aurora's proposed mathematical argument, not a
published numerical UTC-to-ET reference pair.

## Evidence and assumptions

- [IERS Bulletin C 52](https://hpiers.obspm.fr/iers/bul/bulc/bulletinc.52), issued
  2016-07-06, identifies a positive leap at the end of 2016. The representable
  endpoints `2016-12-31T23:59:59Z` and `2017-01-01T00:00:00Z` enclose two TAI
  seconds when the intermediate leap marker is counted. This is not an assertion
  that their TDB separation is exactly two seconds.
- [NAIF Time Required Reading](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/req/time.html),
  sections "Terrestrial Time", "The Relationship between TT and TDB" and
  "Problems With the Formulation of DeltaET", gives constant TT-TAI and the
  periodic toolkit model below. Its parameters come from the LSK. The documented
  nominal values are not proof of any approved local file's contents.

Let `t` denote ET in TDB seconds past J2000 and let

```text
f(t) = K sin(E(t))
E(t) = M(t) + EB sin(M(t))
M(t) = M0 + M1 t
TDB - TT = f(t)
```

Angles in this model are radians; `K` has seconds, `M1` radians per TDB second,
and the resulting derivative bound below is dimensionless. A constant epoch
offset, if present in coordinate counts, cancels in differences.

The argument requires the reviewed runtime to implement this exact model with
the reviewed constants, and a correct UTC-to-TAI treatment of this leap event.
It neither checks those conditions nor proves the physical accuracy of the
toolkit's approximation. NAIF's quoted model-accuracy limit is not replaced by
the much smaller interval bound derived for the model itself.

## Derivation in continuous TT/TDB coordinates

1. Define `a = |K M1| (1 + |EB|)` and require `0 <= a < 1`.
2. Differentiation and `|cos| <= 1` give `|f'(t)| <= a`.
3. The chosen endpoints have `DeltaTT = DeltaTAI = 2 s`, since TT-TAI is constant.
4. Write `delta = t1 - t0`. Subtracting the endpoint TT/TDB relations gives
   `delta = 2 s + f(t1) - f(t0)`.
5. Since `d(TT)/dt = 1 - f'(t) >= 1-a > 0`, the model is monotone and `delta > 0`.
6. The mean-value theorem gives `|delta - 2 s| <= a delta`, hence

```text
2 s / (1+a) <= delta <= 2 s / (1-a)
|delta - 2 s| <= B_model = 2 s * a / (1-a)
```

This uses continuous TT/TDB coordinates. It does **not** integrate a smooth
UTC-offset formula through the leap marker. NAIF warns that a simple DeltaET
expression is insufficient for conversions inside leap seconds; the actual
leap-table handling remains a separately required runtime validation.

## Conditional nominal illustration

The cited NAIF document lists nominal `K=0.001657 s`, `EB=0.01671` and
`M1=0.000000199096871 rad/s`. Substitution gives `a < 1e-9` and the tighter
`B_model < 7e-10 s`. Exact rational arithmetic verified these two inequalities
and both endpoint inequalities; it did not evaluate a timestamp, sine, SPICE
routine or kernel. No observed ET or exact interval value was generated.

These are **conditional model bounds**, not a proposed sub-nanosecond executable
tolerance. A later independently verified LSK must establish actual constants
before any bound is bound to its identity. Changed parameters require a new
reviewed bound. No kernel file was acquired or inspected for this illustration.

## Numerical execution budget still missing

If actual returned endpoint errors have independently supported bounds `e0` and
`e1`, and interval/residual arithmetic has error bound `e_arithmetic`, then a
candidate check could use:

```text
|observed_delta - 2 s| <= B_model + e0 + e1 + e_arithmetic
```

This is a proposed comparison **structure**, not a frozen threshold. The endpoint
budget must include conversion-algorithm error and representation/rounding, not
just displayed precision or the final float ULP. Cancellation/subtraction and
platform/runtime behavior must be reviewed. No complete numerical error budget
has been established here; do not substitute zero or choose an allowance from
Aurora's observed residuals.

## Scope and acceptance decisions

Vicky and the independent reviewer must explicitly choose:

1. Accept this as a candidate independently derived **property bound** for R5,
   amend the argument, or require a separately published numerical reference.
2. Verify the leap interpretation, model equations, monotonicity and inequalities.
3. Establish the exact approved LSK/runtime model and constants through #19.
4. Supply and justify the complete execution error budget and freeze the rule.
5. Approve any needed new internal evidence representation in a focused design
   review. The current `IndependentReferenceDeclaration` interval field means a
   published numerical interval: this derivation must not be inserted there and
   mislabeled published evidence.
6. Separately authorize actual execution, then review results and provenance.

If any step is unresolved, R5 remains blocked. The current accepted fixture,
numeric expectation and tolerance remain unchanged/absent. No existing requirement
is removed and no source authenticity or approval is inferred from a model hash.

This property cannot detect a common constant offset in both endpoint ET values.
It cannot replace mandatory independent absolute references R1/R2/R4. It checks
only a local interval under the stated model and evidence assumptions; it does
not establish physical TDB accuracy, lunar-frame realization, terrain accuracy or
D1-02 acceptance. Engineering tests and skipped scientific cases cannot close #20
or authorize D2-01. No production entry, backend selection, dependency or API is
changed by this proposal.
