# Stage 4: backup coverage and recovery independence

15 December 2026 · Nikon Z6 II · L0–L1 only · base `c09e8c3`.
**NO-GO unchanged.** A self-consistent copy is not necessarily complete or
from the right body. A separate recovery entry is not necessarily a route
that can restore and verify when the main image is unavailable.

This extends the [restart scope](STATE_PERSISTENCE.md) and
[recovery boundaries](RECOVERY.md), not the earlier
[late replies and cached durability](../experiments/safety-recovery-validation.md#safety-restart),
[orphan stage](../experiments/safety-frame-chain.md#safety-host-lifetime), or
[MOV write cuts](../experiments/hardware-safety-recovery.md#safety-recovery-boundary).
No camera, firmware package, EG execution, board reset, USB/PTP, or service
interaction. C1.70 and C1.62 guest runs: **not run / not applicable** to this
host model. The real Z6 II mechanisms below remain unverified.

## Documented facts, not device observations

| Nikon primary source | Established scope and exclusion |
| --- | --- |
| [Reset All Settings](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_37.html) | A menu reset assigns defaults, except language and time zone/date; owner-entered information such as copyright is reset. It is not a reboot, power cut, or return to the previous settings. This page does not specify affected storage or reset domains. |
| [Save/Load Menu Settings](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_36.html) | An enumerated same-model menu transfer, not a body image. Actual date/time and timecode origin are excluded; custom Picture Controls are represented as Auto. A successful export cannot contain the original values of every setting, much less prove per-body coverage. |
| [Save Focus Position](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_15.html), [Clock](https://onlinemanual.nikonimglib.com/z7II_z6II/en/03_first_step_06.html), [USB Power Delivery](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_33.html) | With the option enabled and a compatible Z AF lens, normal OFF/ON can save and restore focus position; zoom and temperature qualify the observation. The clock has a separate supply. With a battery installed and enabled USB power delivery, an active Bluetooth upload or card access can keep operations externally powered even at switch OFF. None of these observations tells which other rails reset. |
| [AF Fine-Tuning Options](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_13.html), [Pixel Mapping](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_18.html) | Nikon documents lens-specific saved adjustments and a sensor optimization function, not an inventory, byte export, or exact restoration of factory adjustments. User tuning is not a substitute for factory data; Nikon explicitly excludes power interruption during pixel mapping. |
| [Problems and Solutions → Battery/Display](https://onlinemanual.nikonimglib.com/z7II_z6II/en/14_troubleshooting_02.html), [Power Cautions](https://onlinemanual.nikonimglib.com/z7II_z6II/en/15_technical_notes_07.html) | Ordinary troubleshooting for an unresponsive camera distinguishes in-progress work from completed recordings. Do not extend its statement about completed recordings to in-flight metadata, interrupted updates, persistent body state, or reset-domain coverage. |
| [Z 6II C1.70 Product Description / Updating](https://downloadcenter.nikonimglib.com/en/download/fw/560.html) | The documented updater lists source versions C1.00–1.62 and requires the working setup menu. Nikon names authorized service for updates. This does not document same-version C1.70 reinstallation, downgrade, unbootable rescue, or a full per-unit restore. Lack of public documentation does not rule out an internal service capability. |

Evidence tag: `static` for the cited document statements. Prior project
[power/rail](../RESEARCH.md#what-power-removal-does-and-does-not-establish)
and [masked-read](../RESEARCH.md#service-dispatcher-and-memoryconfiguration-reads)
findings are narrower than a board or storage map. The
[pinned external assessment](Z6II_EXTERNAL_VALIDATION.md#six-independent-recovery-questions)
also separates a release-specific working menu, an emulator without the
cited updater/NOR path, and the reported Z5 recovery. Its cited Z6 II claim
has no public matched evidence for an independent route; none of those
records supplies the missing specimen or domain coverage here.

## Discriminating controls (synthetic only)

[Runner](../../scripts/check_safety_recovery_scope.py) ·
[Tests](../../tests/test_safety_recovery_scope.py). No external input. The
fixture oracle knows four required regions: program, settings, identity,
and adjustment. Their bytes and separate specimen binding are invented;
the region names do not assert storage locations. The copy producer's
SHA-256 manifest is separate from this oracle. The route model treats
entry, restoration and independent verification as ordered dependency
checks, not a recovery implementation. Dependencies are supplied, not
discovered; `reachable` means the declared checks all ran through in the
model, **not** that any bytes were written or a device recovered.

| Prediction / controls | Observed falsifier or limit |
| --- | --- |
| An exact same-specimen copy should match; a settings-only copy can have a valid producer manifest. | Full copy matched. Settings-only passed its own manifest but missed program, identity and adjustment. With no independent inventory, even a matching manifest was **unverified**. |
| Integrity, completeness, equivalence and provenance can fail separately. | A prefix containing program and settings after interruption failed the declared full manifest and lacked identity/adjustment. Changing adjustment to same-length bytes failed the original manifest. Rehashing the changed copy passed its own manifest but still failed independent equivalence. A wrong specimen with identical bytes still failed binding. |
| With the main image present, a dependent route and an independent route can look the same. | Both reached all three stages intact. With main unavailable, the route that needs it still passed entry but stopped at restoration; a route that needs it only for verification stopped there instead. The independent fixture route remained reachable. |
| Independence is relative to the named failure and known prerequisites. | Denying the shared supply blocked even the main-independent route at entry. An unresolved writer remained **unverified**, not a pass or established dependency failure. |

**Outcome:** refuted in the supplied counterexamples: manifest agreement
implies completeness, a separate entry implies end-to-end independence,
and normal reachability demonstrates recovery with MAIN unavailable.
The positive controls would fail on a rejected exact fixture, or if
withholding a required component left its dependent stage reachable. These are host observations, not the repository's
`emulated` tag (no original code executed). Target independence and exact
restorability remain `unverified`.

## Can a complete, correctly bound comparison still give false assurance?

**Yes, if its read path retains the desired data.** The new `reset_views`
control reuses the 32 acknowledged [Stage 2 durability outcomes](../experiments/safety-recovery-validation.md#safety-restart):
16 subsets of a four-byte change × intact/disturbed adjacent witness.
Use `WXYZ` as the desired settings and `unit` as a synthetic adjustment
witness; program and identity are held constant. Pin the **target**
manifest and body independently of the observer. Each of four possible
fresh-reader views is checked on all 32 distinct media with the same
`compare_backup` oracle. A matched comparison is a false assurance about
durability if the separately reopened bytes disagree.

| Volatile view retained by another component at local re-entry | Matched / 32 | Of those, not exact on independent reopen |
| --- | ---: | ---: |
| Neither (the volatile-loss control) | 1 | 0 |
| Settings only | 16 | 15 |
| Adjustment only | 2 | 1 |
| Both | 32 | 31 |

The last byte of the adjacent witness alone distinguishes the two
full-settings outcomes. Hiding just that byte's region turns the disturbed
case into a match. The one truly exact state passes in every view. This
refutes the *sufficiency of the observation*, not the hash function.
A mismatching medium accepted with neither view retained, or a rejected
exact case, would invalidate this control.

`durability` samples the cached value **before** dropping the cache.
Carrying either region of that view across a local re-entry is an explicit
L1 assumption, **not** a traced Session, software reset, power switch or
rail event. No flash geometry, calibration location, timing or failure
probability is inferred. A software reset that drops both views is
indistinguishable from the volatile-loss control here. Conversely,
retaining either region can conceal a fault. A useful offline witness
must therefore identify the reader's data source **and** the reset
domain, not merely a new process or a success code.

## What could resolve the remaining unknowns?

Each possible result below must be tied to the exact target build, board
revision where relevant, and a stated boundary. These are criteria for
reviewing existing offline evidence, not instructions for device testing.

| Unknown | Offline question and a checkable result | What offline work here cannot establish |
| --- | --- | --- |
| What survives a specific software restart? | **Partly.** A bounded per-build static trace could name the reset entry, initialized ranges, surviving backing and all readers/writers for a stated field. A model could distinguish the first **new** operation from retained work using a deliberately different old payload and a clean control. A reachable uncleared writer or accepted old payload defeats a clearance claim. | The target guest-wide reset route, actual retained hardware queues and physical timing. Recreating a guest or returning to the UI supplies neither. |
| Which software restart differs from a physical loss of power? | **Partly.** Compare reset source, board-matched rail/reset documentation and named part POR conditions, plus alternate supplies and any always-on domains. An evidenced retained domain after one input disappears disproves equivalence to total power loss. An unidentified SPI2 target or unresolved supply leaves that row open. | Discharge, actual POR arrival, retention or recovery following abrupt loss on a particular body. No dwell-time inference from switch OFF. |
| Which owner, identity or calibration data survive? | **Partly, given evidence.** Bound candidate persistent writer/read paths from exact-build bytes; require a board/specimen-matched schema and independently attributable comparable before/after outcomes for each affected data class. A defaulted owner field, missing identity association/adjustment, or changed calibration witness with a normal boot disproves original-state equivalence. | Current exact per-unit schema or preservation of unreadable areas. Do not infer identity or factory calibration from menu export, a working sensor, or stock defaults. Functional recalibration and preservation of original bytes are different outcomes. |
| Does a particular copy cover its intended scope? | **Yes, for a known closed inventory and provenance.** Require coverage and lengths per region/version, byte equality or independently pinned digest, affected-region exclusions, and body binding. A missing, masked, wrong-body, or self-rehashed changed region must not pass. | Completeness of an actual whole-body copy absent an authoritative inventory. A verified copy still does not establish a viable restore writer or observed post-restore state. |
| What recovery is documented? | **Yes, for the named public sources.** Record exact prerequisites and known exclusions for reset, menu import, stock update and support. A document requiring the setup menu fails that route's applicability when the menu is unavailable. A precise Nikon target/conditions reference would change the documented scope. | Whether undocumented service options exist and whether any path succeeds after a specified fault. |
| Does the path work without MAIN? | **Partly.** A build-specific closed dependency trace could resolve entry, writer, and independent verification, including shared boot, storage, rails and any required part of MAIN. A mandatory call into the failed component refutes independence for that fault. Independently attributable matched evidence from an existing target case, with MAIN unavailable and an independent post-state, would be stronger than reachability. | Demonstrated repeatable device recovery or limits after failure of common prerequisites. Working-menu update, a different camera, and an isolated separate entry are not substitutes. |

**Next L0 discriminator:** obtain a board-revision-matched reset/storage
description or a versioned recovery source that resolves the first
unresolved writer/observer dependency. Without it, leave both target
questions open. Do not induce a physical fault or attempt a repair.

## Reproduction

From the repository root with the existing analysis Python:

```sh
python3 scripts/check_safety_recovery_scope.py --trace | shasum -a 256
python3 -m unittest discover -s tests -p test_safety_recovery_scope.py
```

**PASS**: two byte-identical trace runs, SHA-256
`4771d7cab4bbb4628d9a1e37fddb6a943ed971f041ed46b398b17ad8dc1b2b89`;
six tests passed (7 copies, 7 route cases and 128 reader comparisons).
An unsupported CLI option and optimized execution
(which would disable assertions) both reject with exit 2. C1.70/C1.62:
no EG run or module hash claimed.
