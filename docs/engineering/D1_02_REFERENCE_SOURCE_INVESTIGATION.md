# D1-02 independent-reference investigation

Documentation-only investigation under [Vicky's #20 follow-up approval](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6724004194),
inspected 2026-11-08 and source-checked again 2026-11-09. No kernel, scientific
conversion, online ephemeris service or
implementation-generated oracle was used. Existing R1–R7 fixtures are unchanged.
Findings are proposals for review, not approved executable reference cases.

## Source ledger and case disposition

| Case | Inspected primary evidence | Finding and disposition |
|---|---|---|
| R1 | [NAIF `str2et_c`](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/cspice/str2et_c.html), Examples 1 and Detailed Output | Published UTC `2017-07-14T19:46:00`, candidate `naif0012.tls`, ET `553333629.183727`, printed to six fractional places. Keep existing target; no observed Aurora output or approved tolerance. |
| R2 | [NAIF `utc2et_c`](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/cspice/utc2et_c.html), Examples 1–2 | The pre-2000 list illustrates parsing, without numerical ET pairs. The complete numerical example uses 2003, not the current 1999 R2 input. It does not resolve R2. |
| R2 / R4 alternative | [NAIF `et2utc_c`](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/cspice/et2utc_c.html), Examples 1–2 and rounding rules | Example 1 pairs ET `-527644192.5403653` with rounded 1983 UTC strings, including `1983-103 // 12:09:14.27400`. This is a candidate reverse/precision-limited reference at another epoch, not the present R2 or R4 target. Review input change, kernel assumptions and rounding bounds before use. |
| R3 / R6 | Existing accepted offset-equivalence/repeatability plan | Property checks are not additional independent absolute expectations. Keep original input indices, pinned context and proposed fresh-worker counts. Neither execution nor exact-comparison criteria are approved here. |
| R5 | [IERS Bulletin C 52](https://hpiers.obspm.fr/iers/bul/bulc/bulletinc.52), UTC time-step sequence and UTC–TAI history, issued 2016-07-06 | Confirms the intermediate leap-second marker between the selected representable endpoints. Supplies UTC/TAI evidence, not a pinned TDB interval or approved numerical TDB tolerance. R5 remains pending. |
| R4 / R5 interpretation | [NAIF Time Required Reading](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/req/time.html), TT/TDB relationship and toolkit ET definition | TDB differs periodically from TT. A fractional UTC increment or leap-boundary interval must not be assigned an exact TDB difference by a fixed-offset assumption. |
| Representability | [Python 3.12 `datetime`](https://docs.python.org/3.12/library/datetime.html), supported values and leap-second notes | Python datetime excludes second 60. Keep representable endpoints; software normalization is not a leap-second-aware scientific conversion. |

### Important limits on the alternative pre-J2000 example

The `et2utc_c` page's first example assumes nominal kernel-pool values without
identifying an exact LSK filename there. Its second example names `naif0012.tls`
and uses the same ET, but prints a Julian UTC date at finite precision. Do not
silently combine their assumptions into an exact, pinned microsecond UTC-to-ET
oracle. Reversing a rounded UTC string does not recover the original ET exactly.
An independent reviewer must establish a supported bound and approve any case
revision; R2/R4 and their existing input epochs are not changed by this finding.

Published NAIF examples are independent of Aurora's implementation, but still
exercise the CSPICE algorithm family. They are regression/reference evidence,
not a separate demonstration of physical time-scale accuracy. A parsing example,
a numerical example at a different epoch, and a rounded reverse conversion each
have different evidentiary scope. No broader search-completeness claim is made.

### Leap-boundary evidence

Bulletin C 52 identifies the UTC markers `23:59:59`, `23:59:60`, then `00:00:00`,
and the associated UTC–TAI step. That supports the existence of the leap event.
It does not publish the requested ET endpoint values or a TDB residual bound.
NAIF describes a time-dependent TT/TDB difference. Therefore no exact TDB interval
is filled into R5, and Python subtraction of the two datetimes is not an oracle.

## Tolerance disposition

- Existing R1 **proposal**: absolute `1e-6 s`, relative zero. Six-decimal rounding
  motivates a finite publication-precision allowance; platform/runtime comparison
  and reviewer approval are still required. This is not an accepted threshold or
  a physical accuracy claim.
- R2/R4: no exact independently reviewed value for the current inputs was
  established by this investigation. Values, precision/context and thresholds
  remain absent. Do not interpolate or shift the R1 value.
- R5: leap evidence is available, but a reviewed numerical TDB relationship and
  tolerance remain missing. No fixed two-second TDB oracle is asserted.
- R3/R6: exact equality remains a proposed property rule. It must be reviewed for
  the pinned runtime/platform and bound to the precise input/case revision.
- R7: error controls need reviewed expected error behavior, not an ET tolerance.

The new runner-preparation module can record a **declared frozen tolerance**, but
never verifies or accepts that declaration. No real frozen record is supplied.
No numerical threshold is widened after seeing an execution failure; no execution
occurs in this phase.

### R5 follow-up research — conditional analytical property

The [R5 analytical-bound proposal](D1_02_R5_ANALYTICAL_BOUND_PROPOSAL.md), inspected
2026-11-09, derives a conditional interval bound from IERS leap evidence and NAIF's
documented TT/TDB model. It is an independently reviewable derivation, not a new
published numerical oracle. Actual constants, an execution error budget and the
evidence-category decision remain unresolved. No fixture or scientific acceptance
status changes; the original R5 numerical evidence gap remains visible.

## Required review before scientific execution

1. Select exact mandatory inputs and reviewed source revision/location/precision.
   Explicitly approve or reject the alternative 1983 reference; do not substitute
   it silently for the accepted pending matrix.
2. Establish exact LSK/runtime/platform assumptions and lawful approved input
   identity through #19. A public source URL is not custody/use authorization.
3. Independently approve numerical expectations or property rules and frozen
   tolerance rationale. Missing evidence remains blocked.
4. Review source/case/context fingerprint bindings and the actual trusted approval
   mechanism for future execution; declaration fingerprints are not signatures.
5. Authorize real execution separately, retain actual observations/residuals and
   obtain scientific/team acceptance. Software preparation, mocks and skips do not
   complete Level 3 or unblock D2-01.

Only citations and paraphrased findings are stored here. No scientific payload,
private custody record/path, actual kernel checksum or execution result is added.
