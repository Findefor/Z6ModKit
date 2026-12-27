<a id="output-choice"></a>
# Can a saved choice change output 2 without a panel transition?

Stage 39 A · offline Z6 II · baseline 0fb6a45 · **isolated checks PASS**
on C1.70 and C1.62. **Yes for 1, no for 2** in the tested low-3300
withdrawal. With both gates open, the change simply moves the disable
earlier. This does not demonstrate a button, a retained graph or a MOV.

Prediction from the [previous slices](nikon-panel.md#panel-switch):
with old 2, first false and getter 3, only 1 changes output on request 4.
Try 2 as the nearest negative, then test the other candidates, config
overrides and requests 3/0. For a change with option 1, predict an early
composite disable unless the **saved** flag is 1 or the **later** status
blocks it. Stop at the branch around the late check or consumption of the
late packet; check any later guest activity separately.

<a id="output-cycle"></a>
## Key, writers and full decision

**Static + emulated.** Original EG1850 master at 10020000h. Hex runtime
addresses below, file offsets after slash where shown; subtract the base
for other ROM sites. RAM is not a master offset. Per-build hashes below.

| Witness | C1.70 | C1.62 |
|---|---|---|
| Page 01 / file offset | 119172A0 / 18F72A0 | 118FE95C / 18DE95C |
| Descriptor / file offset | 1190BA84 / 18EBA84 | 118F3160 / 18D3160 |
| Current RAM; ROM default | C2561664; 1193B9EC | C255E9B8; 119230A4 |
| CRT record 1 RAM; ROM / file offset | C1873974; 12415588 / 23F5588 | C18734F4; 123FC6C8 / 23DC6C8 |
| Display startup reader; resolver | 10634C0A; 10634754 | 1063919A; 10638CE4 |
| Filter test; cycle | 10634618; 10634656 | 10638BA8; 10638BE6 |
| Switch entry / file offset | 1063489E / 61489E | 10638E2E / 618E2E |
| Config byte; output base | C20D2A78; C181B47C | C20CFE38; C181B21C |
| Request 4 read BL / file offset; UXTB | 10635044 / 615044; 10635048 | 106395CA / 6195CA; 106395CE |
| Bounded setter; property writer BL | 10634FA0; 10635056 | 10639526; 106395DC |
| Get / set veneers; write wrapper | 1063F9E8 / 1063F9F4; 103F7C98 | 10643F00 / 10643F0C; 103E6100 |

* Full **0100h**, page 1, subindex 0, not property zero. The lookup
  at 10101F52 combines the page's first index (14h) and low byte.
  Type 7, width **four**: getter 10100490 → 10100ADA → 101017D8 →
  word load 10101802 at descriptor +8's address. The ROM word through
  +C is the default zero, not the current value. The current cell starts
  record 1 (78h bytes, image +180h). A restored journal can initialize
  it. A changed store at 10101A8E is **not** evidence of flash commit.
* Request 0 while disconnected advances from **+4**, wrapping and testing
  120D, 120E, 120F, 1210, 12D3 (respectively 0–4; low byte 1 enables).
  Resolve each descriptor, not a flat array. With ROM defaults all
  five are enabled. Repeated original calls write 1→2→3→4→0. Request 1
  checks the saved choice (zero instead for config 3); if disallowed,
  it cycles from +4 and writes the replacement. From +4=0 with 120D
  excluded through the stock setter: 0100 0→1, selected 2→1, then
  no second store. With 120D enabled both calls leave 0100=0, output 2.
  These are the two writers in the tested switch, not an exhaustive
  inventory of indirect settings operations. This is a filtered display
  choice; a physical key or menu label is not identified by code order.
* Old R8 comes from +20h nonzero → 2, else +24h nonzero → 1,
  else config[124h]=3 → 0, else +4. The switch records it at +2.
  The first predicate uses the **previous** candidate where applicable,
  sets R7 and replaces +20h. The next candidate is computed, stored at
  +4 only for 0..4 and tested again. We executed the intervening calls
  at 10698B20 / 1069B838, not just membership. Either predicate
  forces 2. Compare the selected R5 to R8, not the new +4 to R8.

| Request, old 2, panel getter 3 | First | New +4 | Second | Selected / return |
|---|---:|---|---:|---|
| 4, config 0, current 0/3/4 | 0 | 0/3/4 | 1 | 2 / 0 |
| 4, config 0, current 1 | 0 | 1 | 0 | **1 / 1** |
| 4, config 0, current 2 | 0 | 2 | 0 | **2 / 0** |
| 4, config 2, current 1 | 1 | 1 | 0 | 2 / 0 |
| 4, config 3, any tested current | 0 | 0 (read bypassed) | 1 | 2 / 0 |
| 3, low 3300, config 0, previous +4=2 vs 0 | 0 vs 1 | 0 | 1 | 2 / 0 |
| 0, low 3300, config 0, previous +4=2 | 0 | 3 | 1 | **2 / 1** |

Only request 0 counts a +4-only change. The low request-3 control is
not the [observed connected first predicate](nikon-panel.md#panel-switch).
Config 2/3 are contrasts on copies, not asserted menu states.

<a id="output-return"></a>
## Through preparation, consumption and return

**Emulated.** The original caller runs from 10543C60 / file 523C60
or 105400E8 / 5200E8, after earlier admission checks. It chooses
request 4 and calls 1054297E / 1053EE06. Initial template 5 is
established by an original enable and both queue workers. Separate
**+1Ch** receives the old class through 10634980 / 10638F10.
The low 3300 test, callbacks and template writes are re-executed.

| Current; class | Captured +1 → later; second status | Return | Disabled masks consumed, in order | Template |
|---|---|---:|---|---|
| 0 or 2; 1 | no preparation | 0 | late 2 | 5→1 |
| 1; 1 | 0→1; 2 | 1 | early 3, then 1 | 5→4→0 |
| 1; 4 | 0→1; 2 | 1 | early 6, then 4 | 5→1 |
| 1; 1 | 2→1; 2 | 1 | early 3, then 1 | 5→4→0 |
| 1; 1 | 1→1; 2 | 1 | none | 5 |
| 1; 1 | 0→1; 0/3/4 | 1 | none | 5 |

At 10542A64 / 1053EEEC an independent low read supplies packet bit
02. CPU1 callback → CPU0 handler → consumer (direction 0) →
04100011 acknowledgement all carry the same mask. After the synchronous
wait, 10542A82 / 1053EF0A reads low again. The reconciliation at
10623508 / 106239B8 tests active classes 1 and 4 (both absent on
these copies). On the desired-on path, another synchronous request
via 104AEF54 / 104AB758 carries **only the class**, not bit 02.
The repeated class tests still find neither active, so no additional
disable via 10623440 / 106238F0. A changed return branches around
10543D9E / 10540226. An unchanged return reaches that late read,
then the normal mask-2 send. No unchanged-output exception for 2.

<a id="output-window"></a>
## Who creates the window?

* Caller snapshots the +1==1 getter into R6 **before** preparation.
  10634DBC / 1063933A cancels any active timer 2Bh and arms the
  18h-byte slot C201BCE4 / C2019108 with threshold 200 decimal.
  It can then store +1=1 and +3=2. This write is **too late** to
  protect the same invocation. The original poll 106370E8 / 1063B610
  does not expire at 200; at 201 it disarms and dispatches
  10634D8C / 1063930A, writes +1=2 and signals 100h and 200000h.
  A separate conditional clear exists at 10634EE0 / 10639460.
  A previous unexpired arm is a positive control for suppression.
* Status C181C9C4 / C181C764 is separate from +4. Starting at
  104ACC6A / 106375B2, events 0410000B, 0D, 0E store 1, 2, 3;
  0F payload 3/2 stores 4/0. Callback 106360D4 / 1063A5FC on
  04100012 stores 4. In distinct controls dispatch 0E, 0F(2) or 12
  after preparation and before the second status call at 10542A52 /
  1053EEDA. This suppresses the early send **even though** preparation
  started at 2. The harness selects dispatch timing, not event delivery
  in an actual recording. A retained 5 at branch exit is not proof
  of later CFG+AC, graph generation, AVC reads or a closed file.

### Scope and reproduction

Use [host storage admission](../research-storage.md), stage
`routes39`, 1 GiB per sequential run. Commands inside that wrapper:

```sh
python3 scripts/trace_nikon_output.py C1.70 "$master170"
python3 scripts/trace_nikon_output.py C1.62 "$master162"
python3 -m unittest discover -s tests -p test_nikon_output_choice.py
```

These are isolated Thumb/ARM executions, not a cold boot. Copies use
CRT, demand-zero RAM, original descriptor defaults, saved DisSvC 2,
config selector as shown, low live 3300, and a single kernel task.
The harness supplies bootstrap storage and schedules original workers
on separate stack space. It dispatches SVC selectors to their master
implementations. Two native requests occupy the device slots before
the decision: the side calls exercise the occupied-slot callback, not
a physical device or proof of its success. Nonessential services may
return errors on uninitialized handles. No stub returns, guest edits
or synthetic queue entries. The status tests stop after the relevant
store, not downstream event processing. Elapsed-time controls use
local kernel clock data, not a delay sweep. The tests do not establish
whether a saved choice survives startup and REC on the board. The
next check is a cold journal contrast with within-run packet, registration
and card observations. Hardware NO-GO.

<details>
<summary>Evidence graph · saved choice and synchronous consumption</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-output-choice",
  "label":"Can saved 0100 change the output and still withdraw the lane?",
  "anchor":"output-choice",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/trace_nikon_output.py","scripts/trace_nikon_panel.py","scripts/check_nikon_output.py","scripts/trace_mipu_wait.py","scripts/trace_card_avc.py","scripts/avc_w8_property.py"],
  "conditions":"Isolated original code with saved panel 2, low 3300, old logical 2, selected event timing and pending device slots. Original setters, callbacks and queue consumers.",
  "limits":"Not physical control identification, cold boot, REC, frame or file evidence. No claim that these events occur in the available withdrawal window.",
  "nodes":[
    {"id":"object.nikon-choice-cell","label":"Typed 0100 current word at start of persistent record 1","anchor":"output-cycle","space":"runtime-ram","addresses":{"C1.70":"0xC2561664","C1.62":"0xC255E9B8"}},
    {"id":"claim.nikon-choice-switch","label":"On low 3300 request 4 with config 0, old 2 and getter 3, current 1 changes output to 1; current 2 does not change it.","anchor":"output-cycle","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-choice-early","label":"With status 2 and saved flag clear the changed call consumes a composite disable before returning 1; an unchanged call reaches late mask 2.","anchor":"output-return","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-choice-flag","label":"Setting +1 to 1 in preparation suffices to suppress this same invocation's early send.","anchor":"output-window","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-choice-window","label":"A preceding unexpired timer arm or a blocking status before the second test suppresses the early send in the isolated caller.","anchor":"output-window","hypothesis":"supported","evidence":["static","emulated"]}
  ],
  "edges":[
    ["exp.nikon-output-choice","depends_on","exp.nikon-panel"],
    ["claim.nikon-choice-switch","depends_on","object.nikon-choice-cell"],
    ["claim.nikon-choice-switch","depends_on","claim.nikon-panel-guard"],
    ["claim.nikon-choice-early","depends_on","claim.nikon-choice-switch"],
    ["claim.nikon-choice-early","supports","claim.nikon-panel-mask"],
    ["claim.nikon-choice-flag","depends_on","claim.nikon-choice-early"],
    ["claim.nikon-choice-window","depends_on","claim.nikon-choice-switch"]
  ]
}
```

</details>
