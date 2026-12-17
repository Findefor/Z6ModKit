# Z6 II external validation and recovery evidence

Read-only public-source snapshot, 15 December 2026. Target is Nikon Z6 II C1.70. This review includes local digest and report checks, not an independent hardware run or execution of the four upstream projects. External `hardware-reported` results are attributed to the reporters; running a model or reading a camera file is not independent proof of camera safety, fault tolerance or complete restoration. Related methods are candidates, not code transferred into this project. The upstream projects and dates below may change.

<a id="recovery-delta-17"></a>
## Recovery delta · 17 December 2026

**Decision unchanged.** Nikon's [C1.70 updater](https://downloadcenter.nikonimglib.com/en/download/fw/560.html)
lists C1.00–1.62 sources; [menu save/load](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_36.html)
is a same-model settings transfer. Neither documents restoring an
unbootable C1.70 Z6 II or original body-specific calibration. A responsive
restart is a different observation again.

* **WonderLantern**: [Z5 project, main](https://github.com/WonderLantern/z5-sapp-rescue/tree/e361fcb2feb965f70ed6d2c09362358f70c1e3cd)
  unchanged. The [Z6 II discussion](https://github.com/WonderLantern/z5-sapp-rescue/issues/2)
  still has four comments, last update 15 December. The reported Z5
  result and the Z6 II claim below have not acquired a matched Z6 II
  failure and restoration record.
* **xioi**: [Z6 II C1.70 master](https://github.com/xioi/z6iifw_patch/tree/84043eda4564424a6710afc6b3e1682a0532b112)
  is unchanged since [the 16 December review](../experiments/mipu-y2c-order.md#y2c-external).
  The [new discussion](https://github.com/xioi/z6iifw_patch/issues/2)
  does not add a failure/recovery comparison. The [xtd1145 lab](https://github.com/xtd1145/z6ii-fw-lab/tree/3303c5f3a516065476c6f43a39f78e53dd8eedaa)
  and [iampaulc](https://github.com/iampaulc/nikon-z6ii-firmware-tools)
  default heads cited below have not moved. A public warning is not a
  measured failure either.

This targeted public check cannot rule out private or future evidence.
To revisit NO-GO, require a matched body/build and specified failed
domain, an independent recovery route still available in that state,
before/after verification of affected program, settings and individual
domains, retained-peer/reset coverage and repeatable functional checks.
A successful boot alone misses precisely the [freshness distinction](../experiments/safety-ex-consumer.md#consumer-freshness)
demonstrated offline; those synthetic bytes are not identified as calibration.
No deliberate fault or physical operation is authorized.

## Stage 3 delta

15 December 2026, after `5b8266f`. Read-only default-branch SHA, issue/PR,
release and issue-comment checks against the dated records below. No repeated
analysis of unchanged code or reports. No new public evidence of repeatable
physical Z6 II boot after failure, independent rescue or per-unit restoration
was identified in this scope.

| Watch | Change from stage 2 |
| --- | --- |
| [xioi](https://github.com/xioi/z6iifw_patch) | None at `caa77dd`. Latest release `v0.5.0` (14 December); [#1](https://github.com/xioi/z6iifw_patch/issues/1) remains an orientation report, not a recovery trial. |
| [xtd1145](https://github.com/xtd1145/z6ii-fw-lab) | None at `3303c5f`; no issues/PRs. The existing model results remain model-only. |
| [iampaulc](https://github.com/iampaulc/nikon-z6ii-firmware-tools) | None at `8b1961e`; no new issue, PR or release. |
| [Z5 rescue](https://github.com/WonderLantern/z5-sapp-rescue/issues/2) | None at `e361fcb`. Issue #2 open, same four comments through [7734694241](https://github.com/WonderLantern/z5-sapp-rescue/issues/2#issuecomment-7734694241), 15 December 12:19:53 UTC. No build-matched Z6 II failure → recovery record added. |

The older [watch list](EXTERNAL_EVIDENCE.md) also had no default-head
change for Z30, Z30 SAPP, Z5 QEMU, Z fc patchkit or the Z62 QEMU comparison.
[NikonUnlock PR 1](https://github.com/summershrimp/NikonUnlock/pull/1)
remained open at `68e07f1`, no comments. This is a bounded delta check,
not evidence that private work or a working recovery path cannot exist.

## Project and evidence boundaries

### **Z6ModKit**, local `codex/hardware-safety-recovery` from `ccbe00e17287fa787b70dc7bf660ac77157220ff`

C1.70 primary, C1.62 key confirmation/regression; MIT repository. [Status](STATUS.md), [prior external assessment](EXTERNAL_EVIDENCE.md), and [failure models](FAILURE_SCENARIOS.md) separate original-code emulation from synthetic host tests. None of the four upstream projects was executed. Our guest bench retains its existing pinned peripheral models.

**Limit.** Does not establish camera cold boot, recovery, original per-body state, or internal 10-bit N-Log. No boot-impairing experiment is authorized.

### **xioi** [`master@caa77dd640298dc07d133092fcc047db68e7e192`](https://github.com/xioi/z6iifw_patch/tree/caa77dd640298dc07d133092fcc047db68e7e192), 15 December 11:43 UTC; [README](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/README.en.md); [research notes](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/docs/research-notes.md)

C1.70 target. MIT, with separate notices for incorporated material: see [LICENSE](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/LICENSE) and [host notice](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/z62_extensions/host/LICENSE.z7ii-extensions). Reports distinguish physical tests, QEMU, Unicorn and host conversion, but not every claimed feature has the same test. [v0.5.0](https://github.com/xioi/z6iifw_patch/releases/tag/v0.5.0) is dated 14 December and predates 15 December master changes. [Issue #1](https://github.com/xioi/z6iifw_patch/issues/1) opened/closed 4 December: README and release module hashes differed; [reply](https://github.com/xioi/z6iifw_patch/issues/1#issuecomment-7414402085) says documentation and module were updated. The issue reporter, not an independent test here, describes the specific release asset as working. No open issues or PRs at the snapshot.

**Limit.** Resident modification is not removed merely by disabling a card feature. Advice for a normal menu path is not a demonstrated nonbooting-body rescue. Firmware versions, module SHA, media/configuration and outcomes must match each specific report; upstream head itself is not a universally hardware-tested artifact.

### **xtd1145 lab** [`main@3303c5f3a516065476c6f43a39f78e53dd8eedaa`](https://github.com/xtd1145/z6ii-fw-lab/tree/3303c5f3a516065476c6f43a39f78e53dd8eedaa), 14 November; [README](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/README.md)

Z6 II EG1850; their reported stock soak uses C1.70. QEMU files are described as GPL-2.0-or-later; GitHub reports no repository-wide SPDX license, so do not assume all files are licensed alike. Head records claimed improvements in CPU observation and boot modeling; earlier [soak](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/SOAK.md) reports 100/100 **modeled** starts under specified virtual-time/display thresholds. [Patch matrix](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/PATCH_TESTS.md) reports 18/29 model-only variants passing the selected boot criteria. Historical [QEMU test notes](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/QEMU%E4%BB%BB%E5%8A%A1123_%E6%9C%AC%E8%BD%AE%E4%BA%A4%E4%BB%98.md) correct a false attribution of a changed FAT to a capture: three controls showed no card write. No issues or PRs returned at snapshot.

**Limit.** Reported model passes do not show physical boot. The [NOR/OTP note](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/QEMU%E5%B1%80%E9%99%90%E6%B6%88%E9%99%A4_%E7%AC%AC2%E6%89%B9.md) says external NOR access and updater were not modeled in that scenario. A separate [controller flash note](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/QEMU%E7%AC%AC%E4%BA%8C%E5%9D%97Flash_%E5%86%99%E5%85%A5%E8%B8%AA%E8%BF%B9.md) injects erase/program failure in a controller flash shim but explicitly says backing remains ROM and attempted erase/program do not modify bytes. This distinguishes a modeled error branch from actual persistent-byte recovery. Do not equate older per-document scenarios with a fresh verified run of the current head.

### **iampaulc** [`main@8b1961e775d015b941a4d7cf183f86b3e42d3659`](https://github.com/iampaulc/nikon-z6ii-firmware-tools/tree/8b1961e775d015b941a4d7cf183f86b3e42d3659), 10 December; [README](https://github.com/iampaulc/nikon-z6ii-firmware-tools/blob/8b1961e775d015b941a4d7cf183f86b3e42d3659/README.md#highlights)

C1.70 package; the README describes static container/CRC analysis and 440 Ghidra decompilation functions. [Catalog](https://github.com/iampaulc/open-camera-firmware/blob/b0a891350e3fed1b30a7865aabfb7993d608a5cf/SUPPORTED_CAMERAS.md) marks Z6 II read-only. Single initial commit and no issues/PRs returned at snapshot. GitHub did not identify a repository-wide SPDX license; verify rights for each resource independently before any reuse.

**Limit.** No independent physical boot, persistent-state restoration, write safety, or emergency recovery demonstrated. Checksum/decompilation is not an updater, authenticity, recoverability or complete-function proof. The 440-function coverage must not be presented as complete firmware coverage.

### **WonderLantern Z5 rescue** [`main@e361fcb2feb965f70ed6d2c09362358f70c1e3cd`](https://github.com/WonderLantern/z5-sapp-rescue/blob/e361fcb2feb965f70ed6d2c09362358f70c1e3cd/README.en.md#1-what-was-shown), 4 December

Reported physical recovery is **one Z5 C1.50**, deliberately damaged MAIN under boot/EX-preserved assumptions, with reported before/after NOR comparison. Camera-side code was withdrawn 2 December; 4 December added offline tools. The [MIT license](https://github.com/WonderLantern/z5-sapp-rescue/blob/e361fcb2feb965f70ed6d2c09362358f70c1e3cd/LICENSE) explicitly covers original documentation and offline tools only; see [NOTICE](https://github.com/WonderLantern/z5-sapp-rescue/blob/e361fcb2feb965f70ed6d2c09362358f70c1e3cd/NOTICE.md) and each artifact; no right to proprietary firmware follows. Two open issues, no PRs at snapshot.

**Limit.** Z5 is not Z6 II. [Issue #2](https://github.com/WonderLantern/z5-sapp-rescue/issues/2) has a [14 December claim](https://github.com/WonderLantern/z5-sapp-rescue/issues/2#issuecomment-7705028456) that Z6 II recovery was implemented; [request for evidence](https://github.com/WonderLantern/z5-sapp-rescue/issues/2#issuecomment-7733542550) and [15 December response](https://github.com/WonderLantern/z5-sapp-rescue/issues/2#issuecomment-7734694241) point to an external group rather than providing a public procedure, firmware/version-specific results or independently verified logs. `UNVERIFIED`; neither confirmed nor disproved.

## Six independent recovery questions

| Project / body | Boot stability | Reversibility / disable | Return to stock functionality | Independent emergency recovery | Per-unit preservation | Partial restart |
| --- | --- | --- | --- | --- | --- | --- |
| Z6ModKit C1.70 | Model/synthetic only; host replay conditions in cards | Architecture requirement; not established on camera | Not demonstrated | **UNVERIFIED** | **UNVERIFIED**; backup completeness unknown | Host restart controls and scheduled late events, not physical reset semantics |
| xioi Z6 II C1.70 | `hardware-reported` for specific historical module/conditions, not universal; actual failure cases below | Guide describes conditional feature disable and normal-menu loader removal; neither covers unbootable main | [Issue #1](https://github.com/xioi/z6iifw_patch/issues/1) reports specific module operating without freeze and normal functions, not full original-state equality | **UNVERIFIED**; stock firmware possession and working-menu rollback are not a rescue demonstration | No matched pre/post unit-specific comparison established | Auto-restarts reported after particular faults; one reportedly restarted without module loading, not proof of safe recovery |
| xtd1145 Z6 II C1.70 | Reported 100/100 **QEMU** starts under finite model criteria, no physical stability certification | Stop/discard virtual fixture only, not physical undo | Not demonstrated on camera | Not demonstrated; external NOR/updater absent in cited model; controller flash is ROM-backed | Not demonstrated | Error/retry branch modeled without persistent content mutation |
| iampaulc Z6 II C1.70 | Static/host file analysis only | Not addressed | Not demonstrated | Not demonstrated | Not demonstrated | Not demonstrated |
| Z5 rescue / Z6 II issue | Z5 report for induced MAIN failure only; no verified Z6 II result | Z5 report scoped to boot/EX intact | Z5 reporter says recovered; no comparable verified Z6 II case | Z6 II **UNVERIFIED**; source assertion lacks public validation | Z5 comparison was NOR-specific, two settings blocks changed; no complete cross-domain restoration shown | No documented Z6 II interruption/restart result in issue thread |

**Reversibility needs a separate result.** The [xioi module guide](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/docs/module-usage.en.md#L17)
distinguishes disabling the card feature from removing the resident
component, and describes a stock C1.70 reinstall. [Nikon's C1.70
release](https://downloadcenter.nikonimglib.com/en/download/fw/560.html)
lists C1.00–1.62 as supported starting versions. This does **not** show
that a particular modified body cannot return to stock. It means a
same-version return is not established by that Nikon document. Neither
a working module nor a restart without one verifies the installed bytes,
the full previous state or recovery when the normal menu is unavailable.

## xioi: observed failures and feature-specific boundaries

The following are distinct claims on Z6 II C1.70, not a recommendation to repeat tests:

1. **Reported physical freeze/restart, historical build:** [RAW12 continuous experiment](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/docs/research-notes.md#L150-L156) reports module SHA-256 `e86f03f95cead2d9b40bac745fe2a6cc0edee6c3316a334d13712fdc16e21e08` at 1080p30 caused severe preview lag, unresponsiveness, pink artifacts and automatic restart without MOV or Z12. Cause among hook, copy/cache, memory and I/O was not isolated. A later hook-only short recording reportedly behaved normally; this narrows one hypothesis for that particular build, not safety of the continuous path.
2. **Separate restart report:** [research notes](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/docs/research-notes.md#L925-L927) report one 32-frame write with 273 dropped frames, followed by a hang on STOP and automatic restart **without module loading**. The following entry reports three takes leaving just one file, attributed to name reuse. This is separate from the hang. Another four-slot case also hung when using only SD; the author's memory-pressure explanation is a hypothesis, not a proven cause. Subsequent operation is not evidence that all settings, calibration, permanent storage and firmware were restored.
3. **ZRV / RAW12:** [module guide](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/docs/module-usage.en.md#raw-video) describes ZRV v13 and reports continuous 12-bit recording/conversion tested, including SD 1080p24/30. More demanding modes and long-term stability remain incomplete; outputs can include loss records. The earlier one-frame physical Z12 control is not continuous capture. In two separate [reported clips](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/docs/research-notes.md#L1032-L1071), 204 decodable records represented 98 distinct bitstreams in one; another had 318 valid frames among 323 positions. They are not replications of one build or a measured sensor loss rate. Existing Z6ModKit analysis [separately examines capture and repeated-frame provenance](../experiments/zrv-export-manifest.md); an output file or a playable sequence alone does not establish a fresh unique sensor exposure for every frame.
4. **RAW10:** the [4 December 10-bit investigation](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/docs/research-notes.md#L180-L200) describes dropping two low bits from existing RAW12 before 12-bit-coded compression; this is **effective 10-bit**, not native 10-bit sensor readout, nor internal 10-bit H.264. It reports synthetic/existing-frame conversion controls but explicitly lacked sustained physical acceptance of that candidate then. Current guide warns about performance and frame acquisition; do not extend a prior RAW12 physical run to this mode.
5. **Waveform:** [waveform guide](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/docs/waveform.en.md) describes rear LCD landscape photo/video brightness and timeout fallback, not EVF or direct RAW clipping. [Notes](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/docs/research-notes.md#L1498-L1516) report user-visible photo test for `waveform-live-v3` and video test for `waveform-video-v1`; combined module SHA `8fd44cbef7e7433be3651f51883e79c8e48434181e915236b268daeb9aa14135` was reportedly tested. Brightness calibration, update rate and current-head safety are not independently validated. Prior custom display overlays also reportedly caused pink artifacts, freezing and shutter disable.
6. **Orientation metadata:** [issue #1](https://github.com/xioi/z6iifw_patch/issues/1) reports normal MOV/MP4 orientation metadata on a specific physical setup (release module SHA-256 `52260bcd40f7ff1141167c97673702c2556bcf9592f1d4b9db9d35850496fdf7`); the earlier [research notes](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/docs/research-notes.md) explicitly describe QEMU and ARM-model matrix tests, at that point lacking physical MOV/MP4 confirmation. The [guide](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/docs/module-usage.en.md#video-orientation-metadata) describes orientation latched per file and not pixel rotation. Attribution is per revision and file, not blanket verification of segment splits and every player.
7. **Exposure metadata:** [commit `6744df0d2afa2ca4ad193044a9b59a36a9508018`](https://github.com/xioi/z6iifw_patch/commit/6744df0d2afa2ca4ad193044a9b59a36a9508018) documents one reporter-supplied EI400 ZRV v13 with ZEI1 metadata, and first-frame Python DNG `BaselineExposure` +2 EV; the dark frame was suitable for metadata, not image-quality or precision proof. [Commit `aaf2fa13f339be1cfbd00d76354e62bb65c372a5`](https://github.com/xioi/z6iifw_patch/commit/aaf2fa13f339be1cfbd00d76354e62bb65c372a5) reports dark-frame noise evidence consistent with an ISO800 transition, while noting missing flat-field calibration. Rust ZEI1 parsing was added later at `caa77dd…`, with upstream synthetic tests; do not retroactively label the earlier physical EI sample as a current-head Rust hardware test. The physical clip and DNG were not independently examined here.

## Capability matrix — where evidence actually overlaps

| Question | Z6ModKit (this branch) | xtd1145 lab | xioi | iampaulc | Z5 issue #2 |
| --- | --- | --- | --- | --- | --- |
| Identify a stock input | Package and master SHA-256, runtime vs file offset, two stock builds | C1.70 lab inputs; separate reports about board images | Published module/raw digests; C1.70 **prefix** comparison below | C1.70 package digest matches our manifest | No matched Z6 II build |
| Start and make progress | Selected original guest paths, not cold boot | System QEMU, HUD soak and separate native-start observation | Selected physical reports with positive and negative outcomes | Static catalog | Claim only |
| Observe both engines | Scheduled IPCU model and original EG waits, **not** Core B execution | Separate dual-engine startup traces and per-core probes; not a joined sustained recording | Porting notes do not establish restart isolation | Module listing only | No reset-domain record |
| Persistent state | Writer cuts; mutable synthetic cache, storage and unit witness | Reported board image comparison; one ROM-backed fault shim | Feature configuration and ordinary fallback reports, no complete image comparison | Static package, not specimen data | No public preservation comparison for Z6 II |
| Video correctness | Guest MOV bytes/timing; separate host image controls and earlier ZRV bookkeeping | Boot/display counters do not validate saved clips | Reported ZRV/RAW, display and metadata; not our stock AVC route | No recording acceptance | No media acceptance |
| Recovery after a specified fault | Detects false success in models; no hardware restore | No physical recovery demonstrated by these runs | Restart symptoms; no independent matched restore | Not demonstrated | Z5-only demonstration, Z6 II unverified |

### L0 cross-checks, not more boot trials

[Local reader](../../scripts/check_safety_external.py) only consumes the two **raw JSON**
files pinned below and optionally the already verified local C1.70 master.
Neither the upstream lab nor its QEMU images were run.
The reports include host paths; keep them local. Use the exact bytes, not a
JSON reserialization. Hash drift is an input failure, not a new result.

| Report in `main@3303c5f3` | SHA-256 of JSON | Reported passes | Rescored `>30` | Same observations `>50` | Early exit |
| --- | --- | ---: | ---: | ---: | ---: |
| [soak100.json](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/results/soak100.json), 28–29 Oct | `b6d1f90727c7887ea080b0af64500fff67811db651d4de0f90e8a2ab16564a81` | 100/100 | 100/100 | **0/100** | 0 |
| [variants_try.json](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/results/variants_try.json), 29 Oct | `b150c0475695c0c779fb6e4e11a1735397d2efad7a16b74d395ec3d21058ec68` | 18/29 | 18/29 | **0/29** | 2 |

```sh
# Local names for the two raw reports (not distributed with the repository)
soak100=work/review-soak100.json
variants_try=work/review-variants_try.json
"$py" scripts/check_safety_external.py "$soak100" "$variants_try" --master-170 "$master170"
```

* **PASS** for independent arithmetic on published rows, **FAIL** for
  consistency of the stated criteria. [`one_run`](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/work/soak_stock.py#L121-L156),
  [SOAK](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/SOAK.md#L3-L23)
  and [the variant report](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/PATCH_TESTS.md#L3-L7)
  use >30 nonblack samples; the [README](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/README.md#L16-L17)
  says >50. Hold guest time ≥2.4 s, uploads ≥250, rendered ≥200,
  CPU0 not at the cited idle PC, and rejection of early exits constant.
  Classify without `pass_` first, then compare: **zero row disagreements**
  with >30. All stock rows report 37. Of 19 variant rows at 37, one
  still fails (1.99 s guest time). Two early exits are failures, not
  successful runs with missing telemetry. A stricter counterfactual
  threshold rejects the *same observations*, not 129 observed crashes.
  These are summaries, not independently captured screenshots, proof
  of liveness after sampling or verified fresh resets. Do not pool stock
  repeats with variants or apply October totals to November changes.
* **PASS, static input identity only.** [iampaulc's package SHA](https://github.com/iampaulc/nikon-z6ii-firmware-tools/blob/8b1961e775d015b941a4d7cf183f86b3e42d3659/README.md#highlights)
  matches the [project C1.70 package record](../experiments/mipu-avc-frame-identity.md#inputs-and-method).
  The full 38,750,138-byte local master is pinned to `bb836131…f5d4`.
  It is **not** the size/hash xioi [reports for the raw input](https://github.com/xioi/z6iifw_patch/blob/caa77dd640298dc07d133092fcc047db68e7e192/docs/research-notes.md#L1188).
  Hashing its first 38,750,136 bytes in memory yields exactly
  `7b85aa96ea25d6b23481627313082476619ccb4dd3634a585de4ed896d350071`.
  This accounts for a two-byte extent difference, not its semantics.
  No file was truncated, and all guest checks require the **full** hash.
  It does not identify a running third-party module, installed state or
  physical unit. A changed length or digest invalidates the comparison.

### xtd1145 coverage: keep the profiles separate

* [The board-image note](https://github.com/xtd1145/z6ii-fw-lab/blob/a66bb60d3280f2a857684fb1e8b85508d19bb135/Flash镜像_双芯片布局与BootLoader_20261114.md#L9-L35)
  attributes two physical NOR devices to SLA and MAS by comparison with
  C1.70 images; the author reports a differing MAS block. **Reported
  image evidence**, not our board identification, complete per-unit map,
  or an identification of the separate [SPI2 target](RECOVERY.md#persistence-and-reset-domains).
  Another file's baseline remained uncertain. Treat MAS, SLA and controller
  state as distinct coverage questions until independently mapped.
* [Dual profile](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/双引擎握手记录.md#L1-L14):
  126 reported **QEMU** handshake events with lab parameters. The
  [steady-state gap](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/双引擎握手记录.md#L172-L181)
  separates startup traffic from sustained slave work. [Later per-core and native-start report](https://github.com/xtd1145/z6ii-fw-lab/blob/3303c5f3a516065476c6f43a39f78e53dd8eedaa/局限修复_切核观测与真实Loader_20261115.md#L141-L211):
  in this **different** profile two master cores reach application entry
  but two slave cores remain powered off in the model. This is not a
  physical partial reboot or a single all-cores cold-start proof. The
  later note supersedes a blanket “no loader model” reading, not the
  controller shim's limited persistence in its own experiment.
* **Discriminators.** Already run: score sensitivity, retained sender/link/
  inbox vs complete drain, status vs durable bytes and a separate unit
  witness, and same-tick delayed-event ordering ([stage 2 card](../experiments/safety-recovery-validation.md)).
  Next, replay anonymized event transcripts with per-core progress marks:
  freeze one peer after its last valid handshake while keeping the HUD
  and master progress identical; reject stale peer or absent post-restart
  work. Separately compare service, clock and buffer generations on both
  sides of timeout; do not identify their SLA path with our IPCU model.
  For media, compare two take identities even when a prior file is valid
  and its name is reused. Repeat with explicit missing ZRV positions and
  independent audio markers. These are L0–L1 questions, not hardware tests.

## Evidence required before reconsidering NO-GO

This is a checklist for **existing, shareable evidence**, not a request
to induce damage, publish proprietary files or contact anyone.

| Source | Missing evidence / what would change the assessment |
| --- | --- |
| xioi and independent testers | Bind hardware revision, C build, exact module and resident-component hashes, duration/mode, card combination and boot denominator to each result. Separate normal cold starts, failed starts, STOP hangs, auto-restarts, expected disable and unexpected module absence. Supply matched prior/post settings and stock still/movie/readback checks across repeated starts, and which state was actually removed. For video: anonymized ordinal/gap/unique-pixel, last-frame, audio and time manifests, orientation per segment, EI fields, and measured waveform references. |
| xtd1145 | Resolve the threshold/version conflict; identify exact profiles, input provenance, per-core reset and first **new** work after startup, not just one screenshot. Supply negative logs for one stopped peer and interrupted writes, independent durable readback and which controller/board domains were **not** modeled. Map the reported image difference to a known class or leave it unknown. |
| iampaulc | Exact source-to-module byte ranges and digests, function coverage and independent mappings for state initialization, commit and error exits. Mark all omitted state. Static agreement can identify where to look but cannot close a rollback gate. |
| Z6 II claimant in Z5 issue #2 | A public, sanitized Z6 II case with build and board revision, verified pre-fault baseline, fault class and surviving components, evidence that normal startup/experimental feature was unavailable, **independent** recovery entry/outcome, power/reset scope, interrupted/repeated recovery outcomes, failures and time bounds. A referral, a Z5 case and a menu-only route do not supply this. |
| Independent reviewer / second operator | For the **same fault and build**, corroborate component identity, permitted differences and durable pre/post comparison covering all affected areas including calibration, identities, settings and counters (redacted attestations, no raw identifiers). Demonstrate repeated normal functions without the experimental component; report lost state, exclusions and service intervention. |

Reassess **per failure class**, not per project. A proven working menu
does not qualify failed-boot recovery. A recovered boot without affected
per-unit evidence is operability at most. A complete case could change
the corresponding [gate](STATUS.md#readiness); it would not itself
authorize an experiment. **Z6 II emergency recovery and reversibility:
UNVERIFIED; modifications: NO-GO.**
