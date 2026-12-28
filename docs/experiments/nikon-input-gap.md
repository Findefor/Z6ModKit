<a id="nikon-input-gap"></a>
# Stage 41 · Can one recording bridge producer 21 to 10?

**No in the observed transition.** Checking the archives and the two
original masters: **PASS**. Two confirmed, different, visible log images
from graph 10 in one closed guest MOV: **FAIL** on both builds, zero
confirmed. No demonstrated 21 + 10 handoff either. No C1.70 equivalent
of full C1.62 R is implied. These are original software decisions on an
offline stand with modeled devices and a diagnostic encoder. Not a
physical capability or impossibility result. Graph numbers are decimal.

The [worker](nikon-avc-worker.md) tests one versus two misses, priority,
recovery and guarded service. The [manager](nikon-manager-gap.md)
separates release, completion and a new start. Here the independent
clocks are joined **only within each recording**.

<a id="input-gap-clock"></a>
## What was left at the first failure?

**Emulated.** Full display37/162R, SHA-256
`7c74a70e7a0af9eb3efe1df0a3360f7ebc26227a5f798157e77a682baa744a09`.
Integer virtual ns. Each unclocked refill instruction is independently
bracketed by adjacent TP/OW records, not rounded to a nominal FPS.

| Observation | ns | Unassigned outer / inner; interpretation |
|---|---:|---|
| Accepted START | 36675315032 | REC, not an encoder-state witness |
| Last job-9 publication entry | 37323274496 | Not last submit |
| Release entry | 37348172752 | 0 / 3; 18 accepted, 15 assigned |
| F169 submit / accepted return | 37349782240 / 37349874688 | Last copy, ordinal 19 |
| Channel end | 37385265264 | Four not yet consumed; 0 / 4 by next marked refresh |
| F170 refresh | 37388048232 | +30=1, +34=20; **no** submit |
| ACK12 → attempts 16–18 | 37418722152–37418828688 | 0 / 4 → 0 / 1; assign 18,16,17 |
| ACK15 → attempt 19 | 37518807552–37519093080 | 0 / 1 → 0 / 0; real hit |
| First failed attempt **20** | 37518807552–37519093080 | 0 / 0; reuse, SET 200h |
| Failed attempt 21 | 37518807552–37519093080 | 0 / 0; reuse, SET 200h |
| State 7 observed after 240h | 37519093904–37544898512 | 15 staged and handed on, staging count now 0 |
| PX15 / result 16 in ring | 37552130536 / 37552130536–37578255456 | Packet 18 is blank; 16 not staged |
| ACK18 → attempts 22–24 | 37618892960–37619000072 | 0 / 0; three real failures, state 7, still REC |
| Mode-10 F1 pool readback | 37687877728 | 0 / 0; not allocation start, admission or data |
| STOP entry | 37692604248 | 0 / 0; five misses so far |
| Attempts 25–27 | 37718934912–37719092504 | Three more, **after** STOP |

**19 < 20 < 21** by instruction order; there is no timed record
between them. Miss 20 precedes readback by **168784648–169070176 ns**;
the state-7 observation precedes it by at least **142979216 ns**.
End → readback = **302612464 ns**, readback → STOP = **4726520 ns**.
At end, the placement of the last transfer is already bounded by
37351962760–37378100736. F169 setup preceded release. F170 was in
flight too, but there is no F171 or second eligible job with +34=21.
[W alone](nikon-stream-cfg.md) additionally sees the two node-77
functions and the wait-word reason for skipping F170. Do not copy
that reason into R. The last matching FHD W1 precedes release; a
hypothetical submit does not fix a missing W1.

Both requests before readback are **observed**. At the same demand
two extra descriptors would cover 20/21 only; five would cover through
24, **not** prove arrival, usable pixels, or a working handoff. The
counterfactual schedule after a successful 21 is a forecast, not an
observation. After failure even the third assigned bank can be real
without retiring a result. In R the next empty-bank services stop
after attempt 27; 202 result-copy and test probes are not 202 new
inputs, staged results or MOV samples.

<a id="input-gap-queues"></a>
## Two queues and two banks

**Static.** EG1850 load base 10020000h. Hex Thumb runtime PCs below;
file offset = PC − 10020000h, e.g. 10488234 / 10487364 correspond
to 468234 / 467364. Independent hashes and instruction checks.

| Route | C1.70 | C1.62 |
|---|---|---|
| Two lanes, 60 × 32 B constructor call | 10488A82 → 105537A4 | 10487BB2 → 1054FBE0 |
| Lane 0 push success return | 10488D0A | 10487E3A |
| Peek, copy, remove one | 1048821C, 10488228, 10488234 | 1048734C, 10487358, 10487364 |
| Adapt to 20 B, call, veneer, offer | 10488238, 10488286, 104A5210, 104A43E2 | 10487368, 104873B6, 104A4340, 104A3512 |
| Inner put / get | 104A50EA / 104A518C | 104A421A / 104A42BC |
| Outer clear call (teardown) | 104883CE | 104874FE |

A removal is **before** the adapter call; there are error exits.
No per-removal clock. Report the inferred outer residue through
each **offer**, including a possible in-transit element, not an
instantaneous outer RAM depth. Balance is conditional on the
constructor-empty lane and the observed single feed. No competing
lane, early drop or reset is required to explain any snapshot.
All successful copies reconcile to ordered offers and every available
ring and bank snapshot. First snapshot: both banks, 150 payload words
and both cursors zero. No detected in-window reset. A full inner ring
would roll back; there are 29 usable positions, not 30. At teardown
the [04h path](nikon-avc-worker.md#avc-rearm) resets the inner queues.
Do not place that clear at job release or infer a precise reset time
from silence at the tail.

**Emulated.** Rejoin per-boot activation and registration continuity,
node-1 setup, frame, work and CFG at refresh, node-77 wait/dispatch
and subsequent refill on the same work, SP/descriptor at the BL and
successful inlet guard and packet copy. See [the distinct node-77
checks](nikon-reroute.md). A 170T startup work lacks the intervening
RGB-init probe; not a color inference. R's last marked frame has
no observed submit. The alternative callback path at a skipped job
is not proved by absence of a BL. Check 32-byte packet including
zero tail, inner offers by cursor and caller, every successful pop
by ordered Y and C and both pitches, every miss by fallback and SET,
3,1,2 rotation, busy words, six MMIO writes and alternating ACK.
Only **successful** pops debit the inner queue.

| Boot (stage) | F range; +34 not submitted | BL / accepted / offers | Attempts / hits | Residual outer / inner¹ | ACK intervals (ns)² |
|---|---|---:|---:|---:|---:|
| 162R (37) | 151–170; 20 | 19 / 19 / 19 | 27 / 19 | 0 / 0 | 100041952–100114128 |
| 170T (40) | 6–53; 1 | 47 / 42 / 42 | 39 / 39 | 0 / 3 | 100101248–100153728 |
| 162U (40) | 9–82; none | 74 / 69 / 69 | 66 / 66 | 0 / 3 | 100048392–100160672 |

¹ At last accounted operation, **not** after a measured clear. Five
trailing guard-3 calls in each Off control did not copy. Peaks 1 in
transit and 5 inner in all three. ² Receipts associated with programmed
banks only. Last two assignments in T/U lack subsequent retirement
receipts; not counted as released. No extrapolation to stage-34 162C.

Distinct accepted Y/C pairs: 19, 39, 54; addresses do recur. At each
assignment count outstanding **programmed uses** across the two banks
until their respective ACKs, separately from actual sampled AVC reads.
T/U peak one per pair. R has three uses of 19 in bank group 7,
**six** pending across groups 7/8 and again 8/9, but just one genuine
pop of 19. ACK does not prove a physical read. Group 6 is outstanding
at ACK15; it is **not** a spare triple. In particular PX15 selects 18,
not the repeated 19. [Comparison methods](../nikon/native-comparison.md#input-gap-sources).

<a id="input-gap-control"></a>
## Would later STOP be enough?

**Emulated, separate C1.62 boots.** Prediction: if STOP alone cuts
supply, delaying it past another service must expose additional
successful inputs. Recheck the [matched X/D wire contrast](nikon-stream-wire.md)
rather than sweep a timer. X and D have the same accepted START, end,
all 19 accepted timestamps and pairs, ACK15 and first repeated bank
(37519093080). D moves STOP to 38101015688 (+408411440), yet no
additional accepted entry or post-START mode-10 pool readback.
Nine programmed groups in X, 68 in D; **not** evidence of new input.
No direct IN35 pop account in X/D. D closure **BLOCKED**. The different
W observer and full R agree on acceptance and the first three critical
pop intervals; no claim that every instrument is neutral. G and T
(**stage 35**) each copy only 16, repeat at bank group 6, 67 assignments,
two log images reach the model encoder, neither closes by cutoff.
Both **BLOCKED**. Do not turn G/T into a movie by combining logs.

Thus no new cold run on this branch: existing stock observations already
falsify survival on reserve or delayed STOP. [Manager state 4](nikon-manager-gap.md#manager-serial)
excludes overlapping admission through the tested entry. In R even
the original dispatcher's return is later than miss 20. Preparation
of 10 does not reach node 1 before STOP; no acceptance time to quote.
The next refresh on the same frame and CFG is **29**. No saved input
has been identified that selects the following different policy in
this configuration. No new timing, control-field or schedule intervention.

<a id="input-gap-policy"></a>
## What would select the guarded worker?

**Static and isolated execution, both builds.** A separate necessary
test beyond [the guarded worker](nikon-avc-worker.md#avc-guard):
does a stock upper path produce its opener bytes **without changing
the FHD preset**? Yes at the following conditional checkpoints, not
demonstrated in live REC. All property numbers and offsets here are hex;
**18 decimal** = 12h, not graph 18.

| Checkpoint | C1.70 | C1.62 |
|---|---|---|
| Rule record / callback | 11906C88 / 1032C92A | 118EE3D0 / 1032BFB6 |
| Getter call / notification receiver | 1045A968 / 1045AE92 | 10459A94 / 10459FBE |
| Snapshot / mapper | C296E4C8 / 10459E2E | C296B808 / 10458F5A |
| Zero request / alternative tail via veneer | 103197CE / 103198BE → 10662E50 | 10318E5A / 10318F4A → 10665B64 |
| Request store / compatibility function | 1045B97E / 1045A4E4 | 1045AAAA / 10459610 |
| Construct request / BL lower | 1045A7E2 / 1045A880 | 1045990E / 104599AC |
| Lower / first session copy completed | 10492892 / 104893F6 | 104919C2 / 10488526 |
| Opener / second copy completed | 10488BCA / 10488BDA | 10487CFA / 10487D0A |

The nine-key list starts 1B0C, 2, 1623. Run the callback to the
publication call boundary, not through the service. In this rule
R1+4 low byte supplies the ordinary candidate; the special remaps
select 29–32 decimal, not 18. The key list supports **2** as the
candidate source, not a sampled live key-2 write. Neither 2 nor
1623 is in the saved journal; descriptor defaults FFFFFFFF / 0
are not live measurements. Feed just the returned key and value
to a separate notification fixture. Stop after unlock before event
posting. The stock receiver stores snapshot+17. Mapper inputs as in
[the normal movie checkpoint](../../scripts/avc_producer_config.py):
dimension 1, rates 4/4, quality switch 1 and valid byte 1.
For request 0 the following results agree independently:

| Candidate (decimal) | 1623 | format+10 | Compatibility at pointed byte +1C0 = 17 / 18 / 19 | Opener +64 / +65 / +70 | Preset +66..68 |
|---|---:|---:|---|---|---|
| 0, 17 or 19 | unchanged | 0 | 1 / 1 / 1 | 0 / 1 / 0 | 1 / 2 / 0 |
| 18 | 18 | 1 | **0 / 1 / 0** | **1 / 0 / 0** | 1 / 2 / 0 |
| 18 plus special remap | 29 | 0 | 1 / 1 / 1 | 0 / 1 / 0 | 1 / 2 / 0 |

Compatibility uses a matching synthetic companion (bytes +5,+6,+9,+14
= 1,4,1,0) and varies only its pointed byte. The independent lower
construction continues **even for counterfactuals**: enter after
resource checks with format at R4, request object at R5 and empty
auxiliary fields. Follow the actual BL and require the complete
128-byte copy. Enter the separate opener call and compare all 128
bytes again before signaling. Only snapshot lock/unlock are stubbed.
No dispatch, allocation, mailbox delivery or intervening scheduler
is inferred. Requests 1/2 with the same snapshot inputs also give
1/0/0 but the mapper now produces **2/5/0**, not the target preset.
Replaying zero after the alternatives restores the initial output.
R/T/U lower and opener observations bind stack, object addresses and
1/2/0, **not** the unprobed flag bytes. Their actual worker states
3→4 distinguish the applied policy.

**Next discriminator:** identify the stock producer of the live
key-2 candidate and pointed +1C0 at ordinary FHD START. Can a single
legitimate shooting-mode selection supply **both** 18s while retaining
1/2/0, log eligibility and the tick source? Require a matched normal
control, then 1→2, a withheld short refill and a successful retry on
three new entries. Reject if either byte disagrees, admission fails,
the preset changes, 3→4 persists or ticks cease. This is not a recipe
to set either cell. Even success would not establish a new producer,
correct color, W1 delivery or publication.

<a id="input-gap-replay"></a>
## Recording boundary and reproduction

**Model and emulated.** No new mode-10 consumer with a log candidate.
No reason to reinterpret an isolated RGB setup as live pixels.
Fresh [full R checks](nikon-display-frames.md#display-log) rebind FE155
on **21** after START, both planes, W8/IIP/W1, actual AVC input,
VCL and original guest writer to the FAT file, then decode with and
without edits. Hidden first IDR, 14 dependent presentations, **one**
visible source. 15 coded FHD 30000/1001 High 8-bit 4:2:0, 24024 PCM
frames at 48 kHz, both tracks 0.5005 s; not scene synchronization.
QEMU completion verified separately. FE165 is not a second published
image. [T and U](nikon-mode10.md#mode10-movie) are working Off
controls, **not** mid-record transitions. U has 12 mixed rows in
its second group. Historical 162C lacks the intervening staging probes.

Use the host [storage guard](../research-storage.md), pinned environment,
original master paths and immutable inputs. Each invocation below is
a child of that guard (1 GiB for in-memory checks, 3 GiB with selected
historical rows and private movie recheck). No guest boot or new capture.
Pass the original model checkout as MODEL, not an updated dependency.

```sh
"$PY" -B scripts/trace_nikon_avc_policy.py C1.70 "$M170"
"$PY" -B scripts/trace_nikon_avc_policy.py C1.62 "$M162"
"$PY" -B scripts/check_nikon_input_gap.py 170T "$M170" work
"$PY" -B scripts/check_nikon_input_gap.py 162U "$M162" work
"$PY" -B scripts/check_nikon_input_gap.py 162R "$M162" work --compare --model "$MODEL"
```

Without --model there is **no** file verdict. Restore only R's original
derived rows for that option, verify the decompressed digest and release
the temporary view after comparison. --compare checks five distinct
stage-35 controls; omit it for the single-boot ledger. The two companion
cards give their own commands and isolation boundaries.

<details>
<summary>Evidence graph · producer and consumer handoff</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-input-gap",
  "label":"Native supply balance, first missing input, guarded startup and the 21 to 10 recording boundary",
  "anchor":"nikon-input-gap",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_input_gap.py","scripts/trace_nikon_avc_policy.py","scripts/avc_producer_config.py","scripts/check_nikon_saved_format.py","scripts/check_nikon_launch.py","scripts/check_nikon_phase_entry.py","scripts/check_nikon_reroute.py","scripts/check_nikon_stream.py","scripts/check_nikon_display_frames.py","scripts/check_nikon_decision_frames.py","scripts/check_nikon_owner.py","scripts/check_nikon_stream_boundary.py","scripts/nikon_display_packets.py"],
  "conditions":"Full R on C1.62 vs separate W/X/D/G/T controls; mode 10 Off in 170T and 162U; independent stock mapper, companion and lower opener checkpoints.",
  "limits":"No new boot. Occupancy by conservation plus snapshots, not a lane-depth probe. No live source of the guarded policy, successful log handoff, or physical encoder claim.",
  "nodes":[
    {"id":"object.nikon-policy-check","label":"Original upper format compatibility function","space":"runtime-code","anchor":"input-gap-policy","addresses":{"C1.70":"0x1045A4E4","C1.62":"0x10459610"}},
    {"id":"claim.nikon-input-short","label":"In full R attempt 20 fails and five slots are missing before mode-10 pool readback.","builds":["C1.62"],"anchor":"input-gap-clock","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-input-bank","label":"An assigned bank or repeated plane pair is additional unassigned input.","anchor":"input-gap-queues","hypothesis":"refuted","evidence":["static","emulated"]},
    {"id":"claim.nikon-input-wire","label":"Later STOP in D adds an accepted descriptor over X.","builds":["C1.62"],"anchor":"input-gap-control","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-policy-match","label":"On copies 1623h=18 can give FHD guarded opener bytes but also requires a matching pointed byte at the format gate.","anchor":"input-gap-policy","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"question.nikon-policy-source","label":"Which ordinary shooting mode, if any, supplies both 18s and guarded issue during FHD REC?","anchor":"input-gap-policy","hypothesis":"open","evidence":["static","emulated"]}
  ],
  "edges":[
    ["exp.nikon-input-gap","depends_on","exp.nikon-avc-worker"],
    ["exp.nikon-input-gap","depends_on","exp.nikon-manager-gap"],
    ["exp.nikon-input-gap","depends_on","exp.nikon-mode10"],
    ["exp.nikon-input-gap","depends_on","exp.nikon-reroute"],
    ["exp.nikon-input-gap","depends_on","exp.nikon-stream-boundary"],
    ["exp.nikon-input-gap","depends_on","exp.nikon-display-frames"],
    ["claim.nikon-input-short","depends_on","claim.nikon-avc-miss"],
    ["claim.nikon-input-short","depends_on","claim.nikon-manager-delay"],
    ["claim.nikon-input-short","depends_on","claim.nikon-input-bank"],
    ["claim.nikon-input-wire","depends_on","exp.nikon-stream-wire"],
    ["claim.nikon-policy-match","depends_on","object.nikon-policy-check"],
    ["claim.nikon-policy-match","depends_on","claim.nikon-avc-guard"],
    ["question.nikon-policy-source","depends_on","claim.nikon-policy-match"],
    ["question.nikon-policy-source","depends_on","claim.nikon-input-short"]
  ]
}
```

</details>
