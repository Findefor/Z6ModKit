<a id="nikon-stream-boundary"></a>
# The second IDR and the last guest sample are two different failures

**Two different N-Log sources in one closed MOV: FAIL.** Stock Z6 II
C1.62, FHD STANDARD 30000/1001. Original control, queues, MOV and
filesystem code in a guest; synthetic scene, FE/MIPU/IIP arithmetic,
8-bit 4:2:0 AVC and card. No physical result. Thumb runtime addresses
in hex, master file offset = PC − 10020000. RAM and MMIO are not ROM.
No changed decision, lifetime, address, input picture or encoder.

**Predictions.** If the second IDR loses its source simply because
MIPU is off, a completed W1 cannot still reach AVC. Check the actual
last writers at read time. If the file limit is only a writer drain
failure, the guest should stage the second result. Check the stock
worker before looking for a missing filesystem request. Do not equate
a button, owner packet, model sync, result callback or MOV sample.

<a id="stream-cold"></a>
## Reproduce first

**Emulated · PASS.** Cold [O](nikon-overlap.md) repeated with the
original binary, GPIO schedule and 48 s terminal checkpoint. Same
51,036 log lines except two host wall-time reports. SHA-256:

| Witness | Digest |
|---|---|
| Old and new O fixture | b481212eeda03d44d423854574f973b6440ab9e79ee2e9fc3f8fb9008f2a5af6 |
| Archived O log | c26fd9690ad4684e2c1643f787c1b6953d9cae9f5b5e2d87289d3ed16292b5f7 |
| Cold O log | 1641c25e1b777be07b6cf71320d4ade05a4daaf6ebd084e7818c9384ff28234c |
| Closed MOV | dc6b3cdc4b3e7e9babde8ee631dfd5b64c2d74644b5dc6a51af9100423b505d0 |

X adds order-only translated-code probes; W also observes the refill,
two result cursors, worker and manager. E adds the flag relay to W.
Each independently matches
O's initial and final manifests (including events, DDC, run record
and MOV) and **42,378** common lines in order through the tail.
X's optional UI sample treated scalar R1 as an address. The observer
guard rejected it before any memory read (22×3 diagnostics in defaults,
30×3 in record). Do not use these words. W and E read R0 instead, no
such diagnostics. This is measured agreement, not a guarantee of
noninterference. G and T below change scheduling.

<a id="stream-retirement"></a>
## From the last comparison to the last usable surface

**Emulated** in the passive O repeats. Times in virtual seconds.
The [source and restore](nikon-stream-cfg.md) explain why START's
typed clear at 36.805797888 is insufficient. Pair 17 sees the lane
change with tone restored. Last decision entry 37.347027224 → third
selector 37.347094888 (67.664 µs) → release entry 37.348172752
(1,077.864 µs). The interval is not time spent solely in the selector.

1. CPU0 103D20A4 posts 8000 on C2377AD4. Its stack ties the caller
   and block to that third selection. Manager state 2 → 4, mode
   21 → 10, saved command 2 / outgoing 21. At 103CE27C the manager
   takes the bit; 103CD4F4 passes (21,1), then 10265FDC. Job 9 is
   still registered at release entry, not at refill 37.350182272.
   An already pending F169 can submit at 37.349782240. Release is
   neither final consumption nor instantaneous cancellation.
2. CPU0 102C152A → 1036A58E queues reason 1, key C23768E8 on
   C1D4FEB8. CPU1 10386C28 consumes that pair; 102E6D60 sees
   pending 40 and match 1. Bind SP and locals through the +84h
   stop command at 37.352486192. Last tick/end 37.385265264 →
   acknowledge 37.385297656 → IRQ path 102E6E8E, notify 80 at
   102E6F04, drain 102E6D78 → reset 37.385307912. See the separate
   [same-handle test](nikon-stream-cfg.md#stream-cfg-handle):
   F170 reaches node 77 without submission. These are job ordinals,
   not FE numbers or SIF ticks. No restart of this stream.
3. End precedes STOP by **307.338984 ms**. Neither STOP nor a later
   periodic packet directly caused this end.
   These observations are from the O schedule, not imported from J.

<a id="stream-slot"></a>
## What AVC actually read

**Emulated.** ZERO-based coded indices. In the 21-job overlap only
FE155 (37.018221376, develop 158) supplies the file. The replay
checks the exact six tone tables, matrices, gains, exposure 1.0,
RAW and MIPU Y/C hashes, 3,390 sealed row stores across both W8
rings, 75,090 reads from this developer via W3 → 2D and both W1
planes. W1 A0590000/A078FE00 → actual PX0 37.051658872, age
33.437496 ms (W1 7.232024 ms), newest FE156. The capture tap
alone is insufficient. Check the real read, slice, guest samples,
both FAT copies and independent FFmpeg hashes with and without edits.
**15 coded, 14 shown, 14 skips, one unique image**. The first
sample is edit-hidden; all 14 presented samples reference it.

* Owner packet **18** carries A1C22800/A1E22600. IIP channel 0
  already took row 1 at turn 162 (37.277990736, different address).
  103BEB38 posts the new Y at 20102244 at 37.323302912, **after**
  turn 163. Last take: turn 164, row 3, 37.344730736, valid FE164
  at A2295800/A2495600. FE165 produces W8, not another W1.
* CPU1 103BEA3C clears the CH_START bit (121 → 120) at
  37.348310792 and 103BEC36 clears IN_MODE 96 ns later.
  At 37.378100736 the model sees both zero. No next row-1 take
  before replacement at 37.999977600. Assignment was not a write.
* Slots 32/33 get the packet pair at 37.418828688/808. Predicted
  PX15 37.552158872, actual sync and NAL **37.552130536**
  (−28.336 µs); read at the corresponding 37552 ms line, 166.865272 ms
  after end. No observed overlapping writer to either plane. Both
  loaded hashes match their respective all-zero arrays, as does
  the independent 3,110,400-byte tap. Latest RAW 165, **no source**
  for PX15. Bank ACK 18 at 37.618892960 does not certify publication.

<a id="stream-worker"></a>
## Why there is no sample 15

**Static + emulated, C1.62 W.** The error is already latched *before*
the blank IDR; it is not evidence that Nikon rejected black pixels.

1. 19 successful enqueues, 19 offers and 19 corresponding successful
   pops. Verify the actual pointer pairs and triplets, not a ratio.
   104A3916 hands group six to the device as **18,16,17** (3/1/2);
   packet 16 does have FE160, but is not first. These triplets are
   not GOPs. ACK 15 at 37.518807552 follows emission 14.
2. Next refill pops 19, then attempts 20 and 21 both return R4=0
   at 104A386A. Original code reuses the last pointer on each miss,
   sends 200h twice at 104A3894 → 1035BA38 on C1D3F088, LR
   104A3899. Triplet 19,19,19 is not proof of three picture reads.
3. 104A404A sees **240h** in state 4, result cursors 15/14, staged
   count 14. Bit 6 is serviced first. Copy number 15 fills the
   threshold of 15, emits 420C0003. Bit 9 then takes the state-7
   path; at 104A41F8 the cursors are 15/15, count zero. 420C0082
   follows. The separate 420C0001 lifecycle notice is not another VCL.
4. Verify the slice hash in the actual callback, not just model
   output. PX15 makes result slot 16 (196-byte record, after-copy
   witness 104A3DE0). At 104A4190 state **7 ≥ 6** takes 104A4192
   → 104A41A2, skipping 104A419E BL 104A39D8. The next two callbacks
   advance to slots 17 and 18; consumer stays 15 and count zero.
   **First missing transition: result ring → staging**, not FAT.
5. 20 model emissions before STOP, 23 before close, 329 through
   48 s including 22 IDR reads. 206 witnessed result VCLs match
   the corresponding emitted hashes. Only the first 15 reach
   staging. Verify one accepted group, matching writer spans, one
   successful queue post, one 15-entry file table and 15 successful
   container submissions. Four later 420C0002 cleanup notices are
   not samples. Do not extrapolate 329 guest deliveries.

**Static, both builds.** Five worker slices at C1.62 104A3816,
3944, 39D8, 3D74, 404A match C1.70 at +ED0 after checking 30
branch targets and neutralizing their encodings. Check controller
and buffer literals separately. This does not transfer a runtime
underrun, mode decision or recording outcome to C1.70.

<a id="stream-relay"></a>
## From refill failure to the internal STOP request

**Prediction.** If the error drives the movie notification, the
same boot must show reason 5, then callback 6 on the registered
object, not the other 4000h path (callback 4) or initialization.
A periodic wake alone would not explain the reason byte.

**Static + emulated · C1.62 E, PASS.** Repeat the whole W check,
then follow the relay and [STOP owner](nikon-stream-stop.md#stream-stop-trace)
in E itself. The unclocked relay lies between the last slot write
at 37.519093904 and SIF at 37.544898512, **before** PX15 and RX.
Use CPU, register, stack and object observations, not those times
as timestamps for individual branches. Hex masks below.

| Executing path | Evidence on this boot |
|---|---|
| CPU1 refill worker | 104A41F4 sees state 4 and 240. After the state-7 store, 104A4208 tail-calls 10487C0A with (420C0082,0), same registers. 10487C36 sets **1000** on C1F56358. The preceding 420C0002 and 420C0003 set 100 and 40, respectively. |
| CPU1 outer worker | 104878C6 receives 100, then **1040**. 10487B50 tests bit 12; 10487B68 stores **5** at C181177C+1. The low halfword changes 0001→0501. |
| CPU0 → CPU1 | A subsequent **10** on the same wrapper (LR 10373043, compare the [timer path](nikon-ready-source.md)) wakes the worker. At 104879EE / 104879F8 the halfword advances 0501→0502. With reason 5, 10487A1E calls **6** via C1811780=10488007, the callback registered at 10487CF2. |
| CPU1 callback | Entry 10488006, LR 10487A21, same SP and arguments. 10488026 sets **4000** on **C1F565C8**. The later 420C0001 sets 80 on the first wrapper. Neither 1048804A nor 10488134 supplies this wake. |
| CPU1 movie worker | 104881CA receives 4000. 10488346 calls 1057B32A(0,43040109,3); receiver 10491620 sees 43040109(3), same SP and LR 1048834B. The next 1000 is on **C296B570**, a third object. |

No competing SET for either critical bit on its own wrapper in
the observed record. The snapshots 010000CF/010000CE describe
the two wrappers, not independent proof of kernel task identity.
Changing relay witnesses or adding competing SETs rejected 23/23
private mutations. This links the two failed pops to an internal
request, not to an immediate phase-4 post. **Inferred:** loss of
production can explain the finite input queue; the observation
does not prove an underrun is unavoidable whenever a graph retires.
There is no need to invoke an Ex MCU response to explain this wake.

**Static, both builds.** Twelve additional relay slices match with
13 more direct branch checks (17 slices / 43 branches total), plus
per-build literals. This is not a dynamic C1.70 error observation.

<a id="stream-two"></a>
## Counterexample: two reads after one START, no closed file

**Emulated, separate C1.62 guests.** Additional GDB sites on the
falling 3300 edge (G) or after START (T) change the schedule. G
accepts with live 1688=0, T with 1. Both reach 16 enqueues, last
packet A15AF800/A17AF600 (FE160, row 7 at 37.211263792). End
37.285142208 does not erase the existing W1. No forced retention.

| Run / coded index | RAW / develop | Latest RAW | AVC time (s) | RAW / W1 age (ms) |
|---|---|---:|---:|---:|
| G / 0 | 155 / 158 | 155 | 37.049267880 | 31.046504 / 4.841032 |
| G / 15 | 160 / 163 | 162 | 37.549687320 | 364.629000 / 338.423528 |
| T / 0 | 155 / 158 | 155 | 37.049982920 | 31.761544 / 5.556072 |
| T / 15 | 160 / 163 | 162 | 37.550389304 | 365.330984 / 339.125512 |

Each of the four loads passes the same register, W8, IIP and W1
checks; both runs emit distinct IDR VCL hashes. Changed samples:
222,018 Y (x208–1354, y399–630), 54,569 Cb and 54,372 Cr (both
x104–676, y200–314). The difference is real pixel data but **only
the changing test bars**, not motion in a natural scene. As a local
negative control, replay each of the two measured FE settings and
register sets with each marker, offline only: holding the marker
fixed reproduces the same RAW and both MIPU plane hashes in all
four combinations per guest. Nothing is fed back to the guest.

G/T STOP at 37.601706448 / 37.602155384. Both hosts PASS, closure
BLOCKED at 48 s, file proof **FAIL**. There is no MOV decode to
count. Do not combine these observations with O's successful close.
Similarly the single delayed packet in D yields no close. C1.70 S
starts Off, not a log source. No claim about physical DMA, cache,
10-bit input, uninterrupted ownership or real-camera timing.

<a id="stream-off"></a>
## Positive writer control, negative N-Log control

**Emulated, both builds.** Use the new [manual H1 observers](nikon-stream-stop.md#stream-stop-manual)
(Off, 39/40, **not** 39/42). If 15 is a hard limit of the writer,
these files cannot contain a verified second group. If 3024 pitch
means N-Log, the log reference must match these surfaces. Both
predictions fail. Check the actual Off register fingerprint, gain
4102, replayed FE/MIPU hashes, both rings, 75,090 reads per source,
W1, read, VCL, FAT and decoded planes separately.

| Guest | Enqueues with owners | PX0 / PX15 time (s) | Newest RAW at each load | STOP (s) |
|---|---:|---|---|---:|
| C1.62 | 39 | 39.728325456 / 40.228836288 | 236 / 251 | 40.002068616 |
| C1.70 | 40 | 39.762585888 / 40.263083664 | 237 / 252 | 40.001941680 |

Both MOVs bind packet 3 and packet 18 to FE228 and FE251, two
different decoded IDRs in 30 coded / 29 presented samples (28
skips). **Not a positive recording result:** the second Off RAW
itself occurs after STOP, at 40.196381088 / 40.196467144.
The control alone permits drain through file service. Do not
weaken the before-STOP log gate. Modeled exposure 1 / 16.765.
The historic C1.62 H1 is different: 27 coded, 26 presented and two
decoded sources, but the strict equal-clock check fails (43,240 PCM
frames vs 27,027 video ticks). Keep that failure; no audio repair.
Historic C1.70 H1 has the same MOV as the new C1.70 control.

## Reproduction and controls

Use the [producer recipe](nikon-producer.md), including its flags,
unchanged pinned offline build, fresh private outputs and read-only
inputs. O uses the original runner (SHA-256
a12f920c31f5264a75820aada1a9bd33722dab219de3b6c89d158c824fc0ff76).
Use `relink_nikon_stream.py` with no argument for X, `--inner`
for W, or `--outer` for E (includes the inner observations);
mount the existing patches at /patch and /owner. ELF hashes are
pinned in the relinker. Use `run_nikon_stream.py` (SHA-256
c5946c1e928d09d173739d485dedc144dde5ce4ab5a7c29d8d29a419a0f34fb1),
`LAB_STREAM=wire LAB_DUE=37600`, drop, nlog, single_162. D changes
only LAB_DUE to 38100 on X. G/T use the original ELF, LAB_STREAM
cfg/stop, respectively. Leave LAB_OWNER34 and LAB_TASK34 unset.

```sh
"$py" scripts/check_nikon_overlap.py "$O" --model "$model"
"$py" scripts/check_nikon_stream.py "$guest" --model "$model"
"$py" scripts/check_nikon_stream.py "$manual_observer" --off-control --model "$model"
"$py" scripts/check_nikon_stream_boundary.py "$O" "$passive"
"$py" scripts/trace_nikon_stream_worker.py "$master162" "$master170"
"$py" -m unittest discover -s tests -p test_nikon_stream.py
```

The boundary check is intentionally O-specific. The separate file
gate accepts either master, one admitted withdrawal session, either
STOP sender and the recorded length. It does not choose a better
later IDR. It reports process, closure and picture verdicts separately.
Public negatives include repeated or reversed generations, a shifted
group, missing non-selected ring rows, FIFO substitution and corrupted
triplets. Review exposed a gap between IIP seal and AVC: moving
a later W8 store over either retained plane or inserting an orphan
W1 path used to pass the source checks. Check every observed MIPU
store (including preview) against both active AVC planes by line
order **or** clock interval, from W1 or since boot for blank reads.
Reject unmatched W1 paths. This cannot exclude unmodeled bus masters.
Private in-memory edits to controller, channel cutoff, VCL,
group/file records, refill, event and result witnesses: 82/82 rejected
on X and 156/156 on W. Next: separate initial lane withdrawal from
input starvation using a stock recording control with ongoing work.

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-stream-boundary",
  "label":"Separate lane teardown, an unfilled W1, stock refill failure and guest MOV publication",
  "anchor":"nikon-stream-boundary",
  "runs":{"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}},
  "conditions":"O cold replay; X/W/E passive and G/T GDB controls. Paired worker and manual H1 checks; S is a negative.",
  "limits":"Run PASS is a bounded audit. Two-source file FAIL. Not hardware.",
  "scripts":["scripts/check_nikon_overlap.py","scripts/check_nikon_stream.py","scripts/check_nikon_stream_boundary.py","scripts/check_nikon_stream_stop.py","scripts/relink_nikon_stream.py","scripts/run_nikon_stream.py","scripts/trace_nikon_stream_worker.py","scripts/check_nikon_producer.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_lineage.py","scripts/check_nikon_cold.py","scripts/nikon_stream_cfg_probe.py","scripts/nikon_stream_stop_probe.py","scripts/run_nikon_drain_stage.py"],
  "nodes":[
    {"id":"claim.nikon-stream-cold","builds":["C1.62"],"label":"The cold repeat and passive repeats reproduce O's closed single-source MOV.","anchor":"stream-cold","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-stream-retirement","builds":["C1.62"],"label":"The changed selection reaches the manager, job 9 release and matched MIPU cancellation before STOP.","anchor":"stream-retirement","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-stream-blank","builds":["C1.62"],"label":"PX15 loads zero Y and C from an assigned pair never taken before channel shutdown.","anchor":"stream-slot","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-stream-worker","label":"Selected refill, result, staging and notification code matches after direct branch normalization.","anchor":"stream-worker","hypothesis":"supported","evidence":["static"]},
    {"id":"claim.nikon-stream-relay","builds":["C1.62"],"label":"The 420C0082 error sets reason 5. The next tick invokes callback 6, leading to 43040109(3) before RX.","anchor":"stream-relay","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-stream-underrun","builds":["C1.62"],"label":"In W two failed pops signal 200h. The worker completes group one then enters state 7 before the next IDR result.","anchor":"stream-worker","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-stream-staging","builds":["C1.62"],"label":"The second IDR failed only after staging at the guest filesystem.","anchor":"stream-worker","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-stream-second","builds":["C1.62"],"label":"In separate G and T guests two different log sources reach AVC; the second reads a completed W1 after MIPU ends.","anchor":"stream-two","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-stream-intact","builds":["C1.62"],"label":"No observed intervening W8 active rows overwrite the two input surfaces in G or T.","anchor":"stream-two","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-stream-off","label":"The manual Off controls publish two different decoded sources; the second RAW follows STOP.","anchor":"stream-off","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-stream-file","builds":["C1.62"],"label":"The tested arms deliver two verified N-Log sources in one closed MOV.","anchor":"stream-two","hypothesis":"refuted","evidence":["emulated"]}
  ],
  "edges":[
    ["exp.nikon-stream-boundary","depends_on","exp.nikon-overlap"],
    ["claim.nikon-stream-cold","depends_on","claim.nikon-overlap-picture"],
    ["claim.nikon-stream-retirement","depends_on","claim.nikon-stream-merge"],
    ["claim.nikon-stream-retirement","depends_on","claim.nikon-stream-handle"],
    ["claim.nikon-stream-blank","depends_on","claim.nikon-stream-retirement"],
    ["claim.nikon-stream-underrun","depends_on","claim.nikon-stream-worker"],
    ["claim.nikon-stream-relay","depends_on","claim.nikon-stream-underrun"],
    ["claim.nikon-stream-relay","supports","claim.nikon-stream-stop-owner"],
    ["claim.nikon-stream-relay","supports","question.nikon-overlap-stop"],
    ["claim.nikon-stream-underrun","refutes","claim.nikon-stream-staging"],
    ["claim.nikon-stream-second","depends_on","claim.nikon-overlap-w8-rows"],
    ["claim.nikon-stream-second","depends_on","claim.nikon-stream-intact"],
    ["claim.nikon-stream-off","depends_on","claim.nikon-stream-stop-manual"],
    ["claim.nikon-stream-file","depends_on","claim.nikon-stream-second"],
    ["claim.nikon-stream-file","depends_on","claim.nikon-stream-cold"]
  ]
}
```
</details>
