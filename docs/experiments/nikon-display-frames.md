<a id="nikon-display-frames"></a>
# What actually reached the second group?

## Test and scope

Can the worker stage a second IDR from a still-producing N-Log
instance? The [earlier R](nikon-decision-graph.md#decision-active)
did not observe the [inner worker in W](nikon-stream-boundary.md#stream-worker).
Predict a blank packet 18, then independently test for actual pop 19,
misses 20/21 and a state gate before the next result. An available
picture, a successful pop and a presented sample are three separate
tests. Off with the sink held versus withdrawn tests whether the edge
alone suffices. H tests positive delivery on the separate [manual
schedule](nikon-decision-file.md#off-control), not N-Log.

Offline Z6 II EG1850, analysis base `f514dff0`, pinned dependencies.
See [model and capture conditions](nikon-decision-file.md) and
[producer setup](nikon-producer.md). Stock Thumb code loaded at
10020000h; ROM offset = runtime PC minus base. RAM pointers below are
guest addresses. Synthetic sensor and 8-bit marker, modeled MIPU,
IIP, AVC and FAT. Original admissions, worker and writer. No forced
retention, inserted frames, clock correction or host remux. HDMI
10-bit selection is neither arithmetic precision, measured W8 pitch
(3024 bytes here), nor internal H.264 (8-bit 4:2:0). **Hardware NO-GO.**

### Reproduction

Use independent cold boots, FHD 1920×1080 at 30000/1001, 48 virtual
seconds, record medium, fixed scene and EDID. Use `run_nikon_stream.py`
with `LAB_STREAM=wire`, `LAB_DUE=37600`: A = late/off/after_wide,
B = drop/off/after_wide; R = drop/nlog/single_162 only on C1.62.
H = late/off/two_gops with `run_nikon_decision.py`, `LAB_STREAM=stop`.
Enable the producer's input, W1, row, PC and bank observations.
Extended observer ELF SHA-256
`644328271cda0595b41c49b17335784e75b1dc4f4323935fcec38393d781dd54`.
Each command consumes its **own** log, fixture, embedded master,
button and DDC ledgers, register images, sealed journal, plane dumps
and guest file, not observations spliced across boots.

```sh
# One A, B or R:
python3 scripts/check_nikon_display_frames.py "$capture" --case "$case" --model "$model"
# Each H separately, with the earlier H of the same version:
python3 scripts/check_nikon_display_frames.py "$capture_h" --case H --model "$model" --baseline "$decision_h"
python3 -m unittest discover -s tests -p test_nikon_display_frames.py
```

**Static.** Verify each master, the [normalized worker and enqueue
calls](nikon-decision-frames.md) and 23 address/instruction windows
independently. The observer retains the real PC. Key sites:

| Pre-instruction witness | C1.70 | C1.62 |
|---|---|---|
| Offer: compare already done, branch on inequality | 104A510A | 104A423A |
| Pop return R4 / fallback signal / triplet BL | 104A473A / 4764 / 47E6 | 104A386A / 3894 / 3916 |
| Callback / copied record | 104A4C44 / 4CB0 | 104A3D74 / 3DE0 |
| Worker state vs 6 / after state-7 store | 104A5060 / 50C8 | 104A4190 / 41F8 |
| Copy 196 bytes / check count | 104A493E / 4954 | 104A3A6E / 3A84 |
| Notice / writer / request / container BL | 10488ADA / 104A88A8 / 104A7F30 / 104E1E18 | 10487C0A / 104A79D8 / 104A7060 / 104DE528 |

**Emulated.** Require the original job-9 init, builder and publication,
then check registration samples and any intervening release/init, even
at the same address. Match MIPU request and channel to the measured
start/stop register writes and RGB uploads. Check each generation's
register fingerprint (tables, gain, matrices, tone), not just saved
profile. A verified source requires START < RAW ≤ W1 < actual AVC
load < STOP. Replay the scene and both W8 planes with the original
registers. Check both rings (3,390 active row stores), 75,090 IIP
reads, last writers, W1 and input bytes, and observed intervening
writes. Keep the 1508×846 stream separate. A missing same-developer
store or wrapped marker never becomes a positive RAW assignment by
matching low bits. The negative row census reports prior writers;
it does not invert another output back to RAW.

Use the actual packet occurrence, slot-write interval, Y/C at read
and bank acknowledgment rather than pointer identity. Check callback
VCL, result-ring slot and descriptor, branch, stage count, notification,
writer spans, packed entries, container results, both FATs and MOV
samples. Validate FFmpeg decoding both before and after the edit
against native reconstruction; compare NV12 to actual inputs.
A hidden IDR can still contribute pictures through P_SKIP. Count only
presented references when testing continuity: a known repeated or
backwards generation falsifies advancement; missing evidence without
a counterexample leaves it blocked. Test a synthetic advancing sequence
too. This is not the fixed continuity field in the earlier file checker.

<a id="display-off"></a>
## C1.70 Off: HPD is not a request for a new frame

**170B** (log prefix `a9d8c23a3080`), falling HPD. 54,958 common
records in the same order as the initial unextended guest, same fixture
apart from observer hash, same event ledgers and MOV. START
35.327989528, STOP 38.001303624, close 38.567511904. Mode **11**,
not the predicted 10. Job 9 slot C235F334 published at 31.823528424;
112,551 passive samples through release at 38.431297312. The
C2379568 stream on C1D52938 starts at 31.854633000. It supplies
69 more FHD RAWs after PX0 before STOP. Last FE198 at 38.428026872;
halt 38.435515176, end 38.461396872. Later Off FHD FE199–218
and 1508×846 stores at 39.997076000 are separate from recording.

| PX / packet | FE | RAW → W1 → actual read (s) | Shown |
|---|---:|---|---:|
| 0 / 3 | 108 | 35.425027160 → 35.452106016 → 35.725310368 | 14 |
| 15 / 18 | 131 | 36.192458824 → 36.219537680 → 36.225808144 | 15 |
| 30 / 33 | 146 | 36.692956600 → 36.720035456 → 36.726305920 | 15 |
| 45 / 48 | mixed | — → 37.220546288 → 37.226816752 | 15 |
| 60 / 63 | 168 | 37.427031320 → 37.454110176 → 37.727301472 | 15 |
| 75 / 78 | outside REC | W1 38.221541840 → 38.227812304 **after STOP** | 3 |

Packet 18 selects 94A89000 / 94C88E00. Slots 32/33 at
36.093411384/504 precede FE131. RAW/W1 ages are 300.283/273.204 ms
at PX0 and 33.349/6.270 ms at PX15. Differences in the first two
sources (Y/Cb/Cr): 278460/69510/69510 interior, 27200/6244/6244
border, zero beyond the marker guard. Neither exposure nor ordinary
scene motion is demonstrated by the marker.

Direct 19/20/21 successes bracketed by 36.193298848–36.193598688;
triplets 18,16,17 then 21,19,20. Ring 16 → stage 16 between
36.225828824 and 36.228291192. State 4, producer/consumer cursors
16/15, staging count 0 at the test. No state 7. All 78 callback
VCLs staged and delivered, groups 15×5 + 3. **78 coded / 77 shown,
72 skips; exact clocks FAIL**, sound 124920 stereo frames, −24/5
frames relative to video. The file is closed, not a timing pass.

At PX45 the planes really match W1 but no single RAW owns the input:
854 mixed rows, 0 current or older MIPU bytes, 2,986,044 reads by
byte from W3, 213,525 from W4, 1,795,513 from W2 (develop 32,
turn 29), 348,024 unseen. These are counts with repetitions.
The change outside the marker guard alone affects 1,189,605 Y,
286,310 Cb and 296,862 Cr samples. A nonblank 15-picture group
does not authenticate its own provenance.

**170A** (log prefix `e9a393e9d700`), HPD held. Same START, first
registration time, slot, queue, request and six actual loads (times,
pairs and hashes) **in this separate boot**. Registration samples
114,349; 69 further RAWs before STOP. Slots 32/33 at
36.093318432/552. In each guest the latest observed W1 there at
programming was FE51, not FE131. Three successes in
36.192814776–36.192938304; the same two independent rotations and
state-4 test as B. Result 16 in 36.225828824–36.225972984 and
stage 16 in 36.226600168–36.227193064. No state 7. STOP
38.001006528, release 38.530436984, end 38.561493816 after FE201
at 38.528123816; close 38.666124200. New Off FHD from 39.008833000;
no later reduced stream by 48 seconds. All **81** callback VCLs
staged and submitted (15×5 + 6), **80** shown, 75 skips; exact
clocks **FAIL** (129728 PCM frames, −8/5). The additional three
presentations are references to the post-STOP load, not new sources.

Thus in each A/B file **four** confirmed within-REC sources account
for **59** presentations. Another 15 show the mixed source; 6/3
show the drain. The first pair is not annulled by later ambiguity.
The absolute number of codec samples is not a count of RAW generations.
First counterexample to continuous advance: presented samples 2 and 3
both refer to sample 1. In these conditions Off outlasts the edge.
That is not a demonstration of a phase-3 disable with +AC already lost.

<a id="display-log"></a>
## C1.62 R: two independent losses in this recording

**162R** (new log prefix `7c74a70e7a0a`, not the earlier R).
START 36.675315032. N-Log job 9 slot C235C6F4 published at
31.848530848; 90,097 samples with registration present. Request
C23768E8 on C1D4FEB8. FE155 at 37.018221376 → W1 at 37.044426848
→ PX0 at 37.051658872 (age 33.437/7.232 ms). Nine more FHD
RAWs after PX0, eight before release 37.348172752. The last,
FE165 at 37.351895264, follows release but **precedes** the halt
write 37.352486192. Channel end 37.385265264. Later reduced stores
at 38.098607000 are not FHD.

1. **Image FAIL.** Packet 18 enqueued 37.321776688. Row 1 receives
   A1C22800 at 37.323302912. Turn 164 at 37.344730736 instead
   writes row 3. No take of the new row before retirement. Slots 32/33
   at 37.418828688/808 name A1C22800 / A1E22600; PX15 reads both
   planes as zeros at 37.552130536. No W1, generation or age.
2. **Refill and staging FAIL.** Six: 18,16,17. After ACK15, pop 19
   succeeds but 20 and 21 miss (37.518807552–37.519093080). Each
   fallback signals 200h. Seven: 19,19,19. Mask 240h first completes
   sample 15, then state 7 in 37.519093904–37.544898512, **before**
   PX15. Result 16 reaches its ring slot (37.552130536–37.578255456)
   but the state test bypasses staging. 206 callback VCLs match,
   only 15 staged/submitted. These are local order bounds, not
   clock reads in translated code. The success of triplet six alone
   is insufficient; loss of the picture is not the stage gate.
3. **STOP.** Two physical presses before START, at 36.086 and
   36.350. The second is not STOP. After the worker error, CPU1
   observes movie owner **4** at 103EED8A, 37.692122048, still
   dispatcher phase **3**. CPU0 sees internal key **[2,5]** at
   37.692150416, not the manual [0,1] seen in A/B. The phase-3
   handler entry follows at 37.692567488; STOP entry in phase 4
   at 37.692604248. The intermediate UI and reservation hops were
   [separately traced](nikon-stream-stop.md#stream-stop-queue).
   These R observations establish order, not a fresh observation
   of every causal link or proof that the key alone suffices.
4. **Closure and exact clocks PASS.** Close 37.795125648, MOV
   SHA-256 prefix `dc6b3cdc4b3e`, 15 coded, 14 shown, 24024 PCM
   frames. The first IDR is hidden but its **14** presented skips
   all reference FE155. Two visible log sources **FAIL**, continuous
   advance **FAIL** from sample 3. The second loss is before the
   filesystem, not a missing entry due to an edit.

<a id="display-off-verify"></a>
## C1.62 Off replication and tail

**Emulated.** Separate 162A (`a6f0936bf2e9`) and 162B
(`e8686e8b2322`), not a merge with R despite repeated RAM addresses.
START 35.327429168 in each. FHD begins 31.854560000, after job 9
publication at 31.824754584. Mode 11, C235C6F4 / C23768E8 /
C1D4FEB8. Registration samples 107499 / 109119. Both add 68 full
RAWs after PX0 before STOP. Both have real pops 19,20,21, banks
18,16,17 and 21,19,20 and ring 16 to staging in state 4 (16/15/0).
No state-7 bypass. The passive points have order, not a local clock.

| Interval or result | 162A | 162B |
|---|---:|---:|
| Slots 32/33 | 36.092531504/624 | 36.093753032/152 |
| Pop 19–21 bounds | 36.192466832–.192568480 | 36.192928304–.193035784 |
| Ring 16 bounds | 36.225833576–.227332984 | 36.225833576–.226332752 |
| Stage 16 bounds | 36.225833576–.227332984 | 36.226425720–.226843544 |
| Manual key [0,1] → STOP | 38.000688128 → 38.001028536 | 38.000691464 → 38.001028544 |
| Last full RAW in this epoch | FE199 38.461310816 | FE202 38.561407760 |
| Release / end | 38.462935232 / 38.494680816 | 38.562823880 / 38.594777760 |
| Close | 38.568281176 | 38.663650352 |
| Subsequent Off FHD begins | 38.875520000 | 38.941922000 |
| Later reduced stores | none by 48 s | 41.863926000 |

The same per-build source times were independently checked in A and B.
The Y/C pairs below are the **observed destinations** in all four Off
35/38 runs; equality of addresses alone is not the provenance test.

| PX / packet | Y / C | C1.62 RAW → W1 → actual read (s) | Shown A / B |
|---|---|---|---:|
| 0 / 3 | 9B82C000 / 9BA2BE00 | FE108 35.424941104 → 35.452106016 → 35.725335800 | 14 / 14 |
| 15 / 18 | 94A89000 / 94C88E00 | FE131 36.192372768 → 36.219537680 → 36.225833576 | 15 / 15 |
| 30 / 33 | 8E692800 / 8E892600 | FE146 36.692870544 → 36.720035456 → 36.726331352 | 15 / 15 |
| 45 / 48 | 95435800 / 95635600 | mixed → 37.220546288 → 37.226842184 | 15 / 15 |
| 60 / 63 | A2C42000 / A2E41E00 | FE168 37.426945264 → 37.454110176 → 37.727326904 | 15 / 15 |
| 75 / 78 | A42D4800 / A44D4600 | after STOP → 38.221541840 → 38.227837736 | 3 / 6 |

PX0 ages 300.395/273.230 ms; PX15 ages 33.461/6.296 ms.
Packet 18 again has a prior FE51 W1 at slot time. First-pair
changes in Y/Cb/Cr: interior 278460/69510/69510, border
31956/7043/6778, exterior 0/0/0. At PX45 the negative census gives
13 mixed rows, 0 current or older MIPU, 3,654,368 W3, 645,212 W4
and 1,043,526 unseen bytes. Again, **four** confirmed within-REC
sources account for 59 presentations, first nonadvance at sample 3.

**162A differs at the end.** Verify even the 79th callback VCL,
result and staging copy. In state 5, cursors 79/79, 104A426C sees
four staged entries, 104A4288 sees three, 104A42BA sees zero
after the group notice. The [whole-triple tail rule](avc-w8-finalization.md#final-method)
accounts for the missing fourth member. No inferred FAT loss.
162B stages and submits 81, tail 6→6. The longer file is B on
this build, A on C1.70. This is not a monotone duration effect of HPD.

<a id="display-manual"></a>
## Positive control H: the owner changes after programming

**Emulated.** Separate extended boots 170H (`6ee894b5df79`) and
162H (`067cdfcd9083`). Compare each to its own earlier
[manual H](nikon-decision-file.md#off-control), never to the other
version or to A/B. The fixtures agree except for the observer ELF.
The DDC and event ledgers and MOV bytes agree exactly. In the bound
record stream, omit only the new probe families, host timing and
fixture summary; all retained records agree in order, content and
virtual time. This is a control for observed perturbation, not proof
of absence of an effect at unobserved sites.

| Event or count | 170H | 162H |
|---|---:|---:|
| Prior log prefix | c0d9fa03bd3e | 6130236e4454 |
| Common records / DDC rows | 66,556 / 12,846 | 66,435 / 12,864 |
| Mode 11 job 9 / request / queue | C235F334 / C2379568 / C1D52938 | C235C6F4 / C23768E8 / C1D4FEB8 |
| Publication / registration witnesses | 31.823528424 / 153,816 | 31.824754584 / 145,782 |
| START | 39.331803576 | 39.331036400 |
| FE228 RAW → W1 → PX0 | 39.429022424 → 39.456101280 → 39.762585888 | 39.428936368 → 39.456101280 → 39.728325456 |
| PX0 age RAW / W1 (ms) | 333.563464 / 306.484608 | 299.389088 / 272.224176 |
| Packet 18 descriptor / enqueue | C2D11450 / 39.996576376 | C2D15CB8 / 39.996826128 |
| Slots 32/33 | 40.130119104/224 | 40.095535080/200 |
| FE251 RAW → W1 → PX15 | 40.196467144 → 40.223546000 → 40.263083664 | 40.196381088 → 40.223546000 → 40.228836288 |
| PX15 age RAW / W1 (ms) | 66.616520 / 39.537664 | 32.455200 / 5.290288 |
| Latest FE at PX15 / new RAWs PX0 to STOP | 252 / 17 | 251 / 18 |
| Bounds of pops 19–21 | 40.231042208–.231308136 | 40.195798480–.195852968 |
| Ring 16 bounds | 40.263083664–.263194088 | 40.228836288–.229483664 |
| Stage 16 bounds | 40.263533640–.264013112 | 40.228836288–.229483664 |
| Bank six receipt | 40.329833792 | 40.295566632 |
| Manual key [0,1] → STOP | 40.300507960 → 40.301540136 | 40.300838632 → 40.301768456 |
| Last full RAW in this epoch | FE271 40.863788808 | FE270 40.830345808 |
| Release / end | 40.866930760 / 40.897158808 | 40.832709296 / 40.863702752 |
| Close / MOV prefix | 40.982724184 / f903b08317ba | 40.937350352 / 5f77ff54cbaa |
| Separate Off restart | 41.243303000 | 41.177625000 |

In each H the same registration is still present at PX15. No reduced
restart by 48 seconds. Packet 3 Y/C 9917A000 / 99379E00 already
has develop 231 at enqueue. Packet 18 Y/C 9A199800 / 9A399600 has
an older complete W1 (develop 104, no same-develop store) both at
enqueue and at slot writes. Row 2 then takes turn 251, develop 254,
**before** consumption. Both planes at PX15 now match that new W1.
The successful pops and 18,16,17 then 21,19,20 are independently
observed. Refilling happens **before RAW251** on C1.62 but **after
W1** on C1.70. Neither the slots nor the refills date the picture.
Both result-16 copies reach staging in state 4 (16/15/0), no
state 7. Both groups of 15 reach the file; both clocks pass with
48,048 PCM frames. The edit hides the first IDR; its 14 skips
present FE228. The second IDR and 14 skips present FE251.

Y/Cb/Cr changes inside the marker: 198240/49560/49560 on each.
Guard band: 20324/4724/4724 on C1.70, 23551/5289/5067 on C1.62;
zero outside. The later RAW count crossing 255 was **not** used to
unwrap a marker. These are two proven generations, not 29.

<a id="display-verdict"></a>
## Separate verdicts

| Boot | Callback / staged / MOV | Shown / skips | Within-REC verified sources shown | Exact clocks (PCM delta in frames) | Fresh every presentation |
|---|---:|---:|---:|---|---|
| 170H | 30 / 30 / 30 | 29 / 28 | 2 | PASS 0 | FAIL |
| 162H | 30 / 30 / 30 | 29 / 28 | 2 | PASS 0 | FAIL |
| 170A | 81 / 81 / 81 | 80 / 75 | 4 | FAIL −8/5 | FAIL |
| 170B | 78 / 78 / 78 | 77 / 72 | 4 | FAIL −24/5 | FAIL |
| 162A | 79 / 79 / 78 | 77 / 72 | 4 | FAIL −24/5 | FAIL |
| 162B | 81 / 81 / 81 | 80 / 75 | 4 | FAIL −8/5 | FAIL |
| 162R | 206 / 15 / 15 | 14 / 14 | 1 | PASS 0 | FAIL |

For the 78-sample movies: 124920 PCM frames, video and movie 13013/5000 s.
For 81: 129728 PCM frames, video and movie 27027/10000 s. No timing
tolerance, compensation or PCM change. Each separate run and readback
**PASS** as an experiment; the failed timing and freshness tests stand.
The report's `leases` gives both planes, packet, descriptor, enqueue,
slot programming and receipt, earlier use and last observed take.
`sources` separately records profile-checked RAW, W8 stores, IIP reads,
W1 time, consumption, VCL, marker regions and presentations. `worker`
is the stock delivery path, `media` the strict duration verdict;
`continuity` measures actual references, not file length.

**Limits and next test.** No physical encoder claim or exclusion of
unobserved DMA. No inference that missing W1 causes the failed pops:
they constrain different parts of the path. On a stock path that
actually retains the original log registration through PX15, require
a new packet-18 W1 and real successful refills **in that boot**,
then check the second result, group and visible reference again.

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-display-frames",
  "label":"Same-boot worker, W1, generation and guest presentation audit",
  "anchor":"nikon-display-frames",
  "runs":{"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}},
  "conditions":"Independent cold Off 35/38 held and drop, Off 39/40.30 manual STOP on both masters; C1.62 N-Log withdrawal R. Passive register and row witnesses, original guest admission and writer.",
  "limits":"Modeled FHD30 through 48 seconds, not hardware. Run PASS includes reproducible negative timing, staging and continuous-generation results.",
  "scripts":["scripts/check_nikon_display_frames.py","scripts/nikon_display_packets.py","scripts/check_nikon_decision_file.py","scripts/check_nikon_decision_frames.py","scripts/check_nikon_decision_graph.py","scripts/check_nikon_job_route.py","scripts/check_nikon_stream.py","scripts/check_nikon_stream_boundary.py","scripts/check_nikon_overlap.py","scripts/check_nikon_producer.py","scripts/check_nikon_owner.py","scripts/check_nikon_lineage.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_rec.py","scripts/check_nikon_cold.py","scripts/w8_recorded_mov.py","scripts/run_w8_finalization.py","scripts/run_nikon_drain_stage.py","scripts/run_nikon_stream.py","scripts/run_nikon_decision.py","scripts/check_nikon_stream_stop.py"],
  "nodes":[
    {"id":"claim.nikon-display-manual","anchor":"display-manual","label":"In H packet 18 consumes the later FE251 W1, refills 19 to 21 succeed and both groups reach presentation after the edit.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-display-off-pair","anchor":"display-off-verify","label":"A and B consume FE108 and FE131 before STOP, pop 19 through 21 and publish both groups in independent mode-11 recordings.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-display-advance","anchor":"display-verdict","label":"A second presented Off source establishes a fresh generation at each presentation in these guests.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-display-tail","anchor":"display-off-verify","builds":["C1.62"],"label":"The last staged result in 162A is lost at the whole-triple drain boundary, before the filesystem.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-display-underrun","anchor":"display-log","builds":["C1.62"],"label":"New R independently observes both empty packet 18 at PX15 and misses 20 and 21 with state 7 before the second IDR result.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-display-shown","anchor":"display-log","builds":["C1.62"],"label":"Two N-Log sources reach presentation in the extended R recording.","evidence":["emulated"],"hypothesis":"refuted"}
  ],
  "edges":[
    ["claim.nikon-display-manual","supports","claim.nikon-decision-off-file"],
    ["claim.nikon-display-manual","depends_on","claim.nikon-stream-worker"],
    ["claim.nikon-display-advance","depends_on","claim.nikon-display-manual"],
    ["claim.nikon-display-off-pair","depends_on","claim.nikon-stream-worker"],
    ["claim.nikon-display-advance","depends_on","claim.nikon-display-off-pair"],
    ["claim.nikon-display-tail","depends_on","claim.avc-w8-tail-gate"],
    ["claim.nikon-display-underrun","supports","claim.nikon-stream-underrun"],
    ["claim.nikon-display-underrun","depends_on","claim.nikon-stream-worker"],
    ["claim.nikon-display-shown","depends_on","claim.nikon-display-underrun"]
  ]
}
```
</details>
