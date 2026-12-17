# HDMI: a high input is not a sink report

17 December 2026 · Z6 II · C1.70 only · [observations](avc-hdmi-hpd.json) ·
[prior display slices](avc-profile-state.md#state-event).

<a id="hpd-question"></a>
## Question and prediction

Does asserting only the modeled hot-plug detect (HPD) input get the
continuous guest past the setup that was joined by hand in #55? An
asserted pin should change the debounced pair and start setup. A **sink
report** additionally requires a successful first block, classification,
publication, dispatch of `4206101E` and a store to `+2D4`. A further
claim about the profile needs the changed worklist, `1688` and the
picture selector. None follows from a recorded file alone.

<a id="hpd-method"></a>
## Contrast and limits

Base `85a9318` plus this change. [Stock acquisition](mipu-avc-frame-identity.md#inputs-and-method);
`eg1850_mas_01700` 38,750,138 bytes, SHA-256
`bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4`.
Little-endian Thumb, runtime hex, load base `10020000`. Every defaults
and recording flash is checked at **file offset** `20000`. No C1.62
replication: this tests the specific C1.70 board fixture, not a second
build or a physical connection.

* Same [single-master startup and synthetic card](avc-w8-full-movie.md#full-fixture),
  [byte-traced bars](avc-w8-input-bytes.md#input-method), host power-on
  call, new defaults and recording guest per case, `126E=1,126D=0`,
  `v@20,r@25,r@28`. Original timer settings. No live property, selector,
  EDID or guest code supplied. No camera, device, service or network use.
* qemu-expeed `main` at
  [663416a2](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_hdmi.c#L14-L45)
  (Arne Baeyens, [GPL-2.0-or-later](../../patches/COPYING)). The
  [model change](../../patches/hdmi-663416a2-hpd.patch) logs existing
  HDMI accesses. Only `hdmi_read` at offset `10` changes the answer:
  0 in defaults and low, 2 from the first recording boot read in high.
  No timed cable change. Binary SHA-256 for these runs:
  `cc8e2eef172ec85468d03cb5cfd22d917031848bb90190ab63119ade0769de4c`.
* Low and high use the same 24 read-only [guest probes](../../scripts/run_w8_profile_state.py)
  as [#55](avc-profile-state.md#state-guest). A **separate** high-detail
  arm adds eight transport probes. No debugger read of MMIO. Probe and
  logging costs can change scheduling; matching results do not prove
  timing neutrality. Neither pin-read counts nor events are joined by
  wall time across arms.

<a id="hpd-path"></a>
## Which result matters?

`static` · The pin read at `10481CBA` uses `2016C010`, but the first
128-byte request at `10471B42` runs through **another** address range,
outside the HDMI model's 4 KiB aperture. The board's
[generic MMIO fallback](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6.c#L109-L137)
tracks reads and writes for stall handling; that mechanism is not an
EDID provider. The added HP lines do **not** show DDC traffic.

| Additional PC | Meaning at the probe, before executing the instruction |
| --- | --- |
| `10471B38` | Return from `10481A98`, which writes zero to `2017F824` and returns zero on a nonzero readback before 4096 zero reads. Not tested by caller. |
| `10471AAC` | Return from `104820A0`: set bit 5 at `2017F810`, wait on mask `10`, argument 100 decimal. Also ignored. |
| `1048188C` | Byte store about to execute: target register, command, RAM descriptor address byte and accumulated byte count. Not a bus acknowledgment. |
| `1048189E` / `10471CE2` | Driver status from `20160414` / software completion store about to execute. |
| `10471AC8` | Return from `1035D3BE` with mask 2, argument 1000 decimal; also sample `C1808034` and output word on the stack. |
| `10471B46` / `10471CAC` | First block result / monitor's setup result. |

The **blocking** test at `10471AC8` requires return 1, then status
`[C1808034] == 1`. A zero return takes `10471ACC → 10471AD4` without
testing that status. The failed first block takes `10471B48 → 10471BD0`
before the parser. The monitor resets its current debounced word at
`10471CB0`; sustained high can therefore cause repeated rising pairs
without any physical or virtual toggling. The return alone does not
identify a particular RTOS error or establish the unit of either wait.

<a id="hpd-result"></a>
## Continuous observations

`emulated` · **C1.70 guest checks PASS. Pin-only sufficiency refuted.**
All three runs reach 34 virtual seconds. The low host **fails** after
`VTIME-END` on QMP quit (connection reset, rc 1); the two high hosts
exit cleanly. The default-store and scene digests agree across runs;
each defaults boot has 1,027 pin samples, all zero.

| Recording boot | HPD reads / value | Setup entries before START / during / after STOP | Block returns observed | Host |
| --- | --- | --- | --- | --- |
| Low | 1,525 / 0 | 0 / 0 / 0 | not probed | FAIL |
| High | 120 / 2 | 23 / 2 / 5 | not probed | PASS |
| High-detail | 120 / 2 | 23 / 2 / 5 | 29 zeros | PASS |

The first logged pair is `0/0` in every guest. Each high boot then
logs 30 pairs `1/0`, each followed by setup with caller LR `10471CAD`
and state 2. Independently, grouping the high pin timestamps from the
first read into fours gives gaps **within** groups of 19.4–74.0 ms and
**between** groups of 1,078.5–1,273.6 ms over both arms. The longest
low gap is 208.4 ms. This matches the [four-sample control](avc-profile-state.md#state-event);
there is no per-read GDB timestamp to align with each model access.

In the detailed guest the two ignored returns are already zero on
**all 30** attempts. Each reaches the command instruction with target
`2017F810`, value 4, device field `50`, accumulated count 0. For the
**29 complete** attempts, wait result, status word and output word
are all zero; the block and setup both return zero. Attempt 30 is
observed only through the command at cutoff, **not a 30th failure**.
No hit at either driver-status or completion-store probe. That does
not rule out interrupts elsewhere or distinguish an absent response,
failed setup, interrupt routing or event delivery. The **first
observed blocking rejection** is the wait result, not a rejection
of parsed EDID contents or the later dispatch.

No classification, publication, `4206101E` dispatch, handler or state
setter is observed. In each guest, all four builders retain `+44=1`;
only the startup worklist includes the rule and it appends `1688=0`.
The observed picture selector is 0. START and STOP see `+2D4=2` and
`126D/126E/1688=0/1/0`.

All three FAT readbacks decode to 51 untrimmed / 50 presented frames
with 46 P-skips. Low and high yield the **same 16,235,601-byte MOV**.
High-detail differs (20,935,759 bytes), including all five corresponding
IDR pixel digests. The additional observations did not preserve the
same recording. This is not a controlled comparison of color profiles
or proof the probes alone caused those pixel differences.

<a id="hpd-next"></a>
## Next discriminator

`static`, `unverified` · The registration site at `10481A5E` supplies
Thumb `10481969` with number `84`. In that handler, bit 2 of `201605C0`
leads to `10481890`. For an active mode-4 read, bit 1 of `20160414`
leads to eight byte loads at `2017F880…9C` (step 4), then another
command until 128 bytes accumulate. The accumulated signal can carry
bit 23 for completion or bit 24 for error. `10471CD2` translates those
bits to status 1 or 0 respectively and signals mask 2. This is a
**candidate route**, not evidence that the interrupt was delivered.
A separate model experiment would need independently sourced transport
behavior and observed command, response, signal, block and dispatch in
one guest. A forced status or an injected parsed table would skip the
missing link. The [continuous profile question](avc-profile-state.md#state-limits)
remains open; do not infer an active MIPU bank, profile-dependent
pixels, internal 10-bit recording or changed hardware safety status.

<a id="hpd-replay"></a>
## Replay

Public [checker](../../scripts/check_hdmi_hpd.py) and
[negative controls](../../tests/test_hdmi_hpd.py):

```sh
python3 -B scripts/check_hdmi_hpd.py
python3 -B -m unittest discover -s tests -p test_hdmi_hpd.py
# Optional stock landmark check:
python3 -B scripts/check_hdmi_hpd.py --master-170 "$master170"
```

Private replay: use the isolated [Linux arm64 build](avc-w8-full-movie.md#full-fixture),
[patch sequence](avc-w8-pixel-audit.md#bar-replay) through `bars`, then
`input` as in [#41](avc-w8-input-bytes.md#input-method). Before building
apply `patch -d "$vendor" -p1 < patches/hdmi-663416a2-hpd.patch` last.
Point `QEMU` at that executable. Keep the upstream host scripts pinned.
Use fresh absolute paths and one isolated run at a time; save the real
host status separately, even if the guest reached the endpoint.

```sh
unset LAB_LATE_CLOCK
export LAB_BARS=1 LAB_BYTES=1
capture_hpd() {
  name=$1; export LAB_HPD=$2; shift 2
  rc=0
  python3 -Bu scripts/run_w8_profile_state.py "$master170" "$vendor" "$out/$name" --depth 0 "$@" >"$out/$name.log" 2>&1 || rc=$?
  printf '%s\n' "$rc" >"$out/$name.rc"
  if test "$rc" != 0; then
    mcopy -i "$out/$name/nlog_requested/card.img@@4194304" ::/DCIM/100NZ6_2/DSC_0001.MOV - >"$out/$name.MOV"
  fi
}
capture_hpd low 0
capture_hpd high 1
capture_hpd high-detail 1 --transport
python3 -B scripts/check_hdmi_hpd.py --guests "$out" --json
```

Analysis: macOS arm64, Python 3.9.6, Capstone distribution 5.0.9 and
FFmpeg 6.0. Private replay validates both FATs and the extracted movie
against the image and runs independent decode. Public checks validate
the reduced observations; they do not authenticate private logs or the
executable. Different schedules need not reproduce exact counts or hashes.

<details>
<summary>Evidence graph — continuous hot-plug contrast</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-hdmi-hpd",
  "label":"Continuous HDMI hot-plug contrast at saved depth zero",
  "anchor":"hpd-question",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}},
  "scripts":["scripts/check_hdmi_hpd.py","scripts/run_w8_profile_state.py","scripts/check_avc_profile_state.py","scripts/check_w8_full_movie.py","scripts/check_w8_selector_input.py","scripts/run_w8_selector.py","scripts/run_w8_selector_input.py","scripts/run_w8_full_movie.py","scripts/w8_recorded_mov.py"],
  "conditions":"Cold C1.70 board runs. HPD low through defaults, low or asserted during recording boot. Additional read-only transport probes in a separate high guest.",
  "limits":"No supplied EDID, forced completion or changed timer. Probe timing can differ. This is not a successful link, active MIPU profile or hardware result.",
  "nodes":[
    {"id":"condition.avc-hdmi-hpd","label":"Pin only, no sink transport model added. Timing arms are distinct.","anchor":"hpd-method"},
    {"id":"object.avc-hdmi-block","label":"First block wait result test","anchor":"hpd-path","space":"runtime-code","addresses":{"C1.70":"0x10471AC8"}},
    {"id":"claim.avc-hdmi-hpd-only","label":"An asserted pin alone produces a sink report and makes the saved request effective on this board.","anchor":"hpd-result","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-hdmi-wait","label":"Repeated high starts setup. In the separate detailed arm the first block wait returns zero on completed attempts, before classification and report dispatch.","anchor":"hpd-result","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-hdmi-transport","label":"Does an independently modeled response reach the stock completion signal, first block and display dispatcher in one continuous guest?","anchor":"hpd-next","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-hdmi-hpd","depends_on","exp.avc-profile-state"],
    ["claim.avc-hdmi-hpd-only","depends_on","question.avc-profile-continuous"],
    ["claim.avc-hdmi-hpd-only","limited_by","condition.avc-hdmi-hpd"],
    ["claim.avc-hdmi-wait","depends_on","object.avc-hdmi-block"],
    ["claim.avc-hdmi-wait","limited_by","condition.avc-hdmi-hpd"],
    ["question.avc-hdmi-transport","depends_on","claim.avc-hdmi-wait"]
  ]
}
```

</details>
