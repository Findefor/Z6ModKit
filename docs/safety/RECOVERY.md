# Recovery boundaries — Nikon Z6 II

Reviewed 15 December 2026 on Z6ModKit base `d06810a`. Nikon Z6 II C1.70
is the target; C1.62 is a confirmation/regression build only. This is an L0
evidence review, not a recovery procedure. No hardware run took place.
Source tags follow [CONTRIBUTING](../../CONTRIBUTING.md#label-the-evidence).

## Four outcomes, four different acceptance tests

| Outcome | What would count | Evidence and limit |
| --- | --- | --- |
| Reset or restore **user settings** | Compare each in-scope menu value before and after against defaults or a recorded profile, including documented exceptions. | `static`: Nikon's [Reset All Settings](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_37.html) excludes language and time zone/date; it clears user entries such as copyright, and [Troubleshooting](https://onlinemanual.nikonimglib.com/z7II_z6II/en/14_troubleshooting_01.html) also names wireless profiles. [Save/Load Menu Settings](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_36.html) documents a limited same-model card export, not a device backup: e.g. custom Picture Controls export as Auto, and actual date/time and timecode origin are not exported. A default reset is not restoration to the user's prior state. |
| Return to **stock firmware** | Establish an applicable supported path, the installed target revision, and required components; verify normal operation, separately from settings and calibration. | `static`: Nikon's [C1.70 release and Product Description](https://downloadcenter.nikonimglib.com/en/download/fw/560.html), released 3 June 2025, lists source builds C1.00–1.62; normal update needs a body that boots and opens the setup menu. Nikon also lists a supported update through [SnapBridge firmware information](https://onlinemanual.nikonimglib.com/z7II_z6II/en/17_changes_made_via_firmware_updates_01.html). Neither source documents same-version reinstallation on C1.70, downgrade, reinstall from modified firmware, or rescue of an unbootable body. Stock file possession cannot prove any of those routes. |
| Restore **operability** after a stated fault | Record the original fault and accessible interfaces, then independently check boot, menu, still, movie, readback and any subsystem implicated by the fault. Repeated operation must distinguish recovery from a transient apparent success. | `static`: Nikon's [Problems and Solutions → Battery/Display](https://onlinemanual.nikonimglib.com/z7II_z6II/en/14_troubleshooting_02.html) documents escalation from waiting to normal shutdown and then a power cycle for an unresponsive stock camera, with loss of in-progress capture possible. It does not specify a reboot of all domains or an updater/persistent-state fault. `unverified`: no independently reproduced Z6 II C1.70 recovery from an experimental hang, damaged boot/configuration state or interrupted firmware update was found. |
| Restore **the original specimen's state** | Inventory identity, calibration, configuration, firmware and external data; verify the retained/restored subset and declare exclusions. Recheck image, focus and VR behavior if implicated; equivalence is not a boot or a version string. | `unverified`: no complete per-body map, lossless export or independent restore validation for Z6 II C1.70. Return to operation, stock version display, same-model settings export, board replacement and recovery on another camera do not establish this outcome. |

Scope of the Nikon documentation is the joint Z 7II/Z 6II English Online
Manual, read with the [C1.70 supplement](https://onlinemanual.nikonimglib.com/z7II_z6II/en/17_changes_made_via_firmware_updates_06.html)
and the model-specific release above. These are documented behavior, not
project-performed hardware verification.

## Persistence and reset domains

| Domain | Established and scope | Counterexample/control or missing observation |
| --- | --- | --- |
| Clock, accessible persistent settings | `static`: the [clock has a separate rechargeable battery](https://onlinemanual.nikonimglib.com/z7II_z6II/en/03_first_step_06.html), independent of the installed main battery for retention. C1.70 specifically documents opt-in retention of PZ zoom position at OFF and restoration at ON with a compatible lens. Nikon's [user settings](https://onlinemanual.nikonimglib.com/z7II_z6II/en/06_shooting_controls_01.html) and menu save/load cover different subsets. | Compare like-for-like conditions when interpreting a retained setting. A clock or zoom value surviving OFF is a counterexample to “OFF resets everything,” but does not locate the value or establish rail coverage. |
| Master service flags, pending callback and EX RAM | `static, emulated`, C1.70 only in the [service transition](../RESEARCH.md#entry-exit-and-response-loss-behavior) and [EX receiver](../RESEARCH.md#ex-receiver) prior evidence: startup initializers reset known RAM state; EX entry copies changed flash slices into RAM and may notify dependent regions. EX reply loss does not roll back the copy; a repeated isolated entry with identical bytes does not re-notify. | Existing injected failed lower transitions give outer/nested success and cleared master flags. Session-close reuses the same cleanup; it is not independent. A timely reply, flag clear, or fresh modeled RAM cannot prove a physical restart reached all relevant initializers. |
| Peripheral I²C/SPI/TIM and rail state | `static, emulated, inferred`, C1.70: [power limits and TI rules](../RESEARCH.md#what-power-removal-does-and-does-not-establish); [BQ25882 candidate](../BOARD_MAP.md) fits some register evidence but is not board-identified. For that family, genuine POR requires loss of sustaining bias, not merely OFF or loss of one of BAT/VBUS. STM32 system, power and backup-domain resets differ; TIM2 writes show a local state change, not a whole-body reset. | Part ID, reset/rail routing, discharge behavior, SPI2 target identity and whether interrupted SPI transactions affect NVM are unknown. Nikon [USB Power Delivery](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_33.html) explicitly allows power in some switch-OFF states. A conflicting package mark, rail map, or reset specification falsifies the corresponding inference; time spent OFF is not a rail measurement. |
| Persistent or backed configuration, firmware and boot state | `static, emulated`, C1.70: [configuration read and commit](../RESEARCH.md#service-dispatcher-and-memoryconfiguration-reads) establishes a masked, bounded-read model plus a separate commit dispatch, not physical storage/update mechanics. Package default sectors are not a unit's calibration. `hardware-reported`: [NikonUnlock PR #1](https://github.com/summershrimp/NikonUnlock/pull/1), head `68e07f1640f796b72c40edee2ac52310d260fc8f`, reports external RAW authorization persisting after normal OFF/ON on one C1.70 body, with the unmasked portion of a configuration read unchanged. | Persistence of authorization is not proof of where or how that value is stored, behavior across main-battery removal, safe reversal or failure recovery. Same readback with a separately queried change in authorization defeats “matching masked data means no persistent change.” It is not a recorder capture or internal N-Log result. |
| Removable media | `static`: the Nikon [card handling](https://onlinemanual.nikonimglib.com/z7II_z6II/en/03_first_step_04.html) and [troubleshooting](https://onlinemanual.nikonimglib.com/z7II_z6II/en/14_troubleshooting_02.html) instructions distinguish active writes from already recorded data. `emulated`, C1.70 with C1.62 verification: [movie-file controls](../experiments/avc-stop-pending.md#movie-file-backend) can produce an invalid MOV with a success STOP and host close. | A known-good, fully decoded closed file is the positive control. Interrupted current clip, uncommitted metadata and card-level behavior are separate from damage to the body. The replay uses host files, not hardware media; do not generalize its bytes or fault rates. |

### Individual data and what a future recovery assessment needs

* Distinguish **manufacturer- or specimen-specific identity** (private
  asset/serial association, board and sensor provenance, any stored hardware
  IDs), **owner-specific state** (personal settings, pairings, clock,
  custom profiles, AF tuning), and **candidate factory adjustment data**
  (sensor/defect, image calibration, VR/IBIS, manufacturing or service
  records). Nikon documents [AF fine-tuning](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_13.html)
  stored per lens type with lens identifiers, and [pixel mapping](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_18.html)
  as sensor optimization. Neither documents storage locations, export or
  byte-for-byte reconstruction. The [Z7 IBIS report](../experiments/open-gate-transfer.md#ibis-candidate-not-an-imu-stream)
  is a different body and firmware: not evidence of a particular Z6 II
  calibration record or layout. Unknown fields must stay unknown.
* To assess recoverability, record the exact starting build and board
  revision if known, reachable interfaces at each boot stage, media and
  power topology, known reset domains, expected mutation set, layout and
  compatibility of affected regions, affected specimen-specific data, and
  an independently validated replacement/restore path. A documented service
  re-calibration and a reproducible functional test can support restoration
  of operation; neither supplies missing original bytes. Preserve private
  source materials locally and share only sanitized outcomes.
* The strongest confirmation would identify a specific durable transition and
  verify both its pre-state and restoration following a defined failure;
  include ordinary clean boot as a control and an independent path whose
  availability does not depend on the component under test. Missing,
  inaccessible, noncomparable or masked data is not a passing restore check.

## Hang, service escalation and transfer limits

File-only or card-capacity/access errors are not evidence of a boot fault.
The stock camera can terminate recording on media/thermal errors; consult
Nikon's [alert table](https://onlinemanual.nikonimglib.com/z7II_z6II/en/14_troubleshooting_03.html)
for the exact error. A model IPC timeout, stale reply or missed callback
can instead leave a component busy or work pending; none gives a physical
recovery time. Wait for normal in-flight work to finish; do not induce a
shutdown or disconnect power during writes, firmware updates, or sensor
adjustment to test the troubleshooting recommendation.

A recurring camera malfunction alert, failed normal startup/power controls,
inaccessible update menu after an update failure, or suspected board/sensor,
actuator or calibration damage belongs in Nikon-authorized diagnosis. This
is a triage boundary, not a claim that every symptom requires a board
replacement or that Nikon guarantees recovery. The [U.S. Nikon Self Service
Repair catalog](https://ssr.downloadcenter.nikonimglib.com/en_US/) did not
list Z 6II/Z 7II in its [product list](https://ssr.downloadcenter.nikonimglib.com/en_US/1/product_data.xml)
checked on 15 December 2026 (SHA-256
`0865c1c7ee419a3fe862194a9553cb485558efa722d71710a2586791c3b56b93`;
Z 6III and Z 30 present as positive controls). This is one public regional
catalog, not a negative claim about internal or other regional service.

See [external evidence](EXTERNAL_EVIDENCE.md) for Z5/Z30 distinctions. A
Z5 rescue report can demonstrate one recovery endpoint under its recorded
conditions, not original-state equivalence or availability on Z6 II. A Z30
separate recovery environment is a design precedent, not a Z6 II maintenance
path. An independent Z6 II foothold, component reset dependencies, and
exact preserved/lost state remain hypotheses. The prior [Z6 II QEMU reset
boundary](../RESEARCH.md#service-and-firmware-references) models MCU-local
reset; it is not an independent hardware recovery report.

**Next L0 question:** Can board-revision-matched public sources and the
existing C1.70 reset/cleanup call graph identify the SPI2 target and distinguish
reachable volatile cleanup from durable save dispatch? Record the first
unresolved writer/rail and add an offline negative control before asking
whether a separately authorized hardware check could distinguish them.
