# D1-02 operational software boundary — dormant implementation

[Vicky's #19 operational follow-up approval](https://github.com/TheVicky1/Aurora/issues/19#issuecomment-6724003390)
permits engineering implementation of the secure loader/snapshot lifecycle and
isolated-worker/backend integration. It does **not** authorize actual kernel
acquisition, storage, loading, payload snapshots or scientific conversions.

Baseline: accepted `main` at `1c5011162b31128da9a797449f6d8c1ea84cf883`, including
software boundary #26, custody preparation #28 and reference preparation #29.
No scientific limitation is closed. This implementation requires focused PR review.

## Exact implementation and activation boundary

`simulator.ephemeris.operational` adds two private implementation components:

- `_PrivateSnapshot(parent: Path)`: descriptor-owned snapshot lifecycle with
  `create(data, expected)`, `verify()`, `cleanup()` and `removed()`.
- `_SpiceBackend(native, *, manifest_path: Path, snapshot_parent: Path)`: implements
  the accepted worker `Backend` methods `identity`, `inventory`, `load`, `convert`,
  `cleanup` and `snapshot_removed`. The fixed manifest path and scratch parent are
  operator configuration, never conversion inputs or values read from a manifest.

Construction performs no filesystem/native operation. No runtime is imported by
this module. The native object must belong exclusively to a dedicated single-use
worker; application-process SPICE pools are not supported. The implementation is
tested through the existing `_serve` state machine and actual isolated subprocess
pipes, using only a native double and temporary **non-kernel** bytes.

**Production activation remains absent.** `worker_main` still constructs
`_UnavailableBackend`. `SpiceTimeSession` and `utc_to_et` retain the accepted
unavailable behavior. There is no backend registration, public factory, environment
switch, automatic download, new endpoint or wire-protocol field. Supplying matching
metadata cannot activate the dormant module. A future reviewed startup integration
must bind explicit operator storage/configuration after actual #19 custody/use and
#20 execution permissions are established. Private Python classes are code seams,
not a security sandbox against an operator who can replace application code.

This module reuses the accepted manifest/approval verifier. It does not turn the
metadata-only `PreparationReport` or a `CustodyDeclaration` into operational
authorization. Real-world authority, custody and lawful use require independent
review; the program's pin establishes exact reviewed record bytes only.

## Loading sequence

1. Reject unsupported platforms before POSIX primitives, file access or native calls.
2. Consume the backend's sole load attempt, including failed attempts.
3. Revalidate the supplied `VerifiedDeclarations`, rejecting copied/constructed
   model bypasses and serialization warnings. Re-read approval and manifest using
   the fixed operator path and existing secure verifier under the current UTC clock.
4. Require equality with the original declarations, current pinned record digest,
   authority, purpose, identities, validity/revocation and at-most-24-hour trust window.
5. Query binding/toolkit identity and compare it with the exact approved requirement.
6. Require empty KEEPER inventory before claiming exclusive ownership. Foreign
   initial state is never cleared to make the check pass.
7. Validate the source root and safely read the bounded relative `.tls` file using
   the existing descriptor-relative, nonblocking, no-symlink reader.
8. Verify actual SHA-256 and conservative LSK structure before allocating a copy:
   exact `KPL/LSK` first line; ASCII text with tab/CR/LF; maximum 1,048,576 bytes;
   no `KERNELS_TO_LOAD`, `PATH_SYMBOLS` or `PATH_VALUES` token in any case.
9. Create the private snapshot from those exact captured bytes. A later change to
   the original path cannot change the copied/loaded byte identity.
10. Refresh approval, then reopen/check snapshot location, bytes and permissions, and
    delegate only the snapshot path to `furnsh` inside the exclusively owned worker.
11. Require exactly `(snapshot_path, "TEXT", "")`, without additional inventory or
    a meta-kernel source. No transitive kernel is permitted. Before accepting load,
    refresh approval again, recheck runtime identity, and verify snapshot location,
    permissions and bytes. A native-call return alone is not a completed load.

The token restriction deliberately rejects even a harmless comment containing a
reserved token. It is conservative structural screening, not a complete SPICE
parser or scientific LSK validation. Accepting a real input requires review of
that exact input and compatibility; do not weaken the restriction to fit a file
without review. [NAIF documents the transitive-loading keywords in `furnsh`](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/cspice/furnsh_c.html).

## Filesystem ownership and snapshots

Source root and scratch parent must be explicit absolute, symlink-free directories
owned by the current user with no group/other permissions. Scratch storage must be
outside a Git working tree; traversal rejects any ancestor containing `.git`,
including a worktree's `.git` file. Source-root traversal applies the same Git check.
Do not normalize away lexical traversal. Ancestors must be root/current-user-owned
and not group/other writable, except a root-owned sticky directory such as `/tmp`.
The root/current user and operating system remain trusted. ACLs, privileged local
attackers and network filesystems with weaker semantics are not supported claims.

The shared D1-02 record reader explicitly hands ownership to each newly opened
child descriptor before closing the previous directory. Until stream construction
succeeds it also retains ownership of the raw file descriptor. Failed construction,
metadata/read/stream-close errors and final descriptor-close errors cannot return
bytes; remaining owned descriptors are still offered cleanup. Filesystem failures
are translated to sanitized `BoundaryFailure` codes without chained private
diagnostics; existing callers translate these to their accepted domain errors.
Reported close failures are not retried on a potentially reused descriptor number.
Tests inject failures after real test-descriptor closure; an OS that fails to
release a descriptor has not provided a cleanup guarantee, and no success is claimed.

The caller provisions the private scratch parent; there is no implicit working
directory, environment-selected scratch root or permission-widening fallback.
Directories are created exclusively with random `aurora-time-<uuid>` names and
restricted to mode `0700`. `kernel.tls` is created exclusively/no-follow, restricted
to `0600`, fully written with short-write handling and fsynced. Snapshot verification
checks owned directory identity/permissions, regular-file type, owner, mode, single
link, bounded size and SHA-256. Source bytes are never copied into the repository.

### Snapshot namespace containment follow-up

The native loader receives a pathname, whereas byte verification uses owned
directory descriptors. Those must continue to identify the same location. An
engineering reproduction with non-kernel bytes showed that renaming/replacing the
scratch parent could leave the held descriptors valid while the native pathname
resolved to different bytes. Parent privacy was also checked only at creation.

Verification now securely reopens the configured absolute scratch parent, compares
its device/inode with the held parent descriptor, and rechecks current-user
ownership and the absence of group/other permissions. It also requires the named
snapshot directory to be an actual directory matching the held descriptor and
recorded identity, with mode `0700`. These checks run before and after reading the
descriptor-owned file. Existing traversal restrictions, including no symlinks or
Git ancestors, apply again on every reopen.

The final pre-load snapshot check follows approval refresh. After native loading,
approval, runtime, snapshot and inventory checks must pass before the backend
accepts the load. Changed location/identity gives `integrity_mismatch`; unsafe or
unreachable path components/privacy give controlled `path_invalid`. Unexpected
filesystem verification failures are sanitized. Failed loads consume the attempt
and cannot be used for conversion. Existing worker cleanup withholds success.

Cleanup remains anchored to the owned descriptors: it can remove its own snapshot
from a displaced parent without touching a replacement parent's foreign entries.
A replaced snapshot directory itself remains a terminal cleanup failure; there is
no recursive search or deletion of unknown files. Reopened verification descriptors
are closed on success and failure, and reported close failures prevent verification.

These are checks at observable boundaries, not an atomic pathname-to-native-open
guarantee. Arbitrary concurrent changes by the trusted OS user or privileged code
between a check and native access remain outside the stated threat model; changes
made and restored entirely between checks may be undetectable. Private ownership,
trusted fixed worker code and the existing filesystem assumptions remain required.
No broader adversarial-race guarantee or Windows support is claimed.

Cleanup unlinks only the owned filename through its held directory descriptor and
removes only the matching empty directory. It does not recursively sweep unknown
entries or remove replacement directories. Failed removal/descriptor closure
prevents acknowledgement; remaining descriptors are still closed. Successful cleanup
is idempotent. Failed cleanup is terminal: retry cannot fall back to unanchored
paths after descriptors close. Pool-cleanup failure does not suppress snapshot removal.
Snapshot creation consumes its sole attempt even before directory allocation, so a
retry cannot overwrite an open parent descriptor. Backend cleanup also remains
terminal after failure; successful repeated cleanup verifies emptiness without
clearing newly appeared foreign state.
Directory-descriptor ownership is handed to the newly opened child before the
previous descriptor is closed, so a reported close failure still closes the child
and returns a sanitized error rather than leaking it.

## Conversion and containment

Before and after its sole conversion delegation, the backend refreshes current
approval, checks actual runtime identity, verifies snapshot identity, and checks
exact inventory. It accepts only the existing canonical microsecond UTC wire input
and finite float output. Negative output remains valid. ET retains its accepted
meaning: **TDB seconds past J2000**; no fixed-offset/Unix-time substitute is supplied.

The worker calls cleanup before emitting `converted`, verifies empty inventory and
snapshot removal, and requires the accepted shutdown exchange/clean exit. The
parent withholds provisional output until all checks pass. The unchanged lifecycle
timeouts remain startup 10 s, conversion 10 s, shutdown 2 s, terminate grace 1 s and
final reap 1 s, using absolute monotonic deadlines. Errors retain the existing
sanitized taxonomy; no raw backend text or private paths enter protocol reports.

[`kdata` identifies loaded filename/type/source](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/cspice/kdata_c.html).
The pinned binding's normal four-field tuple is required; unexpected found-flag
configuration, count/type changes or extra kernels fail closed. Inventory checks
do not establish that arbitrary native-memory/kernel-variable tampering is absent.
Isolation and fixed trusted code supply that ownership boundary.
[`kclear` clears the exclusively owned worker pool](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/cspice/kclear_c.html);
it is not used to erase foreign initial state.

**Crash-residue limitation:** termination, force-kill or machine failure can interrupt
worker cleanup. No cleanup acknowledgement is claimed on that path. User-only
snapshot residue can remain within the operator's private scratch parent. Before
real use, #19 must approve restricted residue inspection, retention and manual
cleanup. This implementation does not add a parent janitor, broad filesystem scan
or automatic deletion of unknown directories. Tests prove timeout/reaping and the
restrictive residual permissions using non-kernel bytes only.

## Validation and remaining gates

Focused tests cover byte/path/permission/approval/runtime checks, partial writes and
loads, symlinks/FIFOs, transitive declarations, changed records/snapshots, nonfinite
results, contaminated inventories, cleanup failures, single use, actual test-child
pipes/timeouts/reaping and the production gate. Pure construction/error/platform
tests run on Windows; filesystem/process cases have narrow POSIX skips. Windows
operational use remains controlled `runtime_unavailable`.

All results here are software evidence from doubles. No real SPICE kernel is
downloaded, inspected, copied, loaded or converted. No actual scientific execution
or operational compatibility is established. #20 reference models/fixtures and
tolerances are unchanged; no new scientific expectation or frozen threshold exists.

Future operational activation requires actual #19 source/version/hash, lawful
custody, named custodian/verifier, approved private storage and snapshots, trusted
approval/revocation evidence and explicit permitted operations. #20 separately
requires approved independent references, frozen tolerances and real execution.
Only reviewed scientific/team acceptance can complete D1-02. D2-01 remains gated,
including #21's later separate documentation reconciliation. D2-04, public API,
`MOON_ME`, D1-03/04/05, dependencies, CI, frontend and scoring are unchanged.

The [latest #19 disposition](https://github.com/TheVicky1/Aurora/issues/19#issuecomment-6734254171)
retains K-C deferral for every real-kernel operation. The
[latest #20 disposition](https://github.com/TheVicky1/Aurora/issues/20#issuecomment-6734255226)
retains the unapproved scientific choices and execution gate. Software hardening
does not supersede either restriction or satisfy issue closure.

## Software-only custody-governance model

This section records an internal schema design for future evidence. It does not
record a real acquisition, grant an operation, create an approval record, or alter
the current **K-C** deferral.

The records deliberately have different ownership:

| Concern | Existing or focused record | Meaning | Current state |
|---|---|---|---|
| Approved kernel/runtime identity, approval validity and revocation status | `KernelRecord`, `KernelApprovalRecord`, `TrustedApprovalConfiguration` | Reviewed identity and trusted-record lifecycle | No real record exists |
| Event evidence | `CustodyEvidence` | Custodian supply facts and a separately recomputed verifier digest | `pending` |
| Bound custody declaration | `CustodyDeclaration` | Binds reviewed manifest/kernel/runtime identity to event roles and opaque references | Absent under K-C |
| Individual operation decisions | `OperationPermissions` | Six explicit declared states: acquisition/supply, storage, inspection, snapshot, native loading and scientific execution | All `deferred` |
| Operational accountability | `LifecycleAccountability` | Opaque owner/procedure references for revocation, crash-residue inspection and cleanup | Unassigned |

`CustodyEvidence` has one evidence progression, not an authorization state
machine. `pending` can honestly represent no selected roles, selected roles without
an acquisition, or incomplete supplied facts. `supplied` requires complete
custodian-side source, time, size, digest, role, chain and restricted-channel
metadata. `independently_verified` additionally requires a second digest,
verification time and opaque verification reference; both digests must match.
The two role identifiers must be distinct for each event. A PR approval is not a
digest recomputation.

The duplicate-looking digest fields have distinct provenance: the custodian's
observation and the independent verifier's recomputation. They become bound to the
already-existing approved kernel identity only when a `CustodyDeclaration` is
present. They are not competing sources of truth and do not make a hash an
authorization.

`OperationPermissions` is separate on purpose. A permission declaration requires
an opaque authority reference and, when any operation is marked `permitted`,
independently verified event evidence. It is still metadata only: no production
code consumes this record to select a backend, open a path, create a snapshot or
perform a conversion. Snapshot permission additionally requires crash-residue and
cleanup accountability; native loading or scientific execution additionally require
revocation accountability. Existing approval validity/revocation data remain owned
by the approval/trust models rather than copied here.

`PreparationConfiguration.governance` is optional for compatibility with accepted
v1 configuration records. Its absence is represented as `not_declared`; a supplied
governance record exposes only the derived evidence stage in a preparation report.
Every preparation report remains `operation_status="unavailable"`,
`kernel_identity_status="not_inspected"`, `runtime_identity_status="not_queried"`,
and `scientific_validation_status="not_performed"`.

Restricted hashes, actual sources, custody-chain contents, private paths, private
approval records, credentials and payloads are never committed to this repository,
published in CI, or included in public reports. Test values are explicitly
synthetic non-kernel metadata.
