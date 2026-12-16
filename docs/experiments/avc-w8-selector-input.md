# Two native exits produce the same later gate byte

16 December 2026 · Z6 II · C1.70 primary, C1.62 confirmation · offline.
[Prior result](avc-w8-selector.md#selector-later) ·
[Ordered observations](avc-w8-selector-input.json) · [Hardware boundary](../safety/STATUS.md).

<a id="input-question"></a>
## Question and prediction

Does the later record carry `+44=1` because its source never changes?
If so, all four records should take the same exit. Instead, compare the
first and later calls with the **same saved request** and remove the timed
movie controls in a separate guest. Watch the original stores and follow
each record to the comparison; a return value alone cannot identify its
destination.

<a id="input-method"></a>
## Fixture and scope

Base `2ac84de`, plus the [runner](../../scripts/run_w8_selector_input.py)
and [checker](../../scripts/check_w8_selector_input.py) in this change.
[Stock extraction and hashes](mipu-avc-frame-identity.md#inputs-and-method);
ARM Thumb runtime hex at `10020000` unless marked file offset. Both
masters were hashed independently. The [previous launcher](avc-w8-selector.md#selector-fixture)
checks the synthetic board mapping, settings descriptors and upstream
tools. Same single-master, synthetic scene, journal, card and board
replies, qemu-expeed `main` at
[663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975),
byte-traced bars model, default clock. No live register, property, branch
or function replacement by these probes. No devices or network.

| Guest observation | Master / bytes / SHA-256 | Inputs | Result |
| --- | --- | --- | --- |
| C1.70 record | `eg1850_mas_01700` / 38,750,138 / `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | `v@20,r@25,r@28` | PASS, four records |
| C1.70 still | same verified master and saved `126E=1` | no timed keys | PASS, first record only |
| C1.62 confirm | `eg1850_mas_0162a` / 38,637,882 / `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | `v@20,r@25,r@28` | PASS, four records |

<a id="input-path"></a>
## From the event store to the comparison

`static`, `emulated` · **Supported:** the fallback, not the direct call,
produced the observed result. The second and subsequent records do not
take the first record's early exit. This refutes the unchanged-input
explanation, not the [previous zero append](avc-w8-selector.md#selector-rule).

| Landmark | C1.70 | C1.62 |
| --- | --- | --- |
| Event table branch / byte store | `104ACCCC / 104ACD7C` | `10637614 / 106376C4` |
| Status byte / getter | `C181C9C4 / 104AC1A6` | `C181C764 / 10636AEE` |
| Caller / dispatcher / builder | `10632CA8 / 106BF4E8 / 106BF32A` | `1063490C / 106C2204 / 106C2046` |
| Direct / fallback call sites | `106BF39E / 106BF3A6` | `106C20BA / 106C20C2` |
| Fallback / eligibility / status test | `106327CE / 106351C2 / 10635176` | `10634432 / 10639746 / 106396FA` |
| `3300 / 168C / 126D` cells | `C256142C / C253DAB8 / C25730E4` | `C255E780 / C253AE10 / C2570438` |
| Table call / byte load | `106327EC / 104DFA96` | `10634450 / 104DC1A6` |
| Decision / store 1 / store 0 | `106BF3AA / 106BF3B8 / 106BF3BE` | `106C20C6 / 106C20D4 / 106C20DA` |

1. The original rule sees `[0,1,0,1,0,0]` once, followed by profile 0.
   The status write watchpoint observes the store's next PC, event in R9,
   address in R7, R0 and memory. The table indexes `event − 04100001`.
   Event `0410000B` writes 1; after the first comparison `0410000D`
   writes 2. These are guest event numbers, **not** identified connectors
   or key presses.
2. On each call the `3300` word and its test result are zero. The first
   branch skips the direct producer and calls the fallback with 3. Both
   observed status bytes pass its initial test. The next steps differ:

| Observation | First record | Later three in each recording guest |
| --- | --- | --- |
| Status / test result | 1 / 1 | 2 / 1 |
| `168C` word and getter / eligibility | 0 / 0 | 1 / 1 |
| `126D` word and getter | not reached here | 1 |
| Table predicate byte / fetch return | not reached here | 2 / 0 |
| Fallback return / stored `+44` | 0 / 1 | 0 / 1 |

3. The later `126D` low byte 1 passes the initial range check (0 or 1).
   The lookup clears four outputs, then the resolver compares a byte
   with **1**. The observed **2** returns zero before the
   table is built. The caller exits on the failed lookup **before** its
   separate test of the low byte of `126D` for zero. Thus `126D=1` is
   not the first observed rejection. The second output word remains zero.
   On each master the literal load at `104DFA8C / 104DC19C` yields
   `C18080A0`; subtract `38`, then load at `+1C`. The resulting pointer
   slot `C1808084` has the same address but different contents:

| Build | CRT file offset + slot offset | Static pointer = live slot = live R0 | Read at `+2D4` |
| --- | --- | --- | --- |
| C1.70 | `2381C14 + 8084` | `C1D0D0BC` | `C1D0D390 = 2` |
| C1.62 | `23691D4 + 8084` | `C1D0A63C` | `C1D0A910 = 2` |

4. Only a fallback result **equal to 1** would select the zero store.
   Each actual zero selects the one store. At the common post-store
   probe the same record pointer reads back 1. Its `+44,+45,+50` bytes reach both
   original callees as `1,0,0`; the final comparison sees
   `40000113=1` and input 1. The checker binds saved return addresses
   through the nested predicates and follows pointers **within** calls;
   a reused stack address does not identify a new generation.

<a id="input-control"></a>
## Negative control and boundaries

C1.70 with no timed controls still has both status writes and the first
record, **not** the later three, their table calls, START or STOP. Thus
status 2 alone does not establish a later lookup. In the recording runs
three records precede START and one follows STOP. This contrast removes
the lever and both record presses together; it does not identify which
individual input caused a transition. No `+44=0`, second target rule,
different transfer curve or physical behavior was observed.

**Host result, separate from guest evidence: FAIL for all three
wrappers.** After the 34 s virtual endpoint and `VTIME-END`, the pinned
launcher saw a connection reset while waiting for the QMP quit reply.
No `run.json`, launcher extraction or clean teardown is claimed. Both
recording logs report blocked re-entrant XDMAC I/O. The model also
**refused** a 1,024-byte IIP write at `C2D19300` (C1.70, 31.151 s) and
`C2D0BE80` (C1.62, 30.471 s), not completed writes. An independent
C1.70 recording replay reproduced all 77 events byte for byte and the
same host failure **without** the IIP warning. No cause of the QMP
failure is established. Instrumentation and model timing remain
limitations. The event check by itself says nothing about the movie.

| Original events.jsonl | Rows | SHA-256 |
| --- | ---: | --- |
| C1.70 record | 77 | `ced3ae5eeac1fcdfa96ddeab20146c42a8dbb49b4fe1b6e2be906ea956bae90b` |
| C1.70 still | 18 | `78e837b1a71875cc2ece187f810651a919d4756968709124704f997c603be79f` |
| C1.62 confirm | 77 | `3ae83a50cca4cadc8f066bd0caaf8f3c443f1ea810c882f46577d4fe0af27f58` |

**Next:** identify the original producer of the `+2D4` byte and test
whether any original input changes the observed return and the later
comparison. A different byte alone would not satisfy all downstream
tests. No hardware action is implied.

<a id="input-media"></a>
## Separate readback of these same two recording images

Does a failed QMP quit imply no readable movie? **Refuted** for both
images. Read the cards **after** exit, without mounting or changing
them. The two FAT copies agree within each image, the complete cluster
chain matches the external copy byte for byte, and both files pass
[the container and decoder checks](avc-w8-full-movie.md#full-closure).
The no-keys image has no MOV in its directory listing. This does not
reconstruct the missing host result or prove which guest close calls ran.

| Guest | MOV bytes | SHA-256 |
| --- | ---: | --- |
| C1.70 record | 24,069,198 | `904ee75cdf19142dc17e853f8b536abfb84517819c4a378f2b09c309343f7042` |
| C1.62 confirm | 16,276,561 | `9d44d97a2f435d6e1e25fb1cbc24af7e6dfb0f9f295b4beda3ad419cdbdba54a` |

Both have 51 coded samples, 50 presented (sample 1 edited out),
46 all-skip P pictures, 97,920 audio sample frames and the earlier
timing limitations: 17 samples covered by `ctts`, 1,000 ticks overhang.
Pair actual reads **by ordinal** with IDRs 1/13/25/37/49; verify both
Y and interleaved chroma hashes against the coded planes. FFmpeg
independently decodes with and without edits. A skip is not another
scene observation.

* **C1.70:** all five reads and IDRs have zero bytes throughout the
  active Y, Cb and Cr planes, **not** neutral black. No earlier scheduled
  range among 217 logged W1–W4 paths overlaps either active plane.
  The first W1 to each pair is 37 virtual ms **later** (turns
  13/25/37/49/61; 60 W1 writes total), with different bytes.
* **C1.62:** among 230 paths and 63 W1 writes, the sole preceding
  overlapping path per read is W1 at −284 ms (4/16/28/40/52). Both
  hashes match. The [existing marker test](avc-w8-pixel-audit.md#bar-clock)
  rejects all five. Post hoc, the eight Y taps are 2 or 57, with
  positions of 57 spelling those same turn numbers low bit first.
  No threshold was changed. That association is not independent
  validation of scene identity, freshness or a tone curve.

These are **scheduled** paths, not a census of other writers.
Neither build establishes effective N-Log. The old pixel audit is
specific to its own captures: here some C1.70 RAW-to-W1 gaps are
36 ms, and C1.62 W1 turns 6 and 17 repeat a Y hash. Do not relax
the old fixture or conflate these recordings with it. The separate
check tests the observed paths, reads and media, not RAW uniqueness.

<a id="input-replay"></a>
## Reproduce

Public checks used arm64 macOS Python 3.9.6 and Capstone distribution
5.0.9. For fresh guests use the [pinned Linux model](avc-w8-input-bytes.md#input-method)
in isolation, one at a time; `out` is a new private absolute directory,
`vendor` the read-only checkout. Preserve combined logs even on failure.

```sh
python3 -B scripts/check_w8_selector_input.py
python3 -B -m unittest discover -s tests -p test_w8_selector_input.py
python3 -B scripts/check_w8_selector_input.py --master-170 "$master170" --master-162 "$master162"

unset LAB_LATE_CLOCK
export LAB_BARS=1 LAB_BYTES=1
python3 -Bu scripts/run_w8_selector_input.py "$master170" "$vendor" "$out/record" >"$out/record.log" 2>&1
python3 -Bu scripts/run_w8_selector_input.py "$master170" "$vendor" "$out/still" --still >"$out/still.log" 2>&1
python3 -Bu scripts/run_w8_selector_input.py "$master162" "$vendor" "$out/confirm" --build C1.62 >"$out/confirm.log" 2>&1
python3 -B scripts/check_w8_selector_input.py --root "$out"
```

The checker reads the mapped master and complete ordered event log, and
compares with runner metadata or, **only for the post-end reset**, checks
the case, keys, virtual endpoints, QMP stack frames and terminal
exception in the log.
It reports such a host failure separately. The public JSON contains
guest observations, not a reconstruction of missing host metadata.
`--json` prints validated observations instead of comparing to the public
file. [Mutation tests](../../tests/test_w8_selector_input.py) edit public
observations only, never the guest.

For the original post-end failures, use mtools with the source volume
read-only and a fresh destination. The [readback checker](../../scripts/check_w8_selector_media.py)
rechecks the actual event records and failed quits, not just filenames.
Its output lists previous/following W1 as turn, signed write-minus-read
ms and both-hash equality. This is a regression for the two observed
recordings, not a general validation of every fresh guest.

```sh
movies=$(mktemp -d)
for arm in record/nlog_requested confirm/record; do
  mcopy -n -i "$out/$arm/card.img@@4194304" ::/DCIM/100NZ6_2/DSC_0001.MOV "$movies/${arm%/*}.MOV"
done
mdir -b -/ -i "$out/still/nlog_requested/card.img@@4194304" ::
python3 -B scripts/check_w8_selector_media.py "$out" "$movies"
python3 -B -m unittest discover -s tests -p test_w8_selector_media.py
```

<details>
<summary>Evidence graph — later input, not a changed selector</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-w8-selector-input",
  "label":"Full guest: two original paths to the same later +44 byte",
  "anchor":"input-question",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_w8_selector_input.py","scripts/run_w8_selector_input.py","scripts/check_w8_selector.py","scripts/run_w8_selector.py","scripts/run_w8_full_movie.py","scripts/check_w8_selector_media.py","scripts/check_w8_full_movie.py","scripts/check_w8_pixel_audit.py","scripts/w8_recorded_mov.py"],
  "conditions":"Guest observations through virtual 34 s, saved 126E=1, recorded inputs and C1.70 no-timed-keys control. Static checks use independently hashed masters.",
  "limits":"Guest observations PASS. Separate post-exit card readback PASS. Host QMP quit FAIL after VTIME-END. No changed gate, repeat rule, proven close path, fresh scene, connector identity or hardware inference.",
  "nodes":[
    {"id":"condition.avc-w8-input-scope","label":"Original guest probes and synthetic inputs only. No causal inference from event numbers to hardware. Host failures and post-exit media checks are tracked separately.","anchor":"input-control"},
    {"id":"condition.avc-w8-input-media","label":"Original two cards and scheduled PX paths, not every writer. Readable media cannot establish clean host teardown, a guest close sequence or current source pixels.","anchor":"input-media"},
    {"id":"claim.avc-w8-input-media","label":"The failed post-end QMP quits did not preclude readable 51-sample movies on the two virtual cards. Both direct and FFmpeg checks pass with the known timing defects.","anchor":"input-media","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-input-empty","builds":["C1.70"],"label":"All five IDR reads and coded planes are zero. No earlier logged path overlaps; W1 first writes each pair 37 virtual ms later.","anchor":"input-media","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-input-earlier","builds":["C1.62"],"label":"All five IDR reads match W1 from 284 virtual ms earlier. The 2 and 57 taps fail the existing marker test.","anchor":"input-media","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"object.avc-w8-input-predicate","label":"Byte compared with 1 before the table can be built","anchor":"input-path","space":"runtime-ram","addresses":{"C1.70":"0xC1D0D390","C1.62":"0xC1D0A910"}},
    {"id":"claim.avc-w8-input-source","label":"3300=0 selects the fallback. It exits first on 168C=0, later on a table fetch rejected by byte 2, before the subsequent rejection of a nonzero 126D low byte. Both return zero and store +44=1.","anchor":"input-path","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-input-control","builds":["C1.70"],"label":"With no timed keys the same status events 0410000B and 0410000D still write 1 then 2, but only the first input reaches the comparison and no table lookup occurs on this path.","anchor":"input-control","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"question.avc-w8-input-predicate","label":"What produces the observed +2D4 byte, and can original inputs lead to a different lookup result and later comparison?","anchor":"input-control","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-w8-selector-input","depends_on","exp.avc-w8-selector"],
    ["claim.avc-w8-input-media","depends_on","claim.avc-w8-full-closure"],
    ["claim.avc-w8-input-media","limited_by","condition.avc-w8-input-media"],
    ["claim.avc-w8-input-empty","depends_on","claim.avc-w8-input-media"],
    ["claim.avc-w8-input-empty","depends_on","claim.avc-w8-plane-read"],
    ["claim.avc-w8-input-empty","limited_by","condition.avc-w8-input-media"],
    ["claim.avc-w8-input-earlier","depends_on","claim.avc-w8-input-media"],
    ["claim.avc-w8-input-earlier","limited_by","condition.avc-w8-input-media"],
    ["claim.avc-w8-input-source","depends_on","question.avc-w8-selector-source"],
    ["claim.avc-w8-input-source","depends_on","object.avc-w8-input-predicate"],
    ["claim.avc-w8-input-source","limited_by","condition.avc-w8-input-scope"],
    ["claim.avc-w8-input-control","depends_on","claim.avc-w8-input-source"],
    ["claim.avc-w8-input-control","limited_by","condition.avc-w8-input-scope"],
    ["question.avc-w8-input-predicate","depends_on","claim.avc-w8-input-source"],
    ["question.avc-w8-input-predicate","limited_by","condition.avc-w8-input-scope"]
  ]
}
```

</details>
