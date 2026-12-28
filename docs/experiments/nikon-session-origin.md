<a id="nikon-session-origin"></a>
# Stage 43 · Where does the mode-10 factory get its color byte?

**PASS, C1.70 and C1.62.** The first input and subsequent inputs have
different immediate sources. They reach the same factory before the
narrow and wide readers. The claim that the full history copy feeds
**every** new frame is refuted in these direct boots. No new camera or
guest run for this check.

<a id="origin-path"></a>
## Follow both directions, not just the value

`static`, `emulated` · [Stage 42](nikon-direct.md#direct-input) A
(no write) and D (external selector contrast), each a separate
sham-HPD FHD30 record boot. Same original EG1850 masters as the graph
below. Thumb runtime addresses, subtract 10020000h for file offsets.
Only the record boot is counted. Hash the entire original two-boot log,
not a filtered excerpt. The [withdrawal case](nikon-stream-cfg.md#stream-cfg-merge)
is not the direct case.

| Operation | C1.70 | C1.62 |
|---|---|---|
| Save command CFG to history | 1032205C | 103216E8 |
| F1: history to fresh CFG | 1032257C | 10321C08 |
| 2F90h copy, call within wrapper | 1030678A | 10305F52 |
| Later: fill new CFG | 103225DE | 10321C6A |
| Load bulk +234h, store byte at CFG+46Eh | 10355846 / 1035584A | 1035490A / 1035490E |
| Partial merge, full reverse-copy branch | 103225F0 / 10322658 | 10321C7C / 10321CE4 |
| Factory, read D+3 into R8 | 103215BC / 10321676 | 10320C48 / 10320D02 |
| Frame link, following compare | 103217EE / 103217F2 | 10320E7A / 10320E7E |
| Narrow and wide selector load | 102751F8 / 102755FC | 102750BC / 102754C0 |
| Settings shadow restore | 1026837E | 10268242 |

* F1: history C3C57040h → C3C5A040h. The wrapper's observed
  caller and arguments identify the transfer; the destination
  word is 1 before D. The 1688 property does not identify this
  particular last copy. The later F1 → C3C60080h copy is **not**
  a write to F1 or a restore from history.
* F2–83: a 222-word property block has key 1688h at +234h and
  16BFh at +238h. The source byte is 0 on all 82 fresh paths.
  The initial 428h copy is earlier. The partial transfer returns
  zero, history +Ch is null, and neither the additional full
  reverse copy nor the changed-path restore is observed. All four
  comparison snapshots show word 1 on **both** blocks. Equality
  alone would not distinguish a copy from no copy.
* The constructor records mode 10 at frame+Dh, attaches R6 at
  frame+144h and compares R8−21 with 8. This skips the table on
  10. D changes only +46Eh **after** the link. At the observed
  refreshes the word remains 1 in A and 10001h in D. The shadow
  restores 80h bytes at +1500h, not +46Eh. 83 factories, 82
  refreshes, not 83 independent RGB initializations. A recycled
  CFG address alone cannot identify a frame.

<a id="origin-readers"></a>
## Separate reads from refreshes

Both readers gate on +2CE5h, then use R0=[R5+144h] for a byte
load. In [isolated original fragments](../../scripts/trace_nikon_mode_color.py)
under Unicorn, check both read PCs, width, address and value and
reject any write to the selector. Use F1 and the first subsequent
initialization: A F8/F7 and D F7/F9 (170/162). F1 and D use the
post-input DR42 prefix. The later A control uses the final CF36
candidate **before** the factory, not a reconstruction of its
unobserved full post-factory state. The supplied phase 3, local
frame/work area and helper substitutions are those of the existing
fragment checker, not a fresh scheduler run.

A: both reads 0, control 1, serialized 0/0. D: both 1, control 3,
serialized 1/0. All retain STANDARD 140/136/132 → 24/28/24.
The absence of a store in those fragments is not a continuous
write watch on the guest. The first missing transition in the
archives is the actual load in the running guest, after the last
sampled writer and before the observed output. The new `live`
check uses paired instruction samples to test that transition
without substituting a later register image for a read.

Run inside the host lease with pinned dependencies, once for each
master and matching A or D archive:

```sh
python3 scripts/check_nikon_session_origin.py MASTER CAPTURE
python3 -m unittest discover -s tests -p test_nikon_session_origin.py
```

The first command requires the original `points.log` and the
capture directory name from Stage 42. The second uses synthetic
negative controls for a restored tone, a foreign frame, misplaced
load and contradictory store. Non-video paths and actual recording
are outside this experiment. No physical interpretation.

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-session-origin",
  "label":"Direct mode-10 factory inputs, history and both selector readers",
  "anchor":"nikon-session-origin",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_session_origin.py","scripts/check_nikon_launch.py","scripts/check_nikon_direct.py","scripts/trace_nikon_decision.py","scripts/trace_nikon_mode_color.py"],
  "conditions":"Stage 42 A and D sealed direct FHD30 sham-HPD archives; original CPU fragments on private copies, phase 3 supplied.",
  "limits":"Historical guest samples and isolated reads; not a continuous write trace or new guest boot.",
  "nodes":[
    {"id":"object.nikon-session-store","label":"Original property byte store at CFG+46Eh","space":"runtime-code","anchor":"origin-path","addresses":{"C1.70":"0x1035584A","C1.62":"0x1035490E"}},
    {"id":"object.nikon-session-narrow","label":"Original narrow selector load","space":"runtime-code","anchor":"origin-readers","addresses":{"C1.70":"0x102751F8","C1.62":"0x102750BC"}},
    {"id":"object.nikon-session-wide","label":"Original wide selector load","space":"runtime-code","anchor":"origin-readers","addresses":{"C1.70":"0x102755FC","C1.62":"0x102754C0"}},
    {"id":"claim.nikon-session-history","label":"Every fresh direct mode-10 configuration inherits the selector through a full reverse copy from history.","anchor":"origin-path","hypothesis":"refuted","evidence":["static","emulated"]},
    {"id":"claim.nikon-session-readers","label":"Both isolated original readers use the same supplied selector on the first input and the first subsequent initialization controls.","anchor":"origin-readers","hypothesis":"supported","evidence":["static","emulated"]}
  ],
  "edges":[
    ["exp.nikon-session-origin","depends_on","exp.nikon-direct"],
    ["exp.nikon-session-origin","depends_on","exp.nikon-stream-cfg"],
    ["claim.nikon-session-history","depends_on","object.nikon-session-store"],
    ["claim.nikon-session-readers","depends_on","object.nikon-session-narrow"],
    ["claim.nikon-session-readers","depends_on","object.nikon-session-wide"],
    ["claim.nikon-session-readers","depends_on","claim.nikon-direct-matrix"]
  ]
}
```

</details>
