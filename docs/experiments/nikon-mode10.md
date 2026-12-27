<a id="nikon-mode10"></a>
# Stage 40 · Does recording mode 10 receive log pixels?

**Recheck PASS on both builds; two visible log sources FAIL.** Decimal
10 is a graph, not bit depth. There are **zero confirmed mode-10 log
sources** in the closed movies below. The one visible log source in
[162R](nikon-display-frames.md#display-log) belongs to 21. A later
mode-10 F1 is prepared but not applied there. A movie can also contain
an unassignable image. Do not equate “zero confirmed” with a hardware
impossibility.

The [launch audit](nikon-launch.md) follows the two selector arms and
manager. The [color experiment](nikon-mode-color.md) separates startup,
the two caches, descriptor copy/clear and active RGB. Here we test
whether the phase can protect a candidate before setup, then measure
what actually reaches the file. [External comparison](../nikon/native-comparison.md#mode10-sources).
No changes to guest code, admission, register values, queue, addresses,
release or packetization. No second processor, pre-roll or host mux.

<a id="mode10-phase"></a>
## Which REC check matters?

**Static and emulated.** Original EG1850 base 10020000h. PC / file
offset in hex. Independent master and Thumb checks on each build.

| Site | C1.70 | C1.62 |
|---|---|---|
| Phase 1 post | 10320C70 / 300C70 | 103202FC / 3002FC |
| Phase 2 post | 103240C6 / 3040C6 | 10323752 / 303752 |
| Phase 3 post | 1031A182 / 2FA182 | 1031980E / 2F980E |
| Post helper | 1031624C / 2F624C | 103158D8 / 2F58D8 |
| Dispatch BLX | 10315624 / 2F5624 | 10314CB0 / 2F4CB0 |
| D+12 ← 1 | 103199A2 / 2F99A2 | 1031902E / 2F902E |
| D+12 ← 2 | 103195AE / 2F95AE | 10318C3A / 2F8C3A |
| D+12 ← 3 | 103199CC / 2F99CC | 10319058 / 2F9058 |
| Read D+12 for transfer | 10322370 / 302370 | 103219FC / 3019FC |
| Partial transfer arm | 10322284 / 302284 | 10321910 / 301910 |
| Reverse copy call | 10322658 / 302658 | 10321CE4 / 301CE4 |

D = C1868A70 / C18685F0. The button does **not** store the phase.
The request maps subcode 0 to message 1. The frame-service arm
(10324076 / 10323702) needs R4 nonzero, pending +2C and an empty
+10. It copies from frame+144's CFG, posts **2** with D+13 as the
low byte and clears +2C. The post-START arm posts **3**. Each actual
two-byte payload (00 01, 00 02, 00 03) is copied to stack+8 in a
5Ch-byte queue item. Check the original caller link, helper arguments,
successful send, ordered receive, matching callback 10319979 /
10319005 and store on both sides, not just the value at the next key.
Callback times below are CPU stop samples, not store timestamps.
The callback reads byte 9 and selects a store; message 2 takes a
separate branch. A queued 2 is **not** phase 2.

Guest seconds, 48 s observation; **do not combine clocks across rows**.
T is the control with an extra manual stop; V and L are the passive
withdrawal repeats. U has different timing from the historical 162C.

| Boot | 1 callback | Frame at post 2: F / mode / AC / word (hex word) | 2 callback | START | 3 callback | 9 registered at 1/2/3 |
|---|---:|---|---:|---:|---:|---|
| 170T | 37.601590424 | 1 / 21 / 5 / 10000 | 39.600693216 | 39.828068176 | 39.828524480 | 0/0/0 |
| 170V | 37.601527600 | 1 / 10 / 5 / 1 | 37.724020440 | 37.945485048 | 37.945621776 | 0/0/1 |
| 162L | 36.399529216 | 143 / 21 / 5 / 10000 | 36.451727464 | 36.675315032 | 36.675457176 | 1/1/1 |
| 162U | 39.030204512 | 1 / 10 / 1 / 1 | 39.716816984 | 39.938849840 | 39.939028896 | 0/0/1 |

In T, the first STANDARD comparison ends by 37.722510464;
post 2 lies in 37.722510472–37.736834088. Its callback is almost
two seconds later. In V, **the new ordinary F1 itself** is the
phase-2 post's frame, not the old log job. A later event in that
dependency chain cannot protect the earlier selection. Conversely L
advances while the old job is still registered. A universal hard wait
for retirement is refuted. No sweep of key delays or further late plug
test: neither supplies a missing earlier frame-service input.

For U specifically, the manager at 103214D2 / 103215A6 returns 1 for
[4,29,2,21] in phase 0 and [4,10,2,29] in phase 1. Both handoffs at
10305F36 (links 103216ED then 10321C0D) go C3C5A040 → C3C57040 →
C3C5A040, **not** a single continuing owner. After streams 6 and 8 end
at 39.049513856 and 39.052680600, the 10 factory has R4=C2D21DC0;
pool at 39.687276232. L instead accepts [4,10,2,21] in phase 3 and
copies C3C5D040 → C3C57040 → C3C5A040. A pool is not a running job.
These observations do not fill missing probes in historical 162C.

The within-build VIC contrasts use [actual sink matches](nikon-routes.md#routes-components)
with the same FHD30 input, 22 s HPD, withdrawal at 36 s and keys
scheduled at 36.086 and 36.350. First actual **allowing** key / gate
below, not necessarily the first physical press. Last column is the
phase-2 judge followed by the ordinary upper commit, not a sensor read.

| Guest / VIC | 3300 fall | key / condition | 1688 clear | intent | first STANDARD lower bound / phase | judge / commit |
|---|---:|---|---:|---:|---|---|
| 170A0 / 34 | 36.083583 | 36.091891 / 36.092246 | 36.089657 | 36.099641 | 37.722454 / 1 | 39.602371 / 39.602477 |
| 170V32 / 32 | 36.083784 | 36.091197 / 36.091457 | 36.098452 | 36.100243 | 36.121731 / 0 | 37.725741 / 37.725783 |
| 162R0 / 34 | 36.125184 | 36.353055 / 36.353191 | 36.805798 | 36.369201 | 36.814004 / 3 | 36.454103 / 36.454172 |
| 162V32 / 32 | 36.073480 | 36.088240 / 36.088410 | 36.081748 | 36.091783 | 36.112987 / 0 | 39.717566 / 39.717635 |

The checker returns exact ns including HPD handler, depth, checks,
intent, upper request, admission, release and START. In R0 the first
key is denied at 36.086603832. V32 on 170 has live/cached tone 1/1
at the first allow, 0 at the upper commit. Its candidate was already
ordinary **before the upper request**. In R0 the upper commit also has
pair [1,0] while the live log property is still 1 through START.
Neither gate determines active color. The important read is the CFG
selected at conversion, followed by setup and active upload.

<a id="mode10-copy"></a>
## One-variable control on original instructions

**Prediction:** holding the first ordinary pair fixed, phase 2 would
permit inheritance. Whether the result routes to 10 still depends on
AC. Verify the service return and actual dispatcher before changing
one byte on private copies. **Never change a guest.**

In the observed format-1 arm D+14=0 (3 also reaches the service in
ROM); 1, 2 and other non-3 values take a different arm. Nonzero
service return can branch directly to transfer. For service 0 the
threshold is phase ≥2. Pending D+1B/1C can instead lead to a +107
test. The observed caller has neither pending byte, D+0D=0 and no
second history pointer at D+8C. A phase alone is insufficient:
ten pre-STANDARD comparisons in R0 have phase ≥2 but format 0 and
no partial copy. See also [the actual comparison](nikon-decision-compare.md#decision-compare-record).

Resume at 1032236C / 103219F8 after the sampled zero service result,
using the actual registers, D and two 2F90h-byte blocks. Reconstruct
the stock six-word PUSH. Execute the partial helper, caller, original
copy routines, comparison and, on equality, selector up to the mode
decision/store. The partial copy updates AC and D4, **not** the color
word or components. The reverse copy preserves destination linkage
2BE4..2BEB. Check whole blocks before and after each operation,
including equality to the guest at the sampled phase. No replacement
for the service; its earlier behavior is held fixed, not inferred.

| Pair | Observed phase | Candidate AC | Phases 0,1 | Phases 2,3 |
|---|---:|---:|---|---|
| 170A0 first STANDARD | 1 | 1 | different, no copy | equal, log word, 10 |
| 170V32 first | 0 | 5 | different, no copy | equal, log word, 21 |
| 162V32 first | 0 | 1 | different, no copy | equal, log word, 10 |
| 162R0 first | 3 | 5 | different, no copy | equal, log word, 21 |
| 162R0 last (#17) | 3 | 1 | different, no copy | equal, log word, 10 |

**20/20 phase contrasts.** For the three phase-3 results selecting
10, pass the **entire resulting CFG** unchanged to the independent
[isolated setup](nikon-mode-color.md#mode-color-start). All three give
12/20/20, serialized 1/0 and 618 checked RGB stores to the six log
windows. Not a complete color path, cold execution or hardware proof.
The actual [162L F1](nikon-mode-color.md) has AC=1, word 10000h
but serialized 0/0 **before** the unexecuted consumer. The full 162R
pool-to-STOP gap is only 4.726520 ms. No evidence that it applied Off
or log on 10. These are different from a running mode 10 updated
after setup: a copied descriptor alone did **not** reload RGB.

<a id="mode10-movie"></a>
## Positive Off controls and counterexamples

**Emulated.** Stock CPU0/CPU1 setup, registration, node 77 (+A8),
worker, container, close and FAT service; modeled RAW, MIPU, IIP,
diagnostic 8-bit 4:2:0 AVC High and virtual card. One registration
per counted set. Require actual mode at refresh, job input, builder
and initial publish 0/0/1, no intervening registration and both
selected planes. Check the actual manual stop input [0,1], can=0,
phase-4 dispatch and finished separately. Require all credited reads
**before the key**, not merely before finished.

| Boot | START | Manual key → finished | Coded / visible | PCM frames | First pair |
|---|---:|---|---:|---:|---|
| 170T | 39.828068176 | 41.000319912 → 41.000748216 | 30 / 29 | 48048 | PASS Off |
| 162C, stage 34 | 39.941894528 | 42.003023232 → 42.003463432 | 60 / 59 | 96096 | PASS Off; staging probes BLOCKED |
| 162U | 39.938849840 | 42.002810528 → 42.003151552 | 60 / 59 | 96096 | FAIL; second input mixed |

Packet / FE at enqueue and slot programming → actual read. ns times
are from a single guest per row. FE age is **not** newest-frame proof.

| Boot:packet | FE | RAW ns | W1 ns | Read ns | Newest FE | Presentations |
|---|---|---:|---:|---:|---:|---:|
| 170T:3 | 131→139 | 40228979000 | 40255949856 | 40262131616 | 139 | 14 |
| 170T:18 | 68→154 | 40729529000 | 40756499856 | 40762681616 | 154 | 15 |
| 162C:3 | 129→137 | 40287737000 | 40313955712 | 40320156552 | 137 | 14 |
| 162C:18 | 68→152 | 40788287000 | 40814505712 | 40820706552 | 152 | 15 |
| 162C:33 | 130→167 | 41288837000 | 41315055712 | 41321256552 | 167 | 15 |
| 162C:48 | 174→174 | 41522413944 | 41548632656 | 41821767384 | 182 | 15 |
| 162U:3 | 54→142 | 40287075000 | 40313942656 | 40318648280 | 142 | 14 |
| 162U:18 | unassigned | — | 34842228800 | 40819198280 | 157 | 15 uncredited |
| 162U:33 | 164→164 | 41021215000 | 41048082656 | 41319748280 | 172 | 15 |
| 162U:48 | 59→187 | 41788685832 | 41815553488 | 41820272168 | 187 | 15 |

* [FE55 triplets](nikon-live-color.md) rechecked on the same model.
  All six padded 205-value arrays, active weights [256,0], primary
  and YCC matrices, RGGB, offsets and Y2Y/Y2C matter. Log and HLG
  have identical RAW per build but different Y/C. Off has different
  RAW (16.765 vs 2.095 on 170; unity on 162 but greens 4102 vs 4103).
  Do not classify by RGB alone. Re-render each credited RAW from the
  verified marked scene and its actual FE settings; match the packed
  bytes and both developer planes. Check every job's register digest.
* Each credited narrow job has two pitch-2016 rings, 3,390 sealed
  active row stores, 75,090 W3-path reads and no mixed rows. Require
  both W1 ranges to agree with the exact input dump and DI, ruling
  out a later partial overlap. The packet may be accepted **before**
  its final writer. In T and C the old pitch-3024 FE68 at packet 18
  is **replaced**, as in [170C](nikon-reroute.md). In full 162R,
  packet 3 goes the other way: no prior W1, then log FE155.
* T: 47 offers, 42 accepted; C/U: 74/69. T/U refill 19–21 succeeds
  before result 16, stage in state 4 (16/15/0), no state 7. Check
  VCL callback, ring, 196-byte staging records, 15-member groups,
  guest request/return and container calls. T stages 33 but files 30;
  PX30 at 41.263231616 is post-STOP FE132, **not counted**. U stages
  and files 60. C has neither DC36 nor this worker trace; check
  setup/release, MMIO banks, ACK, actual loads and VCL-to-file there
  without importing U's intermediate events.
* U is **not** a byte replay of C. Same stored inputs and recipe,
  different observer. Its second input is pre-START W1 dev92 with
  no matching store at reader base ED2AEC00. Dev92 wrote both rings
  (EDB82C00 and EF5A6A00) **elsewhere**. Census: 12 mixed rows;
  3,654,368 W3, 645,212 W4 and 1,043,526 unseen bytes.
  The successful queue and file do not identify a RAW. Count 44/59
  verified presentations, not a replacement pair from later groups.
* Compare original FAT movie bytes with the actual VCLs. Decode
  every image independently with and without the edit. The hidden
  first IDR still supplies 14 displayed references. DTS=PTS=1001k
  (zero-based k, timescale 30000); PCM durations match, not a test of
  scene sync. First non-advancing displayed sample is coded #3 in all
  three. **Continuity FAIL**. 170V remained open at 48 s (**BLOCKED**).
  Guest closure is distinct from paused QEMU and both exit codes 0.

For [full 162R](nikon-display-frames.md#display-log), packet 18
never gets W1, pops 20/21 miss, state 7 precedes result 16, ring
publication does not reach staging. The owner-4 event and internal
[2,5] stop follow. This is not a color rejection of F1. L is a
separate compact control, not new proof of FE155. The first loss in
the running 10 cases instead precedes AVC: STANDARD at conversion,
then clear and actual Off upload. On 162U this already occurs in 29.

<a id="mode10-replay"></a>
## Reproduction and limits

Base 30b3adc. Master hashes below. Use the [storage guard](../research-storage.md)
on the host. One coordinator, networkless guest. P is a 170 pilot
using the stage 39 source ELF, then T with the same keys and passive
sites. U is the historical 162C resume control on the current observer;
V/L repeat 170V32/162R0. No new timers or synthetic setters.
Use [the stage 39 setup](nikon-routes.md), stock cold launcher, marked
scene, fresh sparse card/flash. Build relink_nikon_mode10 with
source (170T), source32 (170V) or **source162** (162U/L) in the
pinned build tree. Compare model objects to the existing display
build except translator/helper and the matching EDID object. Keep
663416a2, not the later Y2C order.

* LAB_STREAM cfg (170) / wire (162), LAB_DUE 37600, LAB_LANE 170/162,
  LAB_OWNER, LAB_BARS, LAB_BYTES, LAB_QMP_BARRIER all 1. FHD_INPUT=4,
  SAVED_OUTPUT=0. Use run_nikon_mode10 with capture, build, master,
  vendor, fresh replay directory, then
  `--arm drop --tone nlog --observer rec --depth 10 --schedule S --end-at 48`.
  P/T: double_162 (third key 41 s, same first two); V: same_pair;
  L: single_162. U uses unmodified run_nikon_stream and resume,
  39/42 s keys, no extra saved word. Depth here concerns HDMI.
* P/V/L retain projected logs, ledgers and fixture; P uses the
  stage 39 collector, V/L use collect_nikon_mode10. T/U require
  LAB_ROWS, LAB_ROW_PC, LAB_INPUTS, LAB_FIXTURE, LAB_W1 all 1,
  unfiltered log, verified aux inventory, gzipped row streams,
  per-job registers, selected W1 and input bytes, final sparse FAT.
  Use explicit full reservation with reason (11 GiB per T/U,
  7 per compact run for unavoidable temporary observer outputs).
  Keep the exact MOV or reference it only following independent
  equality and FAT checks. The archived 162C journal is selectively
  restored in scratch by full SHA; this is not a new run.
* 170T/P and 170V/V32: 65,737 and 78,317 ordered common records
  identical. L/R0: 59,176. Restrict comparisons to TP/PX, selected
  color/route witnesses and ledgers. **Not** the complete passive
  instruction set. U/C have 7,330 shared TP/PX/RGB33 records before
  RGB33 at 22.039003904 vs 22.038878888; all three ledgers differ.
  Preserve both. Do not attribute drift to a particular instruction.
* Two preliminary C1.62 attempts (T/K) failed observation: 103217F2
  is the C1.70 factory but also a C1.62 comparator instruction.
  Stray host reads faulted. Excluded, not filtered to PASS. Rebuilt
  source162 using the actual 10320E7E site and repeated both as U/L.
  No observer faults accepted. Control seals in the checkers identify
  the original observations, not arbitrary future executions.

Golden rechecks, 4 GiB host lease per serial batch, temporary directory
in scratch. W is the private stage parent, Q the pinned model directory.
Also run [launch](nikon-launch.md) and [color](nikon-mode-color.md) recipes.

~~~sh
python3 scripts/check_nikon_phase_entry.py C1.70 "$M170" "$W"
python3 scripts/check_nikon_phase_entry.py C1.62 "$M162" "$W"
python3 scripts/check_nikon_mode10.py 170T "$M170" "$Q" "$W"
python3 scripts/check_nikon_mode10.py 162C "$M162" "$Q" "$W"
python3 scripts/check_nikon_mode10.py 162U "$M162" "$Q" "$W"
~~~

**Next discriminator:** trace the stock decision to issue or retire
the next eligible node-77 work during 21→10. Does old work still feed
the worker up to the first node-1 invocation on the incoming graph?
Check the producer of requests 20/21 versus the state-7 edge, not
another key offset. A pre-STOP mode-10 refresh with active log
windows and post-START W8 would falsify the present interruption
boundary. A second phase-3 comparison alone would not.

<details>
<summary>Evidence graph · phase, ownership and publication</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-mode10",
  "label":"Does stock mode 10 apply log to visible, post-START card images?",
  "anchor":"nikon-mode10",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_mode10.py","scripts/check_nikon_phase_entry.py","scripts/relink_nikon_mode10.py","scripts/run_nikon_mode10.py","scripts/collect_nikon_mode10.py","scripts/check_nikon_launch.py","scripts/trace_nikon_mode_color.py","scripts/check_nikon_routes.py","scripts/trace_nikon_decision.py","scripts/check_nikon_reroute.py","scripts/check_nikon_display_frames.py","scripts/check_nikon_decision_frames.py","scripts/check_nikon_lineage.py","scripts/check_nikon_live_color.py"],
  "conditions":"FHD30 observed phase queue and private ROM copies. 170T/V, 162U/L and separate archived controls; diagnostic AVC only.",
  "limits":"No running mode 10 log proof, no 162C internal staging trace, mixed second U source, no 170V close, no physical camera.",
  "nodes":[
    {"id":"object.mode10-phase-read","label":"Transfer reads D+12","anchor":"mode10-phase","space":"runtime-code","addresses":{"C1.70":"0x10322370","C1.62":"0x103219FC"}},
    {"id":"claim.mode10-phase","label":"With observed service zero and format one, phase 2 or 3 restores the log word; AC distinguishes 10 and 21.","anchor":"mode10-copy","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.mode10-wait","label":"Phase 2 always waits for release of old job 9.","builds":["C1.62"],"anchor":"mode10-phase","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.mode10-off","label":"Two visible Off sources from mode 10 in one closed movie in T on 170 and historical C on 162.","anchor":"mode10-movie","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.mode10-mixed","label":"The second source in U is a uniquely owned post-START mode-10 image.","builds":["C1.62"],"anchor":"mode10-movie","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.mode10-log","label":"The tested recording guests show two distinct mode-10 N-Log sources in a closed MOV.","anchor":"mode10-movie","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"question.mode10-next","label":"Can the stock producer cover refill through incoming node 1 before state 7?","anchor":"mode10-replay","hypothesis":"open","evidence":["emulated"]}
  ],
  "edges":[
    ["exp.nikon-mode10","depends_on","exp.nikon-launch"],
    ["exp.nikon-mode10","depends_on","exp.nikon-mode-color"],
    ["exp.nikon-mode10","depends_on","exp.nikon-live-color"],
    ["exp.nikon-mode10","depends_on","exp.nikon-display-frames"],
    ["claim.mode10-phase","depends_on","object.mode10-phase-read"],
    ["claim.mode10-phase","depends_on","exp.nikon-decision-compare"],
    ["claim.mode10-wait","depends_on","exp.nikon-routes"],
    ["claim.mode10-off","depends_on","claim.nikon-launch-start"],
    ["claim.mode10-mixed","depends_on","exp.nikon-reroute"],
    ["claim.mode10-log","depends_on","claim.nikon-launch-interrupt"],
    ["claim.mode10-log","depends_on","claim.nikon-mode-color-update"],
    ["question.mode10-next","depends_on","claim.mode10-log"]
  ]
}
```

</details>
