# W3 after a write: reuse, read order and the missing release

17 December 2026 · base `fecdbb9` · [Decision](../safety/STATUS.md):
**hardware NO-GO**. Offline model and host replay only.

<a id="w3-question"></a>
## Question and predictions

The [earlier paired sinks](safety-surface-lifetime.md#surface-write-order)
isolated a W6 write into W3 in a supplied layout, without a guest pixel
reader. Does it also happen in the full guests? The same mechanism
needs a committed W6 transaction at an overlapping address. Conversely,
if every later output that reuses a W3 base replaces both planes, Y
and C should have the same first subsequent writer. If not, a reader
might encounter different generations. A reprogrammed pointer or a
matching tag is not evidence that a buffer was released.

<a id="w3-method"></a>
## Inputs and scope

[Provenance](mipu-avc-frame-identity.md#inputs-and-method) ·
[legacy row fixtures](avc-w8-row-selection.md#row-method) ·
[runner](../../scripts/check_safety_w3_last_read.py) ·
[public tests](../../tests/test_safety_w3_last_read.py) ·
[reduced results](safety-w3-last-read.json).
Original little-endian ARM/Thumb masters, runtime base `10020000`.
Re-hash each master at **file offset** `20000` in its virtual flash.
Other addresses below are model addresses in hex; byte counts are decimal.

| Build | Module / SHA-256 | Checks |
| --- | --- | --- |
| C1.70 | `eg1850_mas_01700` · `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | Four original row captures; new journal on ordinary-probe `mixed` |
| C1.62 | `eg1850_mas_0162a` · `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | Two original plain phase controls; new journal on check162 |

`static`, `emulated` · Arne Baeyens' qemu-expeed main
[`663416a2`, iip_model.c](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/iip_model.c)
(`ev_window`, `iip_out_run`, `iip_model_resample`, `resample_plane`).
Use the [existing scheduled-row and telemetry patches](avc-w8-row-selection.md#row-method).
Recheck each original capture separately, including programmed rows, FE,
MIPU, W1, actual AVC reads, FAT chains, file and decoded pictures. Never
join one guest's transaction to another's generation.

<a id="w3-reuse"></a>
## First subsequent writer in six full guests

**PASS**, both builds. In the complete selected case blocks, including
preview before and after the marked renders, all **5,430** `RS take` rows
have W6 zero, and no `RS out` is for W6. The earlier W6 mechanism is
**not observed** here. These guests even use the former W6 bases
`CFDD2200`, `CFF54400` and `D00D6600` for W2/3/4/5. Address alone
does not identify the writer. The supplied layout used a 1920×1080 W3;
the active width and height in these marked windows differ.

Restrict geometry and the next-write census to the **384** complete
scheduled channel-0 turns between first and last marked FE render.
Cross-check `PX path` with transfer status, successful byte count and
half-open envelope in `RS out`. The two active spans follow from each
output's base, pitches, dimensions and the pinned row loops, not from
the envelope alone. MIPU's two observed destinations are disjoint from
these active W3 spans.

| Output | Y bytes | C offset from Y | C bytes |
| --- | ---: | ---: | ---: |
| W3 | 589,824 | 1,233,920 | 294,912 |
| W4 | 589,824 | 790,528 | 294,912 |
| W2 | 2,073,600 | 3,389,696 | 1,036,800 |

A W3 base at least `80000000` and 128-byte aligned is present on
293 turns. On **13** the W8 word fails that address test and no W3
transfer follows. On these six traces, and **only** as a predictor in
them, both tests passing identifies exactly the 280 W3 transfers.
Neither test establishes ownership. Inspect all later IIP outputs in
order for the first touch of each active W3 plane, allowing different
bases, widths, gaps and partial intersections.

| Run | W3 writes | W2 first | W3 first | W4 first | No later touch in window |
| --- | ---: | ---: | ---: | ---: | ---: |
| C1.70 good | 46 | 8 | 30 | 2 | 6 |
| C1.70 complement | 47 | 10 | 30 | 1 | 6 |
| C1.70 mixed | 49 | 10 | 31 | 1 | 7 |
| C1.70 unshifted | 46 | 8 | 29 | 3 | 6 |
| C1.62 check162 | 46 | 6 | 34 | 0 | 6 |
| C1.62 base162 | 46 | 6 | 34 | 0 | 6 |

**Refuted** on C1.70: a new writer at the same base must replace both
active planes. In all four runs W3 turn 4 (T4) writes at `ED7FAC00`.
W4 T7 replaces its Y interval. W4 C is entirely inside W3's 644,096-byte
gap. No logged output touches W3 C until W3 T16. In contrast, W2 Y spans
both old active planes on all 48 first W2 touches across the two builds.
This is reuse of addresses, not proof of an invalid overwrite.

**Earlier source control.** The 4 MiB watch starting at `CFF54400`
has **no** overlapping W3 destination in the marked window. Yet
[the byte observer](avc-w8-input-bytes.md#input-result) matches 2,706,637
byte accesses to W3 and 2,636,469 to W4 there on C1.70 T5 (mixed: T13).
Earlier overlapping W3 output envelopes are channel 1, before the marked
sequence. The retained shadow therefore cannot identify a marked W3
write. It does not uniquely identify a preview generation either. These
are access counts, not counts of distinct bytes.

<a id="w3-reads"></a>
## Which W3 generations a later reader actually reaches

**Prediction.** If each evaluation reads at most one marked W3 output,
clipping all its reads to surviving W3 intervals must identify at most
one source turn. Distinct content digests
and two different surviving sources in the same call would refute it.
This test does **not** presume these outputs represent sensor frames.

`emulated` · Repeat C1.70 `mixed` (ordinary probe) first, then C1.62
`check162` (plain control). Both use the old diagnostic +38 ms first
encoder tick. T is a local live-view turn starting at 1, not a sensor
frame or an allocation epoch. The two also differ in probe use. For each
run, require the same full selected-case `RS`/`PX`/`BY` event digest,
movie and row results as the corresponding earlier capture. Rebuild
the chronology from the **new** run alone.

* During `iip_out_run` with active byte sampling (channel 0, no sweep,
  2014×1130 live develop), log each model address-space read and write
  with its return code. This includes short reads; rejected addresses
  that never reach the address-space store are not transactions. Hash
  all successful W3 write payloads in callback order within each turn.
* Check every write against the row addresses and lengths of the selected
  path, including W1/2/4. Attribute a read **only** by its intersection
  with still-surviving W3 bytes in this journal. Remove an overwritten
  range immediately, retaining any untouched remainder. Check the first
  later write independently against the active-plane census above.
* Count traffic and the union of touched bytes separately. Check the
  original `BY mem` consumer totals (reads ≥64 bytes through W1) and,
  where both instruments cover a marked W3 hit, its shadow byte count.
  A nonzero shadow outside the marked source set is **not** a new source.
  Journal attribution is by address and order; it cannot detect an
  omitted writer or prove the payload returned by every read.

| Guest | Records / writes / short reads | Distinct W3 hashes | W3 outputs with a later read | Both active planes fully covered | Reader calls reaching two W3 outputs / all reaching W3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| C1.70 mixed | 5,204,603 / 282,636 / 265,879 | 49 / 49 | 26 | 17 | 19 / 24 |
| C1.62 check162 | 5,288,837 / 287,496 / 270,157 | 46 / 46 | 25 | 14 | 17 / 22 |

All journal returns were successful. The other nine touched W3 outputs
on C1.70 each expose only 589,240 Y and 294,620 C **distinct** bytes to
these readers. Across all 26 outputs there are 57,602,491 byte accesses
with repetition. A read of part of the pair does not establish a read
of the full image.

### C1.70 split control and two-source counterexample

**No torn read demonstrated.** T4 writes `ED7FAC00` Y and `ED928000` C.
T5 W1 is the last observed reader of both before reuse. Count **all**
reads in the open interval between the two first replacements, even
those of already replaced Y: none touches either of those active spans.
Times are virtual nanoseconds. Indices start at 1 in the full interleaved
journal, not within a turn; a shared timestamp does not fix order.

| T4 plane | Last own write T4 | Last observed read T5, 26,071,089,056 ns | First later write |
| --- | ---: | ---: | --- |
| Y | #333008 | #358403 | #587900 W4 T7, 26,151,093,504 ns |
| C | #333296 | #390886 | #1259208 W3 T16, 26,511,113,520 ns |

**Single-source prediction refuted.** T25 W3 reads surviving intervals
of T15 at `ED2AEC00` (830,200 Y and 416,470 C byte accesses) **and**
T20 at `ED472C00` (908,059 Y and 548,910 C). These are different bases
and different W3 hashes. T15 was written at 26,471,111,296 ns, last read
at 26,871,133,536 ns (T25), and next written at 26,951,137,984 ns (T27).
T20 is read again at T26. This is a multi-source evaluation, **not**
a proven stale dereference, a read of the split T4 pair, or proof
that every read affected the encoded image.

| Turn of the W1 used by an [actual AVC read](avc-w8-row-selection.md#row-result) | Reader call in that turn | Earlier W3 turns | W3 counts, journal / byte shadow |
| --- | --- | --- | ---: |
| T25 | W3, then W1 uses cache | T15 + T20 | 2,703,639 / 2,703,639 |
| T37 | W3, then W1 uses cache | T27 + T32 | 2,703,639 / 2,703,639 |
| T49 | W1 directly | T39 + T44 | 2,703,639 / 2,703,639 |
| T61 | W1 directly | T51 + T56 | 2,703,639 / 2,703,639 |

### C1.62 decisive control

**PASS**, independent master and journal. The T25 reader is W3;
T37, T49 and T61 use W1 directly. All four calls again reach W3 outputs
from ten and five turns earlier, with the same access counts per plane
as T25 above. But the two bases are now `ED0EAC00` and `ED2AEC00`.
For T15, Y/C are last observed at #1954339 / #1986822 (T25) and
first replaced at #2178938 / #2179514 (T27). Its T15/T25/T27 timestamps
are identical to the C1.70 example. The 25 observed W3 outputs account
for 52,405,512 byte accesses. Eleven have partial coverage (589,240
and 294,620 bytes); none shows the T4 split from C1.70.

**Negative control.** The older observer requires the selected W8
**base** to be one of its four watches. `ED0EAC00` is not. At T25
it counts zero W3 bytes and 5,343,538 bytes outside coverage. That zero
cannot refute the two earlier W3 intersections. T14, T26, T38, T50 and
T62 do have a matching watch: all five give 2,703,639 W3 byte accesses
in each instrument. Do not transfer this shadow result back a turn
or treat the other four calls as byte-verified.

<a id="w3-limits"></a>
## What remains blocked

`unverified` · Access spans are not heap extents. Neither an allocation
record nor a release event appears here. The selected callbacks do not
cover every IIP evaluation, CPU load, non-IIP bus master or post-roll
consumer. No absent read proves that a surface is free. Rewriting W3
addresses is observable; the legality of reuse is **BLOCKED**. The
earlier partial model's W6 alias is neither generalized nor retracted.
Next: correlate one allocator-issued pair and its return with the last
access of every implicated reader across the same measured reuse.

## Reproduction

Use the [existing offline isolation](avc-w8-full-movie.md#full-fixture),
[original six runs](avc-w8-row-selection.md#row-replay) and a separate
build with the [journal patch](../../patches/iip-663416a2-w3-reads.patch)
after `selection` ([GPL-2.0-or-later](../../patches/COPYING)). The new
hook does not change a guest word, add a pixel read, or alter an IIP
result. Host-side I/O costs can still affect scheduling.
Use fresh directories; journal creation is exclusive. Host analysis:
macOS arm64, Python 3.9.6, FFmpeg 6.0 and FFprobe 4.4-tessus.

The instrumented emulator SHA-256 was
`35866bf0a77b2c7154aab6090aea120d4853e20873b8362254e498fbc03f8b85`.
Use the [two existing capture functions](avc-w8-row-selection.md#row-replay)
with the isolated guest's writable run mount. `LAB_READS` must resolve
to `runs/reads.bin` in the corresponding host output root. Apply the
same isolation, no devices or shared state between guests.

```sh
# Isolated model sessions, with distinct fresh roots and the patched binary.
export LAB_BYTES=1 LAB_ROWS=1
out="$mixed"; mkdir -p "$out/runs"; export LAB_READS="$out/runs/reads.bin"
capture_bars mixed 1 late ordinary
out="$check162"; mkdir -p "$out/runs"; export LAB_READS="$out/runs/reads.bin"
capture_bars_162 check162 late

# Host: $old is the original six-run root.
"$py" scripts/check_safety_w3_last_read.py --root "$old" --mixed "$mixed" --check162 "$check162"
"$py" scripts/check_safety_w3_last_read.py
"$py" -m unittest discover -s tests -p test_safety_w3_last_read.py
```

Journal format: little-endian `<QQIIII` (virtual ns, address, length,
result, turn, output window with bit 31 for stores). Each `WR3` line
contains the turn and SHA-256 of concatenated W3 row payloads.
`hash_chain` hashes the ASCII hexadecimal digests in order.
`log_events` hashes the three original event families joined by LF
without the final newline.

Reduced JSON: `first` counts W2, W3, W4 and no later touch in that order.
`split` is [source turn, Y replacement turn, C replacement turn, Y base].
`turn_ns` starts at T1. Each `ledger` row is [turn, Y base, digest, Y, C];
each plane is [traffic, distinct bytes, first read index / turn, last
read index / turn / output, first replacement index / turn / output,
own completion index]. Slashes separate fields. Missing observations
are null. `reads` is [turn, output, W3 source turn, Y traffic, C traffic];
`by` is [turn, journal count, shadow count]. `split_reads` counts Y and C
traffic strictly between first replacement writes for each split source.

**Checks.** Both private replays and the ten public tests pass. Swapping
a same-time store and read changes which generation is encountered.
Partial intersections survive, writes confined to padding do not count,
and altered status, order, width, digest, coverage, shadow count and
missing records fail the corresponding checks. Public validation exercises
only reduced relationships and synthetic controls. Private replay also
verifies the underlying logs, media,
journal, order and overlapping spans; `--json` prints observations.
Fingerprints are not independent authentication of a capture.

<details>
<summary>Evidence graph — active W3 spans, not allocator ownership</summary>

<!-- research-graph -->
```json
{
  "id":"exp.safety-w3-last-read",
  "label":"Safety: full-guest W3 reuse by plane and last observed IIP reads",
  "anchor":"w3-question",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_safety_w3_last_read.py","scripts/check_w8_row_selection.py","scripts/check_w8_input_bytes.py","scripts/check_w8_pixel_audit.py","scripts/check_w8_full_movie.py","scripts/w8_recorded_mov.py","scripts/run_w8_full_movie.py"],
  "conditions":"Re-read six full-guest row captures. Additional scheduled IIP bus journal and W3 payload digests on a separate build.",
  "limits":"No allocation bounds, release, all-master coverage, physical timing or actual W6 write in these guests.",
  "nodes":[
    {"id":"condition.safety-w3-bounds","label":"The journal covers only scheduled channel-0 live output calls. Address ranges describe active payload, not allocations.","anchor":"w3-limits"},
    {"id":"claim.safety-w3-full","label":"In six selected full guest blocks no W6 output is logged. W2 Y is the first later write to both W3 planes in 48 cases.","anchor":"w3-reuse","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-w3-together","label":"A later same-base write always replaces both W3 planes. W4 can replace Y while leaving C untouched.","builds":["C1.70"],"anchor":"w3-reuse","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.safety-w3-read","label":"A single selected output call reads surviving intervals of two earlier marked W3 outputs at different bases, including T15 and T20 at T25.","anchor":"w3-reads","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-w3-watch","label":"A zero W3 shadow count excludes later reads of marked W3 intervals. The selected base can be outside the watch list.","builds":["C1.62"],"anchor":"w3-reads","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"question.safety-w3-lease","label":"Which allocator return and cross-engine final reads bound reuse of this exact W3 pair?","anchor":"w3-limits","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.safety-w3-last-read","depends_on","exp.avc-w8-row-selection"],
    ["exp.safety-w3-last-read","depends_on","exp.safety-surface-lifetime"],
    ["claim.safety-w3-full","limited_by","condition.safety-w3-bounds"],
    ["claim.safety-w3-together","depends_on","claim.safety-w3-full"],
    ["claim.safety-w3-read","limited_by","condition.safety-w3-bounds"],
    ["claim.safety-w3-watch","depends_on","claim.safety-w3-read"],
    ["claim.safety-w3-watch","limited_by","condition.safety-w3-bounds"],
    ["question.safety-w3-lease","depends_on","claim.safety-w3-read"]
  ]
}
```
</details>
