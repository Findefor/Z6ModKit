# An HDMI state change can requeue the N-Log rule

17 December 2026 · Z6 II · offline · [prior initializer](avc-w8-input-predicate.md#predicate-path) ·
[observations](avc-profile-state.json) · [hardware boundary](../safety/STATUS.md).

<a id="state-question"></a>
## Question and prediction

Does changing object byte `+2D4` from 2 to 1 make the saved request
effective? If so, different sink capabilities and output depths should not
matter after the **same** state transition. If the event is necessary only
on the observed fallback, reaching 1 can instead expose further rejections.
A real reevaluation must include a changed key, a new worklist entry, a
callback with actual arguments and a write to the live property, not merely
a hypothetical return from the rule.

**Result:** insufficient. On both masters a simulated HDMI edge plus a
specific EDID, movie state and depth request reaches **live `1688=1` and
picture selector 2** in connected, host-scheduled slices. No such edge or
effective profile occurs in either unchanged C1.70 board run. There is no
N-Log MOV or demonstration of internal 10-bit recording.

<a id="state-method"></a>
## Inputs and boundaries

Base `fecdbb9` plus this change. [Acquisition and extraction](mipu-avc-frame-identity.md#inputs-and-method).
Little-endian ARM/Thumb; runtime hex, load base `10020000`. Only the CRT
column gives file offsets. Stock masters are hashed before execution.

| Master | Bytes / first CRT copy offset | SHA-256 | Slice checks |
| --- | --- | --- | --- |
| C1.70 eg1850_mas_01700 | 38,750,138 / `2381C14` | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | PASS |
| C1.62 eg1850_mas_0162a | 38,637,882 / `23691D4` | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | PASS, decisive replication |

[Slice harness](../../scripts/trace_avc_profile_state.py): fresh Unicorn
per input, read/execute-only image, first scatter copy at `10034000` to
`C1800000`, other modeled RAM initially zero. Synthetic stack/buffers at
`0B000000` and up. Stock defaults and free packets, then inputs `126E`,
`126D`, the [later status](avc-w8-selector-input.md#input-path) 2,
service prerequisite mask 7, two zero external halfwords and inert
notification endpoints. The movie arm submits **key 4** through batch
`101005DC` and calls the changed-key resolver and scheduler; the rules
derive `168C=1`. No host write to `+2D4`, `168C`, `+44`, `40000113`,
`16A5`, `1688`, profile selector or ROM tables. Key 4 is a modeled input,
not a replay of a physical lever. Startup passes 0/1 build 27/515
entries and submit `1688=0` even with the request.

**Explicit joins.** The host calls initialization and monitor setup,
schedules polling, captures the allocated message at queue submission,
then delivers that same pointer to the original dispatcher. At the sleep
boundary it supplies the next modeled pin value or ends the window. It
registers a notification observer, **not** a firmware subscriber that
automatically triggers reevaluation. It separately calls the `+44`
builder fragment with the earlier guest's argument 3 and a fresh zero
record (reused on repeat/removal), then the original update and scheduler.
The remainder of the record builder and the RTOS link between tasks are
not replayed. Each post-update snapshot, mode query, conversion, narrow
builder fragments, normalizer and processor are separate calls on the
same CPU and property RAM. This does not establish that the mode would
schedule that processor. Exact substitutions are `DISPLAY`, `stubbed`
and `hook`: locks, setup, device/resource handles, board clocks and
events, memory allocation/release, queue submission, post-write
notification, sleep and the EDID transport. The stubs never answer the
sink classifier, lookup, property getter, dependency resolver or selector.
No network, connected device, service operation or firmware edit.

**Observer check.** Repeat every slice case on a new CPU without the
RAM/ROM read and write hooks. All non-hook observations, including
the signal, dirty keys, live words, dispatch and output controls, agree.
The final 22 MiB modeled RAM, 64 KiB scratch and 4 KiB input page each
match by SHA-256. Instruction hooks and the same host joins remain in
both arms. This does not establish that the board probes are neutral.

<a id="state-event"></a>
## What changes the byte

`static`, `emulated` · **Supported on both builds.** The byte behaves
as **2 = initialized without a report, 1 = asserted output state after
successful setup, 0 = deasserted after a report** on this path. These
are operational meanings, not a menu enumeration. They refine the
[earlier open setter](avc-w8-input-predicate.md#predicate-limits). The
earlier observation of no setter hit in an unchanged guest still holds.

| Landmark | C1.70 | C1.62 |
| --- | --- | --- |
| Initializer / observer registration | `104DB3B4 / 104DFC08` | `104D7AC4 / 104DC318` |
| Poll task / pin read | `10471BD6 / 10481CBA` | `10470D02 / 10480DEA` |
| Setup / replaced 128-byte transport | `10471AF0 / 10471A50` | `10470C1C / 10470B7C` |
| Sink class setter / RAM byte | `1048395E / C1D01800` | `10482A8E / C1CFED80` |
| Producer callback / dispatcher | `104DB28C / 104DAC72` | `104D799C / 104D7382` |
| Matrix / handler / state store | `107A26B4 / 104DFB4A / 104DFB06` | `1079FB34 / 104DC25A / 104DC216` |

1. The monitor samples **bit 1 of `2016C010`**. With the original
   `[20,3]` timing words, three differing samples do not suffice; the
   fourth changes the debounced state. Units of the sleep argument are
   not independently measured. Four low samples from startup do not
   publish a zero. Failure of the first block read on the rising edge
   leaves state 2 as well.
2. On success the assigned callback posts **`4206101E`**. The first
   payload word is the asserted state; the pointer and count at `+8/+C`
   describe 18 entries. The dispatcher selects bank 1, column 11
   (`matrix + 448 + 56 × row + 44`); all eight rows have the same
   Thumb handler. Payload word 1 copies 18 pairs and installs count
   and pointer at object `+57C/+578`; the falling edge clears the
   count. The byte store is observed, not inferred from the message.
   Registration at 2 emits nothing. Updates notify `42061200` with
   1 or 0. This second code is **not** the input message.
3. The separate class byte comes from the original parser. Synthetic
   checksum-balanced base/extension blocks contain one CTA extension,
   a video block and a five-byte vendor payload. For these inputs a
   recognized HDMI vendor identifier (`03 0C 00`) plus CTA byte 3 bit 4
   gives class 1. Clearing just that bit gives 2; changing just the
   identifier gives 3 (checksums adjusted). The code checks for a
   parsed extension, length 5–31 and identifier `000C03`. These are
   **not** comprehensive EDID validity or deep-color tests. The names
   are consistent with Linux v6.18
   [HDMI OUI](https://github.com/torvalds/linux/blob/7d0a66e4bb9081d75c82ec4957c50034cb0ea449/include/linux/hdmi.h#L53)
   and [CTA YCbCr 4:2:2 flag](https://github.com/torvalds/linux/blob/7d0a66e4bb9081d75c82ec4957c50034cb0ea449/drivers/gpu/drm/drm_edid.c#L6429).
   No physical sink or negotiated link was observed.

<a id="state-result"></a>
## Reevaluation and actual property publication

`emulated` · **Refuted:** state 1 alone changes the profile. The
[depth getter](../RESEARCH.md#hdmi-related-state-is-not-internal-10-bit-support)
maps internal `126D=0` to the 10-bit HDMI request, 1 to 8-bit.
[Nikon's HDMI instructions](https://onlinemanual.nikonimglib.com/z7II_z6II/en/11_connecting_to_computers_and_hdmi_devices_02.html)
separate N-Log video output from card recording and exclude simultaneous
card recording with 10-bit output to a compatible recorder. Neither
setting alone proves the effective link format.

Each row starts independently except the last two, which follow the
eligible case. Default: 4 high samples, HDMI identifier and 4:2:2 bit,
key 4 set, `126D=0,126E=1`. The table shows the *later* pass.

| Contrast | State / class | Lookup output | `+44` | Worklist | Live `16A5/1688` | Profile dispatch |
| --- | --- | --- | --- | --- | --- | --- |
| Idle; only 3 high samples; first read fails | 2 / 0 | failure | 1 | 0 | 1/0 | none |
| Other identifier; bit 4 absent | 1 / 3; 1 / 2 | 1,0,0,0 | 1 | 0 | 1/0 | none |
| 8-bit request | 1 / 1 | 1,1,0,0 | 1 | 0 | 1/0 | none |
| Still (no key 4 update) | 1 / 1 | not reached | 1 | 0 | 1/0 | none |
| No N-Log request | 1 / 1 | 1,1,0,0 | 0 | 19 | 0/0 | none |
| Eligible | 1 / 1 | 1,1,0,0 | 0 | 19 | 0/1 | 2 |
| Same signal again | 1 / 1 | 1,1,0,0 | 0 | 0 | 0/1 | none |
| Four low samples | 0 / **1** | failure | 1 | 19 | 1/0 | 0 |

For `3300=0` the fallback rejects status 0/3/4 or `168C != 1`.
Depth low byte must be ≤1 **before** the lookup, then zero **after**
a successful fetch; the second output must also be nonzero. The 8-bit
case reaches all four words before failing. On removal the class remains
1 but the lookup no longer returns a table. Only result 1 stores
`+44=0`.

At `10356512 / 103555D6` a change adds `40000113` before the common
`40010000`. The original dependency resolver `1034CEC8 / 1034BFA4`
and scheduler `10353C02 / 10352CCA` now include the request descriptor.
The six words are `[1,1,0,0,0,0]` on assertion and `[1,1,1,1,0,0]`
on removal. With no request the callback runs but omits an unchanged
zero. For the two changes the actual batch contains `16A5` and `1688`;
a write hook at `10101A8E` sees the latter on both masters, and
`1035BEBE / 1035AF6A` sees selector 2 then 0 with the correct live word.
An unchanged repeat supplies only the common key and does not reevaluate.
This is one sufficient dirty-key path, not an exhaustive list of
dependencies, overrides or alternate `3300` routes.

<a id="state-table"></a>
## What a real lookup changes — and what it does not

`emulated` · The original snapshot `10355908 / 103549CC` reads the live
properties. Its `+46C/+46E/+2CE5` bytes are `0/1/1` then `1/0/1`.
The picture override builds preset ID 1. The later off case **retains**
that preset in the model; both conversions give `128,128,128`. This is
not an independently initialized STANDARD reference. The earlier
[profile reader](../RESEARCH.md#where-the-n-log-selector-reaches-image-settings)
supplied callback inputs and selected context flags. Here the actual
mode query gives **6** both times, not the earlier fixture's `17`:
`+4D5/+4D6=0/0`, `+AC=0`. The snapshot executes `BIC #4` at `10355BDA / 10354C9E` on
this movie-format path and stores at `10355BDE / 10354CA2`: zero over zero on both builds,
**not** an observed transition from a set bit.
A live effective selector alone does not establish that video job.

The narrow fragments use the original caller's flag 1, record `+52`
inputs 288 and 480, unity factors 512, synthetic auxiliary buffers and
the real `+57` enum. Unlike the earlier flag-zero set-2 control, the
normalizer now supplies `+22=1`, `+2B=1`; `+20` follows the effective
flag. The processor chooses sets **3 then 1**. The two contiguous
520-byte ROM regions are byte-identical on each build (SHA-256
`5a30617c5b7383d19ee515b1e411d17946c4349fbc558802a7e3ac0940baf510`).
The digest starts at the **first** pointer of each triple, not the
coefficient pointer. The three offsets are 0, 20 and 84 decimal. Both
halfword reads at the third pointer plus four times the index fall
inside the same 520-byte block. A memory-read hook observes the
actual loads, not just pointer selection.

| Build | Third pointers, active / removed | Two halfword loads |
| --- | --- | --- |
| C1.70 | `11AB6A0C / 11AB6C14` | `103669FA / 103669FC` |
| C1.62 | `11A9E07C / 11A9E284` | `10365F22 / 10365F24` |

At index 54 both loads return 512 and output `+22/+24/+26` holds
`512,512,512`. At index 102 both return 538 and the output is
`538,512,538` on **both** branches. Thus this consumer really uses the
entries, yet switching groups does not distinguish the tested values.
These are CPU-side controls, **not** evidence of active MIPU RGB banks.

<a id="state-guest"></a>
## Independent full-board contrast

`static`, `emulated` · C1.70 only. Same [single-master board](avc-w8-selector-input.md#input-method),
qemu-expeed `main` at
[663416a2](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_hdmi.c#L14-L38):
the board's HDMI read at offset `10` returns **zero**. No board change.
The [runner](../../scripts/run_w8_profile_state.py) adds only a saved
depth tuple to the requested settings and uses read-only probes.
Fresh defaults, synthetic card, replies and bars, default clock,
`v@20,r@25,r@28`. Instrumentation can affect scheduling. Both traces
reach 34 s and `VTIME-END`; both **host exits FAIL** (rc 1, connection
reset in QMP quit *after* that endpoint). These are not clean wrapper
successes. The [checker](../../scripts/check_avc_profile_state.py)
separately validates the master mapping, host log, ordered events, both
FAT copies and the extracted movie against independent decoding.

| Saved `126D` | Guest | Depth / source reads | Recovered MOV bytes | Samples / presented / P-skip |
| --- | --- | --- | --- | --- |
| 0 | PASS | 18 / 21 | 16,235,601 | 51 / 50 / 46 |
| 1 | PASS | 17 / 20 | 22,502,479 | 51 / 50 / 46 |

Each monitor starts and first sees `0/0`, with no changed pair, read
setup, report or setter observed. The probe after the initializer is
also a loop head: its two hits are **not** two independent stores. All
four builder chains preserve `+44=1`; the three later chains see the
requested depth and byte 2. Other users also call the lookup; their
counts are not builder counts. Only the initial worklist contains the
descriptor, and the collector appends zero. Neither clip is a valid
color comparison. Raw event and clip hashes are recorded in the JSON.

<a id="state-limits"></a>
## Limits and next discriminators

`unverified` · Observe the subscriber of `42061200`, the later output
configuration and the active mode on one continuous guest with an actual
modeled sink. Match `1688`, format and cache flags to that job before
attributing any tables to it. Require a per-job RGB upload and register
readback, the bank actually read by the developer, a discriminating
same-source pixel change, matching current W1/AVC input bytes and coded
sample bytes that survive FAT readback and independent decode. None
of those last links is established by the narrow lookup, the earlier
[diagnostic bank substitution](mipu-tone-bank-pixels.md) or an unrelated
recording. No hardware inference or change to NO-GO.

<a id="state-replay"></a>
## Replay

macOS arm64, Python 3.9.6, Unicorn 2.1.4, Capstone distribution 5.0.9,
FFmpeg 6.0. [Public mutation tests](../../tests/test_avc_profile_state.py).
Either master may be supplied alone; omitted builds use public observations.

```sh
python3 -B scripts/check_avc_profile_state.py
python3 -B -m unittest discover -s tests -p test_avc_profile_state.py
python3 -B scripts/check_avc_profile_state.py --master-170 "$master170" --master-162 "$master162"

# Private board fixture as in the previous card. Keep exit codes.
unset LAB_LATE_CLOCK
export LAB_BARS=1 LAB_BYTES=1
for d in 0 1; do
  name="depth$d"
  rc=0
  python3 -Bu scripts/run_w8_profile_state.py "$master170" "$vendor" "$out/$name" --depth "$d" >"$out/$name.log" 2>&1 || rc=$?
  printf '%s\n' "$rc" >"$out/$name.rc"
  mcopy -i "$out/$name/nlog_requested/card.img@@4194304" ::/DCIM/100NZ6_2/DSC_0001.MOV - >"$out/$name.MOV"
done
python3 -B scripts/check_avc_profile_state.py --guests "$out"
```

Use a new empty local `$out` directory. Add `--json` to print checked
observations. The two guest hashes and counts of unrelated lookups
may vary; they are not equality requirements for future guest runs.

<details>
<summary>Evidence graph — display report and effective profile</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-profile-state",
  "label":"Display report to effective picture profile and narrow ROM consumption",
  "anchor":"state-question",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_avc_profile_state.py","scripts/trace_avc_profile_state.py","scripts/run_w8_profile_state.py","scripts/check_w8_full_movie.py","scripts/check_w8_selector.py","scripts/check_w8_selector_input.py","scripts/run_w8_selector.py","scripts/run_w8_selector_input.py","scripts/run_w8_full_movie.py","scripts/trace_nlog_control.py","scripts/trace_profile_readers.py","scripts/compare_hdmi_card.py","scripts/w8_recorded_mov.py"],
  "conditions":"Stock code in host-scheduled slices; synthetic pin, EDID transport, service state and key 4. Separate C1.70 full-board depth contrast, no live edits.",
  "limits":"Not continuous from display event to movie. Both full-guest hosts failed at post-end quit. No active RGB upload, pixel transfer or hardware inference.",
  "nodes":[
    {"id":"condition.avc-profile-slices","label":"Original handler and scheduler separated by explicit host calls. The narrow processor is called separately from the mode query.","anchor":"state-method"},
    {"id":"object.avc-profile-report","label":"Handler of display report 4206101E","anchor":"state-event","space":"runtime-code","addresses":{"C1.70":"0x104DFB4A","C1.62":"0x104DC25A"}},
    {"id":"claim.avc-profile-state","label":"Four differing samples and successful setup lead to 4206101E, +2D4=1 and a 42061200 notification; removal reports 0. Missing input or read failure can leave 2.","anchor":"state-event","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-profile-insufficient","label":"State 1 alone suffices to admit a requested profile in the movie fallback.","anchor":"state-result","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-profile-publish","label":"With HDMI identifier, CTA 4:2:2, depth zero and movie state, changed gate 40000113 places the rule in a 19-entry pass. The original batch writes 1688=1, selector 2. Removal reverses it.","anchor":"state-result","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-profile-rom","label":"Narrow sets 3 and 1 address identical 520-byte regions. Actual reads at indices 54 and 102 give equal controls between paths. Snapshot mode stays 6.","anchor":"state-table","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-profile-guest","label":"Both saved depths leave the unchanged board at +2D4=2 and selector zero. Guest trace and FAT readback pass; both hosts fail after the endpoint.","anchor":"state-guest","builds":["C1.70"],"evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-profile-continuous","label":"Does a continuous modeled sink report drive reevaluation, movie format, a live MIPU bank and attributable output pixels on the same job?","anchor":"state-limits","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-profile-state","depends_on","exp.avc-w8-input-predicate"],
    ["claim.avc-profile-state","depends_on","question.avc-w8-predicate-update"],
    ["claim.avc-profile-state","depends_on","object.avc-profile-report"],
    ["claim.avc-profile-insufficient","depends_on","claim.avc-profile-state"],
    ["claim.avc-profile-publish","depends_on","claim.avc-profile-state"],
    ["claim.avc-profile-publish","limited_by","condition.avc-profile-slices"],
    ["claim.avc-profile-rom","depends_on","claim.avc-profile-publish"],
    ["claim.avc-profile-rom","limited_by","condition.avc-profile-slices"],
    ["claim.avc-profile-guest","depends_on","claim.avc-w8-predicate-init"],
    ["question.avc-profile-continuous","depends_on","claim.avc-profile-rom"]
  ]
}
```

</details>
