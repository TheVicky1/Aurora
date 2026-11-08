# Coordinate and time conventions

| Item | Required convention | Guardrail |
|---|---|---|
| Lunar site | planetocentric latitude, positive-east longitude, degrees | API rejects latitude outside [-90, 90] and longitude outside [-180, 180]. |
| Body-fixed frame | `MOON_ME`, version tied to loaded SPICE frame kernel | Do not mix with `IAU_MOON` without an explicit transform/version record. |
| Local frame | East-North-Up at observer position | Define East/North numerically from the chosen body model and test poles. |
| Terrain | source CRS retained; explicit transformation to body-fixed/local ENU | Never assume a GeoTIFF CRS. |
| Time input | ISO 8601 UTC (`Z` or `+00:00`) | Naive and non-UTC offsets are rejected at the API boundary. A client converts selected local/IANA time to UTC before submission. |
| Computation epoch | UTC input recorded; convert to SPICE ET only inside adapter | Store the UTC instant, selected display timezone, and conversion/kernel context separately. |
| Angles | degrees in request/response, radians only within documented calculations | Label every serialized field. |
| Length | metres internally; ephemeris distance explicitly kilometres in `CelestialPosition` | No implicit conversion. |

Kernel-pool state must be explicit and scoped. A simulation records the kernel manifest checksums and frame/kernel versions that generated it.

## D1-02 Kernel/Time Bridge — software boundary only

The [v1.0 contract](https://github.com/TheVicky1/Aurora/issues/18) and
[Vicky's software-only approval](https://github.com/TheVicky1/Aurora/issues/18#issuecomment-6719733795)
define the internal `simulator.ephemeris` package. This is separate from the
historical D1-02 terrain pre-acquisition review. It does not change public models
or enable simulation. `utc_to_et(value: datetime, *, session: SpiceTimeSession)`
rejects naive/invalid timestamps, normalizes offsets to UTC with microseconds, and
consumes the session on every attempt. ET's declared unit is **TDB seconds past
J2000**, with negative values valid. Python datetime cannot represent second 60.

**Scientific execution is unavailable.** The current production backend only
queries binding/toolkit identity and empty kernel inventory. It contains no
kernel loader, snapshot creator, time conversion, acquisition mechanism, backend
selection option or environment override to enable one. It cannot return a
successful conversion. Lifecycle success tests use an internal safe double whose
arbitrary numeric tokens are explicitly not independent ET references.

### Strict records and independent trust

All records are frozen, reject unknown fields/coercions/duplicate JSON keys and
nonfinite values, and use lowercase 64-character SHA-256 values. Identifiers use
`[A-Za-z0-9][A-Za-z0-9._-]{0,127}`; versions are 1–64 printable ASCII characters;
references are 1–2,048 characters. Manifest and approval input is limited to
65,536 original UTF-8 bytes before parsing; hashing is over those original bytes.

- Manifest v1: `schema_version`, `manifest_id`, `manifest_version`,
  `intended_use="utc_to_et"`, explicit `runtime` and exactly one `kernels` entry.
- Runtime: explicit `binding="spiceypy"`, `binding_version="8.3.0"`, and exact
  `toolkit_version`. The expected toolkit identity is compared with actual runtime
  output, not inferred from the binding version.
- Kernel: `kernel_id`, `kernel_version`, `role="LSK"`, `relative_path`, `sha256`,
  `load_order=0`, HTTPS `source_url`, `custody_reference`, `approval_reference`.
  Other roles/meta-kernels/transitive loads are unsupported.
- Separate approval v1: `record_id`, GitHub `authority`, `approval_source`,
  `approved_at_utc`, `valid_from_utc`, `valid_until_utc`, `status`, revocation
  timestamp/reference, exact manifest identity/version/byte hash, kernel
  identity/version/hash/source/custody, intended use, and runtime context.
- Operator trust configuration supplies an absolute `record_path`, pinned
  `record_sha256`, `TheVicky1` / account `224829651`, evidence-verification UTC and
  trust expiry. Manifest metadata cannot supply this configuration. Trust lasts
  at most 24 hours; record/config validity uses current UTC, not conversion epoch.
  Validity intervals are half-open; revoked records always fail.

Verification checks fresh operator trust, safely reads and hashes approval bytes,
validates authority/revocation/validity, then binds manifest bytes and all kernel,
purpose and runtime metadata. This produces matched **declarations**, not verified
kernel bytes or scientific approval. The structural `verify_local_identity`
helper separately checks bounded file bytes/hash/header, without loading them;
the production worker does not call it while custody is deferred. Tests use
temporary harmless structure bytes, never a usable LSK or copied scientific data.

Descriptor-relative POSIX file opens reject symlink components, lexical traversal,
absolute kernel paths, FIFOs/devices/directories and oversized files. Nonblocking
open avoids waiting on a replaced FIFO. Kernel structure inspection is capped at
1,048,576 bytes. The current secure filesystem/worker implementation is POSIX-only
and requires descriptor-relative opens and no-follow/nonblocking primitives.
Windows and other unsupported hosts deliberately fail closed with
`KernelTimeError("runtime_unavailable")` before operational path interpretation,
filesystem access, kernel inspection or worker startup. There is no weaker
filesystem fallback. A secure Windows operational implementation is deferred to
separate design and review.

Pure model/JSON parsing, approval-byte binding, UTC normalization and protocol
serialization remain platform-independent. Core CI runs the locked Python quality
checks on Ubuntu and Windows. Ubuntu exercises the POSIX boundary; Windows checks
the controlled unavailable boundary and applicable pure validations. Only tests
requiring POSIX filesystem or worker-pipe primitives are platform-skipped.
This platform boundary does not authorize kernel custody, real kernel loading,
production UTC-to-ET conversion or independent scientific reference execution.
D1-02 scientific acceptance and authorization for D2-01 remain blocked.

An operator-reviewed digest/path pins a record but does not prove GitHub authorship
cryptographically, resist a privileged local attacker or detect remote revocation
instantly. No online approval fetch occurs. Actual custody/authority verification,
validity dates and real private snapshot use still need evidence-based review.
[Issue #19's later software authorization](https://github.com/TheVicky1/Aurora/issues/19#issuecomment-6724003390)
permits the dormant implementation described below, while real payload use remains gated.
No real approval records or private configuration are committed.

### Single-use worker lifecycle and protocol

The parent uses the current Python executable in isolated mode, a fixed module
entry point/source root and private stdin/stdout pipes; requests cannot supply a
command or backend. Untrusted Python path settings/current-directory imports are
excluded. The session admits one attempt atomically, including concurrent callers.

| Phase | Absolute monotonic deadline |
|---|---:|
| Startup through ready | 10 seconds |
| Conversion through cleanup/result | 10 seconds |
| Shutdown acknowledgement and exit | 2 seconds |
| Termination grace before force-kill | 1 second |
| Final force-kill reap | 1 second |

Pipe reads/writes retain each phase's original deadline despite partial progress.
Process creation is performed by Python/OS subprocess facilities; an OS-level
process-creation stall cannot itself be preempted by pipe deadlines. No successful
result is released unless the complete lifecycle finishes within its checks.

Each message is a four-byte unsigned big-endian length plus 1–65,536 bytes of
strict UTF-8 JSON. All messages require `protocol_version=1`, canonical lowercase
UUID `session_id` and fresh per-request `request_id`; responses must correlate both
IDs and phase. Unknown fields, replay, malformed frames, unsolicited/trailing
output and oversized payloads fail. Stdout carries frames only; stderr is
discarded, and caller errors never include raw backend text or private paths.

| Message | Additional fields |
|---|---|
| initialize | absolute `manifest_path`, `kernel_root`, `trusted_approval` |
| ready | binding/version/toolkit identity, `initial_kernel_count=0` |
| convert | `utc_datetime` exactly `YYYY-MM-DDTHH:MM:SS.ffffffZ` |
| converted | matching UTC, finite `et_seconds`, provenance, `cleanup_verified=true` |
| shutdown | none |
| stopped | `kernel_count=0`, `snapshot_removed=true` |
| error | stable code and sanitized message of at most 512 characters |

State order is initialize → ready → one convert → converted → shutdown → stopped
→ clean exit/EOF. The double-driven state machine checks initially empty inventory,
exactly one `(snapshot, TEXT, empty source)` entry before/after conversion, then
empty inventory and snapshot removal. Cleanup also covers partial load failures.
Any contamination/cleanup failure rejects output. The parent withholds provisional
results until shutdown acknowledgement, zero exit status and EOF without extra
output; it checks UTC and all provenance against independently matched metadata.
Every failure closes channels, terminates/escalates as necessary and reaps the
owned process. Failed sessions are never reused. Failed containment overrides a
provisional result or earlier error.

The internal result carries original input offset, normalized UTC, TDB/J2000
labels and manifest/kernel/approval identities and hashes, approval source and
verification time, actual binding/toolkit identity, and
`scientific_validation_status="not_established_by_this_conversion"`. Even a future
executed conversion cannot establish scientific acceptance merely by producing
this record. No result currently comes from the production backend.

`KernelTimeError` codes cover invalid input, missing/malformed/unsupported manifest,
unsafe path, missing kernel, integrity mismatch, missing/invalid/expired/revoked
approval, unavailable/mismatched runtime, load failure, pool contamination,
cleanup/conversion failure, nonfinite result, worker timeout/crash/protocol/
termination failure, consumed session and unavailable scientific evidence. These
are internal errors; the public API remains unchanged and unavailable.

### D1-02 operational preparation — metadata only

[Vicky's #19 preparation approval](https://github.com/TheVicky1/Aurora/issues/19#issuecomment-6720962567)
permits `simulator.ephemeris.preparation`, not actual kernel use. The entry point is
`assess_preparation(*, now, configuration_bytes=None, manifest_bytes=None,
approval_bytes=None, trusted_approval=None) -> PreparationReport`. Callers supply
record bytes and independently pinned trust explicitly. No path is opened, no
URL is fetched, no kernel is inspected/copied/snapshotted/loaded, no runtime is
queried and no worker is started. There is no operational enablement flag.

The new internal v1 records reuse the existing strict/frozen schemas:

| Record | Fields and meaning |
|---|---|
| `PreparationConfiguration` | `schema_version=1`, `configuration_id`, explicit `manifest_path`, `kernel_root`, nullable `custody`. Paths use the accepted POSIX lexical contract only: this does not verify their existence, access controls, containment, or exclusion from Git. |
| `CustodyDeclaration` | `schema_version=1`, opaque `record_id` matching the kernel's `custody_reference`, existing `manifest`/`kernel` identity models, `runtime`, `intended_use="utc_to_et"`, `approval_record_id`, configurable `custodian`/`independent_verifier` identifiers, `lawful_copy_reference`, `custody_chain_reference`, `verification_reference`, opaque `private_storage_reference`. |
| `MatchedRecordSummary` | `schema_version=1`, matched `manifest` identity, `approval_record_id`, actual supplied approval-byte `approval_record_sha256`, declared `runtime_requirement`. No private paths or custody contents. |
| `PreparationReport` | `schema_version=1`, UTC `assessed_at_utc`, `platform_supported`, original valid `configuration_sha256` or null, nullable `matched_records`, `custody_declaration_matched`, sorted unique `blockers`, and the fixed unavailable/not-verified statuses below. |

All three supplied byte records are bounded to 65,536 bytes. Configuration rejects
duplicate keys, nonfinite/recursive JSON, unknown fields, unsupported versions,
coercion and unsafe lexical paths. Assessment time must be aware; invalid time
raises sanitized `KernelTimeError("invalid_input")`. Missing/invalid configuration
produces `configuration_missing`/`configuration_invalid`; unsupported configuration
schema uses `configuration_schema_unsupported`. Missing or invalid record/trust
bytes retain the accepted
`manifest_missing`, `manifest_invalid`, `approval_missing`, `approval_invalid`,
`approval_expired`, `approval_revoked`, `integrity_mismatch` and schema diagnostics.
The supplied trust model is copied and revalidated before use, with serialization/
caller-timezone exceptions contained as `approval_invalid`, including the
existing fixed repository approval-authority policy and half-open freshness limit.

The existing pure byte verifier binds approval and manifest identity, original-byte
hashes, source/custody references, purpose and runtime declarations. The custody
declaration must match every repeated identity, the approval-record ID and kernel
custody reference. Its absence/mismatch is explicit as
`custody_declaration_missing`/`custody_declaration_mismatch`. Role identifiers must
differ case-insensitively; different labels do not prove independent people.
Reference contents are not verified or fetched. Declared paths, hashes, lawful
custody, source compatibility and runtime compatibility remain review material.

Reports never authorize operation, even when every declaration matches:

- `operation_status="unavailable"` and mandatory `operational_review_required`;
- `kernel_identity_status="not_inspected"`;
- `runtime_identity_status="not_queried"`;
- `scientific_validation_status="not_performed"`.

The configuration digest identifies supplied metadata bytes, not a kernel. Reports
omit configuration paths, custody-role identifiers and evidence-reference contents.
Raw configuration and validation errors may contain private input; callers must
not publish them. The assessment returns stable codes without raw exception text.
Reports reject contradictory identity/platform diagnostics and operational-ready
claims. Inputs remain separately reviewable; matched declarations are not durable
approval, cryptographic authority proof or current remote-revocation evidence.

Preparation is pure and portable on Windows, where operational support remains
false with `runtime_unavailable` in the report. `SpiceTimeSession`/`utc_to_et` retain
their existing non-POSIX error boundary. No runtime/session code is changed.
The candidate `naif0012.tls` and official NAIF source remain proposals, not supplied
or approved inputs. Before any real local use, review must establish actual source/
version, lawful custody, real SHA-256, custodian/verifier, private storage, intended
runtime context and approval/revocation evidence. No scientific limitation closes.

The #20 R1–R7 evidence/harness preparation is a separate PR. This module does not
change reference fixtures, approve tolerances, execute references or permit D2-01.

### D1-02 operational software — dormant backend

[Vicky's next #19 approval](https://github.com/TheVicky1/Aurora/issues/19#issuecomment-6724003390)
permits the internal `operational` loader/snapshot/backend implementation described
in the [operational boundary guide](engineering/D1_02_OPERATIONAL_BOUNDARY.md).
It is exercised through the accepted worker with a native double and temporary
non-kernel bytes only. It reuses the pinned declaration verifier, checks private
filesystem ownership and byte identity, and withholds output after stale approval,
inventory, runtime or cleanup failures. The guide records exact interfaces, secure
storage restrictions, conservative LSK screening and crash-residue limitations.

The production worker remains `_UnavailableBackend`: no registration, enablement
flag, protocol change or real kernel use is added. Earlier statements that no
production snapshot/loader/converter is available remain true; the dormant
implementation is engineering preparation, not activation or scientific evidence.
The metadata-only `preparation` and `reference_evidence` interfaces are unchanged.
Real use, payload snapshots and scientific execution still require explicit
#19/#20 evidence-based review. Windows remains operationally unavailable.

### Reference evidence and downstream gates

`tests/fixtures/time_reference_cases.json` retains pending R1–R7 metadata, not
executable scientific fixtures. The published NAIF R1 expected value is labeled
as such; observed results, approved checksums and tolerances remain null. R2/R4/R5
lack independently reviewed expected values/tolerances. Tests validate this
blocked bookkeeping and controlled errors, without running or skipping scientific
conversions. [Vicky has not frozen even the proposed R1 tolerance](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6719734999).

[Vicky's #20 preparation approval](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6720963128)
permits the internal `reference_evidence` models and metadata-only assessment.
The [reference preparation guide](engineering/D1_02_REFERENCE_VALIDATION_PREPARATION.md)
defines exact fields, proposed R1–R7 matrix, source/tolerance distinctions,
blocked/metadata-failed outcomes and unchanged scientific gates. Proposed tolerances
are separate from the still-null approved tolerance fields. Observations and actual
execution counts remain absent/zero. This preparation does not call the runtime,
depend on #19 preparation types, or authorize scientific execution.

Contract approval, software verification and scientific/team acceptance are three
different gates. D1-02 is not complete. D2-01 cannot start until actual authorized
reference execution and team acceptance; Vicky then requires a **separate small
documentation reconciliation PR** before its implementation branch
([Issue #21 decision](https://github.com/TheVicky1/Aurora/issues/21#issuecomment-6719735638)).
No ENU reconciliation or D2-01/D2-02/D2-03 implementation is folded into D1-02.
