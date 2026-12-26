<a id="nikon-stream-order"></a>
# Which handler wins after HDMI withdrawal?

**Emulated · C1.62 and C1.70.** The same ordinary two presses reach
different states. The first observed inversion in the key/withdrawal
comparison is dispatch order, not an inverted REC predicate. This is
not the first difference anywhere in the guest: even the preceding
preview ticks differ. An earlier unobserved scheduler decision remains
possible. The [producer controls](nikon-producer.md#producer-matrix)
and [overlap](nikon-overlap.md#overlap-accept) are separate guests.

<a id="order-thumb"></a>
## Original code

**Static.** Stock EG, Thumb runtime addresses, file offset = PC −
0x10020000. Checked embedded hashes below, not a search for similar
opcodes. Both slices of each pair are byte-identical after checking the
seven BL targets and clearing only their encodings. This establishes
neither equivalence of all callees nor identical scheduler behavior.

| Slice | C1.62 | C1.70 | Bytes |
|---|---:|---:|---:|
| Key entry | 10247232 | 1024736E | 72 |
| Condition through return | 10247106 | 10247242 | 68 |
| HDMI handler prefix | 104DC25A | 104DFB4A | 36 |
| Cache read branch | 1045A9FE | 1045B8D2 | 16 |
| Upper request through scalar branch | 104597AA | 1045A67E | 36 |

The condition reads the scalar from SP and uses CBNZ at
10247142 / 1024727E to skip zeroing R4. Both upper paths call the
[separate judge](nikon-recheck.md#nikon-recheck) with R1=1 before
reading the new scalar. The report prefix takes the same comparison
against 1. No branch in these slices explains the timing difference.

<a id="order-archive"></a>
## Seven cold captures

**Emulated.** Stage 34 model, ready virtual card, FHD30 STANDARD,
qualified 10-bit display at 22 s, HPD low at 36 s. Inputs below are
movie down times, each verified up at +0.100 s. Virtual seconds rounded
to six decimals; read left to right only within a column. Condition
suffix = scalar/live 1688/snapshot 1688. A dash means no second
condition, not a failed test. The internal O key [2,5] is not a press.

| Guest | Down | First key | First test | Second test | Report [0,18] | 3300=0 | First commit 1:0 |
|---|---|---:|---|---|---:|---:|---:|
| 162O | 36.086, 36.350 | 36.086452 | 36.086604 011 | 36.353191 111 | 36.124831 | 36.125184 | 36.127020 |
| 162L | 36.086, 42.000 | 36.086452 | 36.086604 011 | 42.002439 100 | 36.124831 | 36.125184 | 36.127020 |
| 162J | 35.000, 39.000, 41.960 | 35.004709 | 35.004857 011 | 39.000587 100 | 36.081313 | 36.081484 | 36.082489 |
| 170S | 36.086, 36.350 | 36.092213 | 36.092477 101 | — | 36.083414 | 36.083583 | 36.084960 |
| 170M | 36.082, 36.350, 41.000 | 36.082313 | 36.082424 011 | 36.350504 100 | 36.083414 | 36.083583 | 36.084860 |
| 170P | 36.083, 36.350 | 36.083305 | 36.083434 011 | 36.350494 100 | 36.084416 | 36.084583 | 36.085837 |
| 170R | 36.084, 36.350, 41.000 | 36.084408 | 36.084555 011 | 36.350550 100 | 36.083414 | 36.083583 | 36.085751 |

| Guest | 16A5=1 | 1688=0 | Upper request | Judge | Upper commit 1:0 | START | Live log |
|---|---:|---:|---:|---:|---:|---:|---:|
| 162O | 36.805772 | 36.805798 | 36.452317 | 36.454103 | 36.454172 | 36.675315 | 1 |
| 162L | 37.389697 | 37.389710 | 43.721485 | 43.721878 | 43.721983 | 43.942960 | 0 |
| 162J | 36.146427 | 36.146447 | 39.693205 | 39.694163 | 39.694207 | 39.915069 | 0 |
| 170S | 36.089729 | 36.089747 | 39.601391 | 39.602099 | 39.602204 | 39.828787 | 0 |
| 170M | 36.091330 | 36.091348 | 39.601543 | 39.602058 | 39.602237 | 39.825307 | 0 |
| 170P | 36.097827 | 36.097846 | 39.601532 | 39.602038 | 39.602154 | 39.825947 | 0 |
| 170R | 36.099238 | 36.099251 | 39.601454 | 39.602041 | 39.602083 | 39.826866 | 0 |

| Guest | Release job 9 / mode 21 | Halt | End | First complete Off upload | Guest file |
|---|---:|---:|---:|---:|---|
| 162O | 37.348173 | 37.352486 | 37.385265 | 38.000921 | present |
| 162L | 37.381388 | 37.385416 | 37.418609 | 39.854416 | absent |
| 162J | 36.156561 | 36.159997 | 36.193302 | 37.895777 | present |
| 170S | 36.090753 | 36.093902 | 36.126754 | 39.828294 | absent |
| 170M | 36.089228 | 36.093134 | 36.093384 | 39.827337 | present |
| 170P | 36.089230 | 36.093129 | 36.093384 | 39.827752 | absent |
| 170R | 36.090517 | 36.094337 | 36.126754 | 39.828463 | present |

O and L deny the first press from 0:512 before the report. S
processes the report before the first key. That key accepts from
1:0 with the snapshot still showing log, but live 1688 already
clear. Its second key at 36.350368 has no condition. M/P also
deny before the report; R denies **after** 3300 falls but **before**
the cache commit. All three accept the second key after the clear.
J is a pre-withdrawal denial control. L/M/P/R release before the
clear, even the stream end precedes it in P. A typed fall cannot
be a necessary predecessor of release across these runs.

**Inferred.** This ordering suffices to distinguish the observed
admissions. It does not isolate a cause of the dispatch timing.
Exposure factors differ independently (C1.62 1→1, C1.70 2.095→16.765;
[register comparison](nikon-producer.md#producer-matrix)). A guest
file is not a pixel or physical-camera claim.

## Paired prediction

Use the same inputs as O and S, no timing sweep, with matched
additional CFG observation. Expect C1.62 to deny before the handler
then accept while live log remains, C1.70 to process withdrawal
and clear before the first test with no second test. Compare each
with its own archive first; a changed order would invalidate
observer neutrality. The results below distinguish the predicted admission order from the later START state.

<a id="order-pair"></a>
## Additional observation

**Emulated · C1.62 G PASS for order, guest closure BLOCKED.** The
same 36.086/36.350 s inputs with additional CFG witnesses give first
key 36.086451944 → denial 36.086603832 → handler 36.124831016 →
3300=0 at 36.125183952 → commit 1:0 at 36.127020368. The second
key at 36.352664576 passes at 36.352875840 with live and copied log.
The upper request at 36.451193896, judge at 36.451603336 and commit
at 36.451672488 still see log. Unlike O, 16A5=1 at 36.638216560
and 1688=0 at 36.638219960 precede START at 36.675986048.
Job 9 releases at 37.248511912, halt at 37.252721952, end at
37.285142208. The terminal channel resets without a new upload
or guest file. The predicted admission order holds, but the
START overlap does not. This comparison does not isolate a
specific observer as the cause.

**C1.70 G BLOCKED.** The adjacent log was overwritten by a shell
error. The fixture alone cannot bind CPU stops, input edges or
virtual times. The independent G2 repeat below matched the surviving
fixture, stream manifest, events, DDC and run ledgers byte for byte.
Only G2 has a complete log and is used in the pair.

**Emulated · C1.70 G2 PASS for order, guest closure BLOCKED.** The
separate cold repeat uses the same inputs as S. Handler 36.083413880 →
3300=0 at 36.083583040 → commit 1:0 at 36.084959688 → 16A5=1 at
36.089652672 → 1688=0 at 36.089657344. Job 9 releases at
36.090362120. First key 36.091891264 → condition 36.092246384
accepts with live log clear and copied log still set. The next
commit at 36.098359112 sees Off. Intent at 36.099641472 precedes
the second key at 36.350311992, which has no condition. Halt
36.094135512 → end 36.126753880. Upper request 39.601364504 →
judge 39.602371344 → commit 39.602476536 → admission 39.602483528 →
START 39.828068176 with log clear. Off upload completes at
39.861366304. No guest file.

**Paired result.** The prediction holds for the two admission
paths. Same binary and scene hashes and same key edges; both
handler and 3300 clocks repeat exactly within each build. The
first condition is unchanged in C1.62 G and 0.231008 ms earlier
in C1.70 G2 than in S. Clear moves earlier by 167.577928 ms and
0.089616 ms respectively. START moves later by 0.671016 ms in G
and earlier by 0.719096 ms in G2. Thus matched extra observation
does not preserve the later C1.62 overlap. This is a difference
between runs, not proof that a particular probe caused it. Neither
repeat supplies a closed MOV.

## Reproduction

From the repository root, pinned environment, stage 34 archives
with adjacent logs. Each output row is a separate guest. The
checker binds typed writes and probes to CPU stops and validates
the latest cache writer, the complete stream cycles and ROM uploads.
Use both builds for the Thumb comparison.

```sh
.venv/bin/python scripts/check_nikon_stream_order.py work/producer34/{162O,162L,162J,170S,170M,170P,170R} work/stream35/{162G,170G2}
.venv/bin/python -m unittest discover -s tests -p test_nikon_stream_order.py
```

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-stream-order",
  "anchor": "nikon-stream-order",
  "label": "HDMI dispatch and REC admission order on two stock masters",
  "runs": {
    "C1.70": {
      "module": "eg1850_mas_01700",
      "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4",
      "status": "PASS"
    },
    "C1.62": {
      "module": "eg1850_mas_0162a",
      "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b",
      "status": "PASS"
    }
  },
  "scripts": [
    "scripts/check_nikon_stream_order.py",
    "scripts/check_nikon_producer.py",
    "scripts/check_nikon_rec.py",
    "scripts/check_nikon_lifecycle.py",
    "scripts/run_nikon_stream.py",
    "scripts/nikon_stream_cfg_probe.py"
  ],
  "conditions": "Cold FHD30 STANDARD, HPD low at 36 s, matched O/S presses and separate J/L/M/P/R controls.",
  "limits": "Archive chronology and selected Thumb slices. G: C1.62 terminal stream only; C1.70 G log lost, excluded. G2 is a separate cold repeat. No causal scheduler or hardware result.",
  "nodes": [
    {
      "id": "claim.nikon-stream-order-pair",
      "label": "G and G2 preserve the different key and handler orders of O and S, but neither starts with live log.",
      "anchor": "order-pair",
      "evidence": ["emulated"],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-stream-order-g",
      "builds": ["C1.62"],
      "label": "G passes both admission checks with live log but clears 1688 before START.",
      "anchor": "order-pair",
      "evidence": ["emulated"],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-stream-order-code",
      "label": "The compared Thumb slices agree after checking individual BL targets.",
      "anchor": "order-thumb",
      "evidence": [
        "static"
      ],
      "hypothesis": "supported"
    },
    {
      "id": "claim.nikon-stream-order",
      "label": "O handles the key before withdrawal, S after withdrawal and live clear.",
      "anchor": "order-archive",
      "evidence": [
        "emulated"
      ],
      "hypothesis": "supported"
    }
  ],
  "edges": [
    ["claim.nikon-stream-order-pair", "depends_on", "claim.nikon-stream-order"],
    ["claim.nikon-stream-order-pair", "depends_on", "claim.nikon-stream-order-g"],
    ["claim.nikon-stream-order-g", "depends_on", "claim.nikon-overlap-start"],
    [
      "exp.nikon-stream-order",
      "depends_on",
      "exp.nikon-overlap"
    ],
    [
      "claim.nikon-stream-order",
      "depends_on",
      "claim.nikon-stream-order-code"
    ]
  ]
}
```
</details>
