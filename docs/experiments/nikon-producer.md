<a id="nikon-producer"></a>
# What actually stops after HDMI withdrawal?

**Stage 34 · C1.70 discovery, C1.62 confirmation · offline FHD
30000/1001 STANDARD · stock EG.** The gap in [#99](nikon-preroll.md)
combines a real stream stop with a blind spot. The controller explicitly
cancels the outgoing request. The model stops developing at the next
tick. A smaller preview can then run without any numbered FHD job.
A later card request is neither necessary for the preview nor sufficient
to preserve the old profile.

<a id="producer-gap"></a>
## Reopening the exact archive, not substituting a similar run

The prediction for uninterrupted FHD was contiguous develop IDs.
Instead, **one** ID is missing from each FHD list but present in
`VF store`, between two channel-8 commits. Times in this card are
guest virtual seconds, never joined by proximity between guests.

| #99 early STOP guest | C1.70 | C1.62 |
|---|---:|---:|
| Upper cache allows | 36.083355568 | 36.083327192 |
| Last N-Log FE / develop | 132 / 135 at 36.225832768 | 137 / 140 at 36.392598768 |
| Smaller develop, two stores | **136 at 37.860005000** | **141 at 37.894217000** |
| First Off FHD FE / develop | 133 / 137 at 39.829615000 | 138 / 142 at 39.828601000 |
| SIF ticks between FHD jobs | 108 | 103 |

Mode pool suffix 21 → 29 → 10 → 29. Bus shape 034E05E4h, pitch
05F0h. Two disjoint ring destinations, each 1508 active bytes,
846 Y and 423 C rows, pitch 1520. Then 046A07DEh, pitch 07E0h.
The smaller stores precede the second REC intent. No numbered RAW
or register dump for that development in #99. Its profile and timing
of its setup cannot be recovered just from these stores. Guest
transition **PASS**; historical process exit **BLOCKED**. No change
to the earlier pre-roll result.

**Observer and model.** In the pinned `expeed6_mipu.c` the changing
test pattern increments its generation only for 2022×1138 FE-B from
6064×4040. The develop counter advances before the 2014×1130
`LAB_BARS` test. `VF job` additionally needs the FE byte witness.
The FE cache key otherwise depends on geometry, companding, addresses,
exposure and gains, not a changing sequence. The stream can reuse
its output and suppress duplicate stores at a destination. New probes
observe actual FE-B renders independently of numbering, FE-A renders,
SIF holds, stream callbacks and guest MMIO. The smaller return renders
1516×854 once, unnumbered. **Zero is the marker for no sequence ID,
not RAW generation zero.** A sensor timer is not an acquisition.

<a id="producer-owner"></a>
## Who asks for the stop?

**Static + emulated.** Original Thumb runtime addresses, C1.70 / C1.62,
hex; subtract 10020000 for EG file offsets, not for RAM or MMIO.
Modes and ordinal counts are decimal. J repeats #99's key times
**without pre-roll**, with stack and source probes. It is not a trace
of the archived binary. In J the following identities match within
each single boot, not by sharing an address across requests.

1. In phase 0 the changed path calls the live mode selector at
   10321E42 / 103214CE. It returns the next mode in R0, saved as R6.
   The bytes at CFG +0,+1,+107,+AC,+46C,+46E,+46F,+4D8 are
   1,0,0,1,1,0,0,1. The caller passes a stack record with byte 29
   to 103D2F1E / 103D20EE (BL 10321F16 / 103215A2). The same path
   with the same tested bytes but phase 1 requests 10. The post
   stack contains the selector's CFG, saved R6, both return links
   and that record at SP+50h. Phase 6 uses a different caller.
2. Manager C1864CD0 / C1864858 offsets +1,+2,+4,+5 are state,
   current mode, command, **saved** mode. 103D2C52 / 103D1E22
   saves the outgoing mode and posts 8000h at 103D2ED4 / 103D20A4
   to C237A754 / C2377AD4. At post: 2,21,2,21. At bit-15 dispatch
   103CF0AC / 103CE27C: **4,29,2,21**. States 3/4/6, commands
   1/2: 103CE324 / 103CD4F4 calls 10266076 / 10265F3A with
   (+5, +4 minus one), here **(21,1)**, not (29,1).
   The next two dispatches in J are (29,1) and (10,0).
3. Outgoing flags at C18647BC / C1864344 +10h = 16h. Bit 4
   selects stream release: 10264962 / 10264826 maps 21 to job 9,
   102BEFE4 / 102BEC30 releases it. After the 1000h wait path,
   bit 2 reaches cancellation at 102C18DE / 102C152A, channel 0,
   callback 102646CD / 10264591, mask at +20h = 110000h.
   This is the outgoing **IIP registration** and a separate
   **MIPU cancellation**, not one event or a W8 ownership proof.
4. CPU0 path 102E7FB8 / 102E7CAC → 10387896 / 10386B82. Queue
   Q=C1D52938 / C1D4FEB8, request K=C2379568 / C23768E8.
   1036AD8A / 1036A58E publishes reason 1 for K; the lookup at
   1036ADD6 / 1036A5DA tests active/key/reason across 16 triples
   at Q+28h+64h. A different concurrent request is not the match.
   CPU1 at 102E706C / 102E6D60 sees found=1, SP+4/+8 = 40h/1,
   R11=K. Only the matching reason-1 case writes zero to
   20380000h+84h (PC 1036C124 / 1036B928), followed by drain writes.
5. **Model boundary:** next tick sees halt and a valid job, ends
   streaming and deletes its timer **instead of** redeveloping.
   It raises status. CPU1 acknowledges 014A0002h at +24h
   (1036BAFC / 1036B300), takes callback 102E719A / 102E6E8E,
   notifies Q with 80h, sees SP+4/+8 = 80h/1 at 102E7084 /
   102E6D78 on the same stack, then resets +0 to 3. No claim
   that silicon drains on this tick or that the wait guarantees
   physical buffer completion.

**Isolated original-code controls, 27 per build.** Synthetic RAM and
logged MMIO, never a change to the recording guest. Stale key in
a vacant entry, other key, last slot and miss; found/reason
(1,1), (1,0), (1,2), (0,1) on channels 0 and 1, then both starts.
Only the first case halts the selected channel (stride 40000h).
Drain words 80h, 190h vs 10h, 100h select different exits. Test
three admitted state/command pairs vs state 2 and command 0.
Modes 10/11/21/25/29 select 9/9/9/9/6. Services outside each slice
are not part of that result.

<a id="producer-setup"></a>
## Who programs the next image?

**J, static + emulated.** Each new stream has ordinal 1. CPU0
refresh uses the new frame's work area W; the RGB initializer sees
R3=W+3C28h, R12=W+21Ch, LR 102D4921 / 102D456D. CPU1 command
42190802h supplies K+28 (28 decimal) to 102E750E / 102E7202.
102E823A / 102E7F2E reads six source pointers at K+634h. They
are W+9B4h + 412 × index, not just an equal hash at another address.
Match all six 410-byte RAM digests to the appropriate ROM slices,
the first pointer at the MMIO writer 1036EBD2 / 1036E3D6 (+3900h),
and all six completed, padded 412-byte windows. No assumption that
the source was never rewritten between probes.

Command 42190803h enters 102E7234 / 102E6F28. The stock start
writes +10h and +8 (PC 1036C108 / 1036B90C for the latter).
The modeled first run is at floor(start_ns / 1000) + 1000 µs.
Subsequent timer ticks are not separate guest start commands.

| J, within boot | C1.70 | C1.62 |
|---|---:|---:|
| Handler → 3300=0 | 36.062857840 → 36.063085984 | 36.081313264 → 36.081484344 |
| Cache 1:0 while log snapshot remains | 36.064265872 | 36.082489264 |
| 16A5=1 → 1688=0 | 36.067065520 → 36.067067264 | 36.146426632 → 36.146446688 |
| Updated snapshot | 36.069366096 | 36.148463696 |
| Post → take 8000h | 36.088976792 → 36.089783160 | 36.155507832 → 36.156388200 |
| Job 9 release entry | 36.089863608 | 36.156561072 |
| Last numbered log | FE128 36.092682824 | FE129 36.159944824 |
| Cancel put → match | 36.093079616 → 36.093219176 | 36.159732744 → 36.159993040 |
| +84h=0 → stream end | 36.093243432 → 36.126052824 | 36.159996608 → 36.193301768 |
| Notify → drain | 36.126084888 → 36.126114288 | 36.193305872 → 36.193360480 |
| First complete Off upload | 37.828490032 | 37.895777360 |
| Preview run → stores | 37.859845000 → 37.893215000 | 37.927770000 → 37.961140000 |
| Allowed condition → intent | 39.000485512 → 39.001251344 | 39.000587272 → 39.001471560 |
| Upper recheck passes | 39.694414736 | 39.694209672 |
| FHD Off upload → run | 39.795592928 → 39.829305000 | 39.794988968 → 39.829910000 |
| Accepted START | 39.914479992 | 39.915068544 |
| First numbered job after acceptance | FE132 39.929415000 | FE133 39.930020000 |

In particular a last log render can **follow** release entry but precede
the channel stop. In J, 52 SIF ticks (2 held) on each build between
end and restart, no observed FE-A or FE-B render or store there.
The first new table set is already Off **before** the allowed key.
There is no reason to infer a log image from the earlier scalar.

The regular configuration path (LR 102E811B / 102E7E0F, R2=0)
also passes K+28. But the subsequent table call gets **null** instead
of K+634h. From 31.5 s, J has 388 / 386 such pairs versus **four**
setup pairs each. Thus the frequency of refresh is not the frequency
of replacing six RGB tables.

<a id="producer-matrix"></a>
## Cold controls and the first missing condition

Same modeled ready card, scene, six EX inputs, defaults and observer
ELF. Ten recorded initial hashes agree within each profile and build;
only flash may differ between profiles. Lever at 20, class-1 HPD at
22, hold or remove at 36, end at 48. A–F share the same probe set.
No supplied OPEN, altered gate, buffer redirection, frozen image, or
retained profile. Counts are C1.70 / C1.62. A job is a numbered
developer observation, **not** a published or even stored frame.

| Arm | Requested HDMI 10, keys | Last wide FE | First return after halt | Active jobs / jobs with any W8 store / W1 events, by build |
|---|---|---|---|---|
| A | N-Log held, none | 484 / 485 | no halt | — |
| B | N-Log down, none | 128 / 128 | small / small | — |
| C | N-Log down, 39/42 | 128 / 126 | FHD / small | 3/3/3 · 62/61/60 |
| D | Off down, none | 126 / 125 | small / small | — |
| E | Off down, 39/42 | 128 / 128 | FHD / FHD | 3/3/3 · 3/3/2 |
| F | HLG down, 39/42 | 127 / 128 | FHD / small | 3/2/2 · 63/63/59 |
| H1 | Off held, 39/40 | 475 / 475 | wide again only after STOP | 20/20/20 · 20/20/20 |
| J | N-Log down, 35/39/41.96 | 128 / 129 | small / small | 62/62/58 · 62/62/59 |

**PASS** for those guest observations and host checks. Active means
job timestamp strictly between accepted START and STOP entry; stores
belong to those jobs, W1 counts are independent in-window events.
Neither count identifies the AVC source. H1 counts include wide jobs
outside recording in the wide column. All active jobs have Off, not
N-Log or HLG. Each falling arm releases job 9 and halts, including
Off. B restarts at 39.828282 / 39.886581 with no REC. In B there
are 111 / 113 SIF ticks (5 held each) between end and first run.
No fixed reconnect interval: C and J differ even on the same master.

**C.** Before disconnect 3300/16A5/1688/16BF = 1/0/1/0, cache
0:512 (HLG 1/0/0/1, 0:1024; wide Off 1/0/0/0, 1:0).
Report [0,18] → 3300=0 → new cache 1:0 with old depth and tone.
The output request resolves selector 1. 16A5 becomes 1, 1688
(or 16BF) clears, the later snapshot is 0/1/0/0. The order of
the typed change versus IIP release is not fixed: on C1.70 C,
release at 36.090322712 precedes the 36.091843584 log clear.

| C | C1.70 | C1.62 |
|---|---:|---:|
| Last wide → halt write | 36.093383880 → 36.094155056 | 36.115674824 → 36.118309600 |
| First new RGB set, Off | 41.795937912 | 37.852926752 |
| Condition → admission | 39.000496064 → 41.695123536 | 39.000504840 → 39.718693136 |
| First narrow FE | 129 at 41.830501000 | 127 at 39.954037000 |
| Accepted START → STOP | 41.914912456 → 42.001007056 | 39.941894528 → 42.003463432 |
| First FE strictly after START | 132 at 41.930611000 | 127 at 39.954037000 |

The scalar admits, the original upper request rebuilds a 1:0
decision, +A8 is clear, and opener +66..68 = 1,2,0. Both first
narrow jobs have **no** measured store; the next jobs have stores.
C1.62 FE127 thus fails even the store requirement. On both builds
the earlier decisive failure is **profile**, before testing whether
a later frame could survive to AVC.

Every numbered FHD job is checked against its own register dump,
all six padded ROM windows, the two matrices, CFA Q8, pre/post
values, tone offset and four gain windows, using the
[exposure experiment](nikon-exposure-profile.md) serialization.
The wide log and HLG controls have green pair 4103, Off 4102.
Model FE multiplier log or HLG → Off is **2.095 → 16.765**
on C1.70 and **1 → 1** on C1.62. These are not physical exposure
measurements. HD output pitch 3024 also occurs with Off and is not
a color or depth certificate.

### Key timing controls

I adds only owner probes to C1.70 C: direct FHD return, three
active Off jobs. K adds these probes and moves the first key to
36.087. L uses A–F probes and 36.086. Both have a second key at
42. On C1.70 K the first condition sees Off. In L the condition
at 36.092477392 consumes 1:0 with the snapshot still 0/0/1/0,
but the typed 1688 cleared at 36.089746960. The last log job
at 36.093383880 is before intent 36.100758496. Neither the old
snapshot nor this last job demonstrates an admitted log START.

On C1.62 K/L the key instead reads 0:512 **before** the handler.
A later cache read is not a second key condition. The 42 s key
starts Off at 43.943085008 / 43.942959832. Each has 122 jobs to
the horizon but no STOP or closed file: **guest closure BLOCKED**,
both host checks PASS. N repeats K with a third key at 45, same
acceptance, 32 active Off jobs and observed close, PASS. Never
infer a closed guest from a clean process exit.

The gap between cache and typed change in C1.62 L was **1.263 s**
(36.127020368 to 37.389710056), long enough to test another ordinary
key. This motivated [the separate overlap test](nikon-overlap.md).
Do not generalize the Off result of A–F to that intervention.
C1.70 M/P/R place the first key at 36.082/.083/.084 and the second
at 36.350. M and R also schedule STOP at 41. The first condition
rejects in each; R reads 0:512 even **after** 3300 falls but before
the cache changes. The live profile clears before the second
condition in all three. M and R close; P reaches Off START at
39.825947168, before the next FHD run, but no STOP by 48
(**closure BLOCKED**, host PASS).

### Hypothesis outcomes, not run statuses

| Prediction | Verdict in scope |
|---|---|
| H1 No more MIPU work after disconnect | **Refuted** as a permanent stop. A bounded stop of the original stream is supported. |
| H2 Continuous fresh RAW with only a disabled consumer | **Not supported** during halt in the model. SIF interrupts continue but render evidence stops. Physical sensor traffic unknown. |
| H3 Other job/route | **Supported** by the smaller preview before FHD in #99 and J; not present in every schedule. |
| H4 Normal reconfiguration | **Supported** by saved-mode dispatch, keyed cancellation, acknowledgment and new setup. |
| H5 Trace/model artifact | **Supported in part** by the geometry filter and FE cache; does not explain the original stop writes. |
| H6 START necessarily creates a new producer | **Refuted**. Card eligibility can change on an existing stream. New setup in C is not proof of a universal requirement. |

### Reproduction

Use the [stage 33 private build procedure](nikon-lifecycle.md) with
`scripts/relink_nikon_producer.py` and `scripts/run_nikon_producer.py`.
Observer SHA-256 f06b134e575180e53e8fb24ec1a679c39acb8ced64e258a45464b12e0ede71dc.
Use the same pinned upstream; no new codec. Enable LAB_ROWS, LAB_ROW_PC,
LAB_OWNER, LAB_INPUTS, LAB_BARS, LAB_BYTES, LAB_FIXTURE, LAB_W1 and
LAB_QMP_BARRIER (=1). Set LAB_LANE=170 or 162. Set LAB_OWNER34=1
only in I/J/K/N and LAB_TASK34=1 only in J. Use `capture`,
`--arm late` (A, H1) or `drop`, `--tone nlog` (Off: `off` for D/E/H1,
`hlg` for F), `--observer rec --depth 10 --end-at 48` and
`--schedule` from `SCHEDULES`. Use fresh private outputs per capture.
Each guest directory has a sibling .log and a replay/fixture.json.
Archive inputs are the original #99 early guests.

```sh
python3 scripts/trace_nikon_producer.py C1.70 "$M170"
python3 scripts/trace_nikon_producer.py C1.62 "$M162"
python3 scripts/check_nikon_producer.py C1.70 "$E170" 170A 170B 170C1 170D1 170E 170F \
  --H 170H1 --I 170I --J 170J --K 170K --L 170L --M 170M --P 170P --R 170R --S 170S
python3 scripts/check_nikon_producer.py C1.62 "$E162" 162A 162B 162C 162D 162E 162F \
  --H 162H1 --J 162J --K 162K --L 162L --N 162N
python3 -m unittest discover -s tests -p test_nikon_producer.py
```

Log SHA-256 prefixes A/B/C/D/E/F/H1, then I/J/K/L/M/P/R on C1.70
and J/K/L/N on C1.62:

```text
170 a8a0d648348d ef7692eaaeaa 51eccde1f537 2405b6f290d4 70ceb45de1be 1120e8aae088 bfc418e7f24e
    31bdd531d1ac e99c5357e484 624b0ae74f67 0a35a7b6f2c9 ca995bec23c2 7e59c031337e ea9f8f407ee8
162 6b0680f416a8 2e0c5a0745c1 fd4e7ae74200 c31327c5e29d f99bf1844f97 cc6966dab271 9c7bd3bf1149
    63c9477244ec 6dbe848a044f 47fa6a16edda 891702d94e17
```

Negative controls: each J rejects 20 mutations of live transitions,
task, cancellation, stack, CPU, setup and stream witnesses. An initial
checker ignored a changed K+28 in a non-setup call. All config/table
pairs are now checked, including the null-source path. Tests also
reject a bad preview plane, a different matrix, gain or exposure,
a wrong MMIO writer and an open guest presented as a completed one.

**Excluded attempts.** A first C1.70 C pilot failed during defaults;
added the FE-A probe and null-safe observer name comparison before
the matrix. C1.70 D and an exploratory 36.12/39.12 guest died by
SIGKILL; cause unknown. C1/D1 are complete cold repeats. In long
held Off H (39/42) both guests stop at diagnostic sync 63 (zero-based).
The selected slot is 32, not the sync log's slot 0. Y=B044E800h,
C=B064E600h. Y exceeds the diagnostic guard AFE00000h. Not a
firmware refusal. H1 is a shorter independent control, not a repair.

**Next:** what orders display withdrawal, the key and live +AC
production before the new mode request? Keep the unmodified ROM,
and track the source of each configuration, not just 1688.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-producer",
  "label":"Outgoing mode owner, MIPU stream stop and preview re-entry on HDMI withdrawal",
  "anchor":"nikon-producer",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_producer.py","scripts/run_nikon_producer.py","scripts/relink_nikon_producer.py","scripts/trace_nikon_producer.py","scripts/check_nikon_preroll.py","scripts/check_nikon_lifecycle.py","scripts/run_nikon_lifecycle.py","scripts/relink_nikon_lifecycle.py","scripts/run_nikon_ddc.py","scripts/check_nikon_rec.py","scripts/check_nikon_cold.py","scripts/check_nikon_reverse.py","scripts/check_nikon_fidelity.py","scripts/check_nikon_exposure_profile.py","scripts/check_nikon_live_color.py","scripts/analyze_frame_producer.py"],
  "conditions":"FHD30 STANDARD, qualified 10-bit display at 22 s, retained or removed at 36 s. Matched A-F and separate timing and owner controls.",
  "limits":"The archive lacks process exit evidence. Sensor render and drain timing are model behavior. Conditional overlap is a separate experiment, not ruled out by A-F.",
  "nodes":[
    {"id":"object.nikon-producer-task","label":"Stream transition event post","space":"runtime-code","addresses":{"C1.70":"0x103D2ED4","C1.62":"0x103D20A4"}},
    {"id":"object.nikon-producer-match","label":"Cancellation match and reason test","space":"runtime-code","addresses":{"C1.70":"0x102E706C","C1.62":"0x102E6D60"}},
    {"id":"claim.nikon-producer-empty","label":"There was no MIPU development between the measured FHD epochs in the early #99 guest.","anchor":"producer-gap","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-producer-preview","label":"Two smaller preview stores account for the missing develop number in each early #99 guest.","anchor":"producer-gap","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-producer-cancel","label":"J dispatches the saved outgoing mode and cancels its request across CPUs; the matching reason-1 case writes the channel halt.","anchor":"producer-owner","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-producer-render","label":"In J, SIF ticks continue without a measured FE render between model stream end and restart.","anchor":"producer-setup","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-producer-reload","label":"J loads Off from the first new preview work area before the second key. Ordinary refreshes are not equivalent to six-window uploads.","anchor":"producer-setup","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-producer-drop","label":"In A-F only the held control retains the original stream. All accepted active jobs in C/E/F are Off.","anchor":"producer-matrix","hypothesis":"supported","evidence":["emulated"]},
    {"id":"question.nikon-producer-timing","label":"What determines how long the old producer survives loss of 3300 qualification?","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[
    ["exp.nikon-producer","depends_on","claim.nikon-preroll-transition"],
    ["claim.nikon-producer-preview","refutes","claim.nikon-producer-empty"],
    ["claim.nikon-producer-preview","depends_on","claim.nikon-preroll-transition"],
    ["claim.nikon-producer-cancel","depends_on","object.nikon-producer-task"],
    ["claim.nikon-producer-cancel","depends_on","object.nikon-producer-match"],
    ["claim.nikon-producer-render","depends_on","claim.nikon-producer-cancel"],
    ["claim.nikon-producer-reload","depends_on","claim.nikon-start-init"],
    ["claim.nikon-producer-reload","depends_on","claim.nikon-delivery-setup"],
    ["claim.nikon-producer-reload","depends_on","claim.nikon-producer-cancel"],
    ["claim.nikon-producer-drop","depends_on","claim.nikon-producer-reload"],
    ["claim.nikon-producer-drop","depends_on","claim.nikon-exposure-profile-fixed"],
    ["claim.nikon-producer-drop","depends_on","claim.nikon-recheck-bl"],
    ["question.nikon-producer-timing","depends_on","question.nikon-lifecycle-overlap"],
    ["question.nikon-producer-timing","depends_on","claim.nikon-producer-drop"]
  ]
}
```
</details>
