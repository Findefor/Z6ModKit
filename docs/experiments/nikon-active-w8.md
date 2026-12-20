# Active W8 geometry across stock recording

<a id="nikon-active-w8"></a>
## Question and prediction

In the cold FHD30 / HDMI depth 10 request / Off / STANDARD fixture, does
the live selector itself widen W8, or is wider W8 only observed on the
non-recording path? If the selector is sufficient, selector 0 should
already accompany a wide W8 job during stock recording. If STOP is
necessary to invoke the wider mode, no wide job should occur without a
successful START and STOP. An 8-bit Off arm tests whether STOP alone is
sufficient. Matched arms move **only** the second REC press from 28 s:
28.5 s tests a fixed post-STOP delay, and 32 s tests whether the normal
widening time still applies with recording active.

## Inputs and time join

Offline. Unmodified little-endian Thumb EG, runtime load base
`0x10020000` (subtract for file offsets). C1.70
`eg1850_mas_01700` SHA-256
`bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4`;
C1.62 `eg1850_mas_0162a` SHA-256
`cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b`.
Cold virtual XQD, synthetic FE mirrors, saved configuration and
classified synthetic EDID; lever 20 s, HPD 22 s, REC 25/28 s unless
specified. No forced admission or lower OPEN. Use the same
[qemu-expeed pin and ELF](nikon-fidelity.md#nikon-fidelity) and evidence
from each boot independently. The [layout card](nikon-documented-behavior.md#nikon-layout)
compares mode-6 and mode-7 **supplied** native paths; it is not the
numeric mode word in these cold guests.

The checker verifies the master and embedded bytes, available immutable
capture-input hashes, final guest ledgers and the FAT extraction. The
initial card hash is recorded before guest writes; the final card is
mutable and is not expected to match it. Native values in `ddc.jsonl`
have no clock; correlate them with non-single-step `TP stop` records at
the same runtime PCs, requiring identical tag order and cardinality
across both CPUs. A debug stop is not a recording STOP; the relevant
sites are:

| Witness | C1.70 runtime PC | C1.62 runtime PC |
| --- | ---: | ---: |
| HDMI handler | `0x104DFB4A` | `0x104DC25A` |
| Live HDMI selector | `0x106BF3C2` | `0x106C20DE` |
| Accepted upper START | `0x1045A89A` | `0x104599C6` |
| Upper STOP | `0x1045B990` | `0x1045AABC` |
| Preset conversion | `0x10274B4A` | `0x10274A0E` |

<a id="nikon-active-w8-result"></a>
## Wide configuration, actual stores and IIP

All times in virtual s. `VF job` gives the active model MIPU register
fingerprint, the 3040-byte RAW12 input pitch, crop (4,4),
2014×1130 output and configured W8 pitch. Require successful
`VF store` row counts independently, not inferred DRAM contents.
`PX path` traces configured IIP output destinations with millisecond
precision, before `iip_out_run`; it does not prove a successful write.

| Independent marked state arm | Selector 0 | START | STOP | Ending AVC sync | Last 2016 job | First 3024 job | First complete 3024 store |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| C1.70 direct | 22.293579536 | 25.935725088 | 28.000779360 | 28.304047384 | 28.418483496 | 31.854493000 | 31.887863000 |
| C1.62 direct regression | 22.325586320 | 25.933263256 | 28.000785440 | 28.401639832 | 28.517984552 | 31.701120000 | 31.734490000 |

C1.70 direct: 75 narrow, 65 wide FHD jobs; 122 complete narrow stores
from START until STOP, counting each ring copy separately. The first
3024 configuration was FE 76 / developer 80. The first IIP evaluation
for that candidate reproduced marker 76 but **no same-generation full W8
store** or measured current bytes inside the 4 MiB window; it is not
proof of ownership. FE 77 / developer 81 is first with a full wide
store (2,014 active bytes per row, 1,130 Y and 565 C rows; C−Y =
3,417,120 bytes). At 31.914846848, the W1 evaluation has a partial
source witness: matching ring-1 address and marker with 4,185,654
current-tagged access bytes inside the observed window. For C1.62 the
corresponding first job is FE 81 / dev 84 (no matching store); first
store is FE 82 / dev 85 with the same limited IIP signature at
31.748466864. The 1,322,148 outside-window access bytes in these
evaluations are not classified here. The separate
[read-site census](nikon-fidelity.md#nikon-read-scope) cannot establish
complete ownership in these runs.

On both builds the traced W1 destination (output 1) stays at
1920-byte Y/C pitch. The 1920×1080 display destination (2) moves
1920→2880 on the first observed wide evaluation (C1.70 direct:
31.881 s, C1.62 direct: 31.715 s, truncated).
The later HDMI selector callback is **after** the first wide job; it
reobserves 0, not another 1→0 edge. Selector and live property are
separate witnesses: the first selector-0 callback still samples
`16A5=1`; at accepted START the property is 0 and the latest observed
selector is 0. In the denser
`fields` guests,
class 1, live `161E/1620/1624=1/4/4`, `16A5=0`, Off, the same native
STANDARD preset record digest and converted 140/136/132 bracket both pitches; those values
do not select narrow vs wide. The denser C1.70 wide job starts at
31.701194000, the C1.62 one at 31.700224000; host QMP quit FAIL
independent of guest completion. C1.70 inverse (31.853858000), repeat
(31.854493000), plain (31.701208000; no START/STOP stamp in this arm)
and independent call-site ledger preserve the order after ending AVC
sync, not an invariant delay.

<a id="nikon-active-w8-controls"></a>
## Discriminating controls and limits

- **C1.70 HDMI 8 / Off:** class 1, selector and live depth both 1.
  Native START, STOP and ending AVC sync; a guest MOV extracted from
  both verified FAT copies. All 140 FHD jobs remain at 2016 and 276
  complete ring stores; output 2 remains 1920 through 34 s. Host QMP
  quit FAIL. A STOP is **not sufficient** to widen W8.
- **C1.70 absent card, 10 / Off:** same key schedule and late HPD;
  selector 0, no observed upper request, START, STOP, AVC sync or MOV.
  First FHD job is already 3024 at 31.845025000 (FE 1 / dev 4);
  first complete 3024 store at 31.878395000 (FE 2 / dev 5).
  All 65 jobs use 3024; 128 complete stores; output 2 is 2880 from
  31.872 s. Host PASS. A successful START/STOP is **not necessary** for
  wide FHD preview. This arm does not show a 2016→3024 FHD transition.
- The two fresh `fields` controls above log jobs, stores and output
  geometry but omit `LAB_FIXTURE` / `LAB_W1`; do not borrow their
  per-generation IIP evidence from the archived denser observer. The
  older **unmarked** timing runs with STOP at 28.23 and 28.63 have
  shifted native STOP and ending sync but no W8-job or store coverage.
  They cannot establish where W8 widened.
- **28.5 s STOP, C1.70:** **PASS**; accepted START is unchanged and the
  guest closes a MOV. Native STOP moves +499.902496 ms, ending AVC
  sync +500.571320 ms, and the first wide job / first complete wide
  store each move only +68.034000 ms (to 31.922527000 / 31.955897000 s).
  90 narrow and 63 wide jobs. The tested onset is not a fixed delay
  from STOP or ending sync. **C1.62 decisive regression PASS:** unchanged
  START, closed MOV, 95 narrow and 55 wide jobs; STOP +499.828896 ms,
  ending sync +500.499976 ms, wide job +467.000000 ms, full store
  +466.986944 ms. Wide still follows ending sync. The C1.62 difference
  from the ending-sync displacement is about one FE interval, not the
  larger C1.70 contrast. Both hosts PASS.
- **32 s hold, both builds:** **BLOCKED** for measuring narrow FHD jobs
  during active recording past the baseline widening. On C1.70 / C1.62
  the last 2016 job is at 31.021069320 / 31.020473432, and stock STOP
  is reached at 31.600851016 / 31.600942520, before the actual 32.000 s
  REC edge. Each has 231 non-ending AVC syncs but no ending sync,
  extracted MOV or wide job by 34 s. Host PASS is not proof of movie
  closure or of active W8 at the target. No diagnosis of the earlier STOP.

**Interpretation:** active internal FHD recording uses the narrow W8
path despite effective HDMI depth 10, and the wide W8/display geometry
is observed when the 10-bit live-view path operates without active
recording. Do not equate the STOP return with immediate reconfiguration,
or the intended depth / picture style with a MIPU DMA format.
<a id="nikon-active-w8-native"></a>
## Cold native path, format gate and returned plane pairs

**New prediction.** If the two original configuration paths use
different gates despite the same HDMI selector, the low byte of
`cfg+AC` or the depth at `cfg+46C` should distinguish actual narrow
and wide constructors. Do not assign the separately supplied modes
6 and 7 to a cold frame. Three added read-only sites, runtime hex:

| Probe | C1.70 | C1.62 | Value before instruction |
| --- | --- | --- | --- |
| pool | 10266D00 | 10266BC4 | R4 frame + D (byte), config via +144 |
| w8_gate | 103087EE | 10307FB6 | R5 config, R4 object, R10 argument |
| w8 | 10308A46 | 1030820E | R4 + 18, 28 bytes before return |

`geometry` adds pool and return probes only. `layout` also samples
the constructor gate. Match each FHD gate and return by CPU and object
within a pool epoch. Config pointers rotate; the pool and constructor
do not necessarily reference the same config address. R10 = 0x1A at both, **not** the mode in the
frame. Require a preceding matching native Y/C address pair for
each FHD model store, not merely a pitch. This is a geometry and
address join, not a byte-ownership or image-freshness proof. Verify
complete writes to **both** distinct native pairs per epoch without
assuming a permanent ring number. In the 10/Off layout guests each
pair gets 77 narrow and 63 wide stores on C1.70, 79 and 68 on C1.62.

**Two separate layout guests, 10/Off.** At the pool, frame mode
**10 → 11** (decimal, considering only FHD epochs). In all measured
FHD gate calls, the word at +4 is zero, video bytes at +4D4 are
4/1/4, local +46C and live 16A5 remain 0. Low byte +AC changes
**1 → 5**. Returned tag/format changes **2/0 → 1/2**. The two
Y bases remain EDB82C00 and EF5A6A00; their C addresses change
EDDAEEC0 → EDEC5020 and EF7D2CC0 → EF8E8E20. Both Y and C
strides change. W1 pitch stays 1920; display output 2 changes to
2880 at 31.914 / 31.715 s respectively.

| Within-guest event (virtual s unless indicated) | C1.70 layout | C1.62 layout |
| --- | ---: | ---: |
| Mode 10 pool / first 2016 return | 25.680883728 / 25.681015512 | 25.680752808 / 25.680830536 |
| Native START / STOP | 25.934635272 / 28.000979360 | 25.933053000 / 28.000786512 |
| AVC end / last 2016 job | 28.303024184 / 28.417736552 | 28.401454944 / 28.517522440 |
| Mode 11 pool | 31.687208896 | 31.485910984 |
| First wide gate / return | 31.687276480 / 31.687319952 | 31.485981448 / 31.486025400 |
| First 3024 job (FE/dev) | 31.888717000 (79/83) | 31.700858000 (81/84) |
| First complete wide store (FE/dev) | 31.922087000 (80/84) | 31.734228000 (82/85) |
| Narrow / wide native returns | 162 / 134 | 166 / 146 |
| Narrow / wide model jobs | 78 / 64 | 80 / 69 |
| Narrow / wide ring stores | 154 / 126 | 158 / 136 |

On C1.70 an intervening mode 29 pool at 28.616991256 accompanies
non-FHD returns. No such intermediate pool is observed on C1.62
between those FHD epochs. Guest closure and extracted MOV verified
on both. Host QMP quit **FAIL** after VTIME-END on both. With
`geometry` alone the same two FHD modes and descriptor signatures
occur, with 78/65 and 81/69 jobs and first wide FE 79 and 82
respectively (C1.70 host FAIL on quit, C1.62 host PASS). These
are **not** the 75 narrow jobs in the original state observer.

**Immediate cause, not upstream policy.** On this path the original
constructor tests bit 2 at 10308894 / 1030805C, then depth at
1030889C / 10308064 when set. With the bit set and depth zero it
stores the wide tag and format. When the bit is clear, the depth
read is skipped: the observer samples it but this branch does not. The pitch calculation then multiplies
by 3/2 before 16-byte alignment. In a separate replay of the unmodified
constructor at 10308690 / 10307E58 with synthetic allocation and
config, hold the 4/1/4 video tuple, family 1, +4 zero and R2=0x1A.
At depth 0, changing **only** flags 1→5 gives 2016→3024 and 0→4
does likewise. At flags 5, changing only depth 0→1 restores 2016;
1/1 also gives 2016. Both masters **PASS**. No injected configuration
in any cold run. This isolates a sufficient input change at the
constructor, not the higher-level writer or the time it set bit 2.

**C1.70 layout, 8/Off negative control:** the low byte also changes
1→5 (first 5 observed at 31.634604464), but +46C and live 16A5 are
1. A single FHD pool mode 10; all 310 FHD returns, 150 jobs and
296 complete stores are narrow. Display and W1 pitch stay 1920.
Closed guest MOV; host QMP quit FAIL. Neither the change of flags
alone across depths nor recording STOP alone predicts wide output.

**First missing transition:** what writes bit 2 upstream of the
constructor, and when is that choice committed to the original IIP
channel-8 word? No hardware packing, sensor mode or internal 10-bit
AVC established.

[Follow-up: native lane origin](nikon-lane.md#nikon-lane-origin) now
identifies the writer and channel-8 commits in separate cold guests.
The blocking condition inside the long call remains open.

## Replay privately

Use the [fidelity capture recipe](nikon-fidelity.md#nikon-replay).
For the hold control, retain the original state flags and add
`--schedule stop_32` (or `--schedule half` for the shorter delay).
The two independent C1.70 controls use
`--observer fields --depth 8` or `--observer fields --medium absent`
with `LAB_BARS=1 LAB_BYTES=1` only. For each native guest keep the
marked state environment, change only `--observer` to `geometry` or
`layout`; the extra layout contrast changes `--depth` to 8. Use a
fresh directory and a sibling log per capture. Do not publish run logs,
masters, scene, frames or card images.

```sh
"$py" -B scripts/check_nikon_w8_transition.py "$direct" --master "$M170" --expect-post-stop
"$py" -B scripts/check_nikon_w8_transition.py "$reg" --master "$M162" --expect-post-stop
"$py" -B scripts/check_nikon_w8_transition.py "$direct" --master "$M170" --delayed "$hold170"
"$py" -B scripts/check_nikon_w8_transition.py "$reg" --master "$M162" --delayed "$hold162"
"$py" -B scripts/check_nikon_w8_transition.py "$direct" --master "$M170" --delayed "$half170"
"$py" -B scripts/check_nikon_w8_transition.py "$reg" --master "$M162" --delayed "$half162"
"$py" -B scripts/check_nikon_w8_transition.py "$eight" --master "$M170"
"$py" -B scripts/check_nikon_w8_transition.py "$absent" --master "$M170"
"$py" -B scripts/check_nikon_w8_transition.py "$geometry170" --master "$M170" --expect-post-stop
"$py" -B scripts/check_nikon_w8_transition.py "$geometry162" --master "$M162" --expect-post-stop
"$py" -B scripts/check_nikon_w8_transition.py "$layout170" --master "$M170" --expect-post-stop
"$py" -B scripts/check_nikon_w8_transition.py "$layout162" --master "$M162" --expect-post-stop
"$py" -B scripts/check_nikon_w8_transition.py "$layout8" --master "$M170" --expect-narrow-control
"$py" -B scripts/check_nikon_packing.py --master-170 "$M170" --master-162 "$M162"
"$py" -B -m unittest discover -s tests -p test_nikon_w8_transition.py
```

<!-- research-graph -->
```json
{
  "id":"exp.nikon-active-w8",
  "label":"Same-guest active W8 geometry, stock recording and preview controls",
  "anchor":"nikon-active-w8",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_w8_transition.py","scripts/check_nikon_fidelity.py","scripts/run_nikon_ddc.py","scripts/check_nikon_packing.py"],
  "conditions":"Cold synthetic FHD30/Off fixture with classified late HDMI, stock START and STOP, per-guest timestamped state, modeled jobs and stores.",
  "limits":"Observer-sensitive phase. Pool epochs, not continuous config identities. No upstream bit writer, hardware packing or internal 10-bit recording established.",
  "nodes":[
    {"id":"condition.nikon-active-w8","label":"Native event breakpoints and QEMU model callbacks in the same cold guest; synthetic DDC, FE, media, clocks and model encoder."},
    {"id":"claim.nikon-active-w8","label":"In normal marked 10-bit-request Off runs, active internal recording does not widen W8; W8 and display geometry first widen after STOP and ending AVC sync.","anchor":"nikon-active-w8-result","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-active-w8-selector","label":"The effective HDMI selector by itself sets the active W8 pitch during FHD recording.","anchor":"nikon-active-w8-result","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-active-w8-stop","label":"An accepted START followed by stock STOP is required for a wide FHD job and complete W8 row stores.","anchor":"nikon-active-w8-controls","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-active-w8-delay","label":"The wide W8 job begins a fixed virtual-time delay after stock STOP or ending AVC sync in the matched schedules.","anchor":"nikon-active-w8-controls","builds":["C1.70"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-active-w8-gate","label":"In the cold 10/Off FHD constructor, frame modes 10 and 11 bracket a flags change 1 to 5 at depth 0. Toggling bit 2 alone selects the wide descriptor in separate original-code replays.","anchor":"nikon-active-w8-native","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-active-w8-arbitration","label":"What upstream writer sets config bit 2 at +AC and when is the channel-8 format committed in the cold guest?","anchor":"nikon-active-w8-native","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-active-w8","depends_on","claim.nikon-cold-join"],
    ["claim.nikon-active-w8","depends_on","claim.nikon-read-scope"],
    ["claim.nikon-active-w8","limited_by","condition.nikon-active-w8"],
    ["claim.nikon-active-w8-selector","limited_by","condition.nikon-active-w8"],
    ["claim.nikon-active-w8-stop","limited_by","condition.nikon-active-w8"],
    ["claim.nikon-active-w8-delay","limited_by","condition.nikon-active-w8"],
    ["claim.nikon-active-w8-gate","depends_on","claim.nikon-active-w8"],
    ["claim.nikon-active-w8-gate","limited_by","condition.nikon-active-w8"],
    ["question.nikon-active-w8-arbitration","depends_on","claim.nikon-active-w8-gate"],
    ["question.nikon-active-w8-arbitration","depends_on","claim.nikon-packing"]
  ]
}
```
