<a id="nikon-recheck"></a>
# The key reads a cached verdict. Does START rely on it?

**PASS** C1.70 and C1.62, unmodified EG masters at 0x10020000.
Hex runtime addresses in that order. The **cache-only** hypothesis for
the upper request is **refuted**. This extends the
[profile matrix](nikon-documented-behavior.md) and
[key boundary](nikon-live-color.md), not the set of permitted modes.

## Two original callers

`static` + `emulated`. The physical-key path in the model consumes a
scalar before the REC intent. The mode-zero getter 1045B85C / 1045A988
can also return the reason word; the real caller does not ask for it.
Do not generalize its cached read to modes 1/2 or treat the reason word
as a public error code. A distinct upper request 1045A618 / 10459744:

1. Constructs a fresh record via 1045A0F0 / 1045921C at BL
   1045A67E / 104597AA.
2. Calls 10459A96 / 10458BC2 at **1045A68A / 104597B6**, arguments
   (0,1,record,pair). The result is committed through 10459E28 / 10458F54.
3. Reads the scalar at 1045A69E / 104597CA. A denied key does not
   naturally get here. This is a separate test of the actual request
   entry, not a bypass, a subsequent encoder poll or continuous monitoring.

Receiver 1045AE92 / 10459FBE, channel 04180000, 46 subscribed keys.
These are **effective notifications**, not saved settings. Relevant
snapshot offsets and **REC record** offsets (not frame or W8 offsets):

| Key | Snapshot | Record | Meaning in this test |
|---|---|---|---|
| 161E,1620 | 0,1 | bytes 4,5 | FHD/UHD → 1/0, rate 4 → 2; 0/1 → 5/6 |
| 168C | 35 | 1C | fixed 1 |
| 3300,3301 | 36,38 | 20,24 | display connection and a distinct companion |
| 16A5 | 3D | 2C | 0 becomes 1 for 10-bit output |
| 1688,16BF | 3E,3F | 30,34 | effective N-Log, HLG |
| 16E2,1906 | 40,168 | 38,A8 | other restrictions |

At 10459B9A / 10458CC6, on the tested path, **+20 == 1** qualifies
this group. If +2C == 1 and (byte 4 == 0 or byte 5 in {5,6}), choose
800 **before** checking tone. Otherwise choose 200 if +30 == 1, else
400 if +34 == 1. Independent tests can contribute other bits. Thus 800
is neither a unique UHD identifier nor a measurement of bandwidth.
[3300](avc-display-notice.md) is not the HDMI classification
[40000113](avc-profile-state.md), the cable itself or a direct tone command.

## Discriminating replay

Run `python3 scripts/check_nikon_recheck.py C1.70 <master>` with the exact
extracted EG; repeat with C1.62 and its own master. Hash checked. Original
startup fragments, native locks with modeled services, 1B0C=1, mode zero.
For **each** row first deliver FHD30 Off 10 and evaluate with no card.
Deliver the changed vector without running the refresh worker: the optional
read still says (0,1). Invoke the original upper entry. Check the actual
callee, return address, fields, pair at the scalar read and after return.
All 18 requests per build return zero: **(0, 1 OR X)**, including slot
reason 1. To separate storage, call the same evaluator on a **scratch
copy**, not on the active state. Class byte +48=5, word +D0=0 gives
(0,10 OR X); +D0=1 gives (1,0) for X=0 and (0,X) otherwise.
This is not a mounted session or proof that these fields suffice to start.

| Test inputs (connected 30000/1001 unless noted) | X, hex |
|---|---|
| FHD Off 8 / Off 10 / N-Log 10 / HLG 10 | 0 / 0 / 200 / 400 |
| UHD Off 8 / Off 10 / N-Log 10 / HLG 10 | 0 / 800 / 800 / 800 |
| FHD +20 low: Off 8 / residual log / residual HLG | 0 / 0 / 0 |
| FHD log with 3301 also high / both tones / forced 8 and log | 200 / 200 / 200 |
| FHD Off 10 with 16E2 / log with 1906 | 800 / 80000200 |
| FHD Off 10 rate selector 0 / 1 | 800 / 800 |

Contradictory inputs are priority controls, **not menu combinations**.
An earlier no-connection test with mask 80000001 did not isolate this group.

## Does this explain actual commit order?

Re-read private `ddc.jsonl` from [early removal](nikon-preroll.md) and
[late connection](nikon-reverse-hpd.md) Off, N-Log and HLG. Check the
fixture and run build/hash, REC observer, schedules preroll_early and
after_wide, FHD rate 4 STANDARD, saved depth 0 and matching tones. Select
commit payloads in file order. **34 per build**, including initialization:
9/10 + 3×7/8 ready on C1.70; 8/10 + 7/8 + 6/8 + 7/8 on C1.62.
Only the initial 4 / 6 records with word[7]=0 are outside this comparison.
All 30 / 28 ready records: mode 0, 51 words, source → destination
C296E2A0 → C188ABA8 / C296B5E0 → C188A708, words 0,1,2,10,14,18,42 =
1,20201,0,0,0,5,0. Verify snapshot tone = (1−word[11],word[12],word[13]).
Collapse adjacent equal tuples (+20,+24,+2C,+30,+34) **after** checking
each pair against the predicate above. Both builds:

* Removal: 01000 → 11000 → **11110 → 10110** → 00110 → 00000.
  Only the bold states say (0,512 decimal). The cache permits again
  **before** the depth and tone fields clear.
* Late connection: 01000 → 011LH → **111LH → 101LH**. With L/H = 1/0
  or 0/1, the first changed snapshot still says (1,0); only the bold
  states reject with 512 or 1024 decimal. Off (0/0) stays (1,0).

These are commit sequences, **not** durations or proof a key can exploit
an intermediate pair. No join across boots. Next: is an admitted transition
ever followed by a still-active log producer at the actual phase arm?

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-recheck",
  "label":"REC connection qualifier and a second evaluation at upper request",
  "anchor":"nikon-recheck",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_recheck.py","scripts/check_nikon_admission.py","scripts/avc_w8_property.py","scripts/avc_w8_restart.py","scripts/movie_mode2_upper.py","scripts/run_w8_full_movie.py","scripts/trace_avc_service.py","scripts/trace_card_avc.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py","scripts/analyze_frame_producer.py"],
  "conditions":"Mode zero, delivered effective values, unscheduled refresh; separate archived commit streams.",
  "limits":"No mounted upper request in the isolated replay; no new REC injection or claim of a physical transition.",
  "nodes":[
    {"id":"object.nikon-recheck-call","label":"Upper request BL to record evaluator","space":"runtime-code","addresses":{"C1.70":"0x1045A68A","C1.62":"0x104597B6"}},
    {"id":"claim.nikon-recheck-bl","label":"The mode-zero upper request rebuilds and evaluates even when the optional getter still reads the old pair.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-rec-qualifier","label":"In committed FHD transitions the 3300-derived +20 qualifies the tone reason; live tone alone does not determine the REC pair.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.nikon-recheck-order","label":"Does any normal transition admit and retain an active N-Log producer through the phase arm?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-recheck","depends_on","claim.nikon-rec-mask"],
    ["exp.nikon-recheck","depends_on","claim.avc-display-notice"],
    ["exp.nikon-recheck","depends_on","claim.nikon-rate"],
    ["exp.nikon-recheck","depends_on","claim.nikon-preroll-transition"],
    ["exp.nikon-recheck","depends_on","claim.nikon-reverse-hpd-start"],
    ["exp.nikon-recheck","depends_on","claim.nikon-matrix"],
    ["claim.nikon-recheck-bl","depends_on","object.nikon-recheck-call"],
    ["claim.nikon-rec-qualifier","depends_on","claim.nikon-rec-mask"],
    ["question.nikon-recheck-order","depends_on","claim.nikon-recheck-bl"],
    ["question.nikon-recheck-order","depends_on","claim.nikon-rec-qualifier"]
  ]
}
```

</details>
