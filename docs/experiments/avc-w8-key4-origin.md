# Key 4, property 168C, and recording snapshot +0x35

<a id="avc-w8-key4-origin"></a>

## Question and predicted outcomes

The [media-admission replay](avc-stop-pending.md#avc-w8-media-admission) changes
the storage outcome without changing key 4 or `+0x35`. Does a native
nonzero property source exist before admission? Are ordinary settings import,
the batch property API, an override and recording readiness the same input?
A real write must change a live cell, not merely return success, touch a
separate mirror, enqueue an event or accept a known snapshot byte.

## Inputs and method

Nikon Z6 II EG masters at runtime base `0x10020000`, Thumb CPU, firmware
code read/execute only, from PR #35 baseline `a317d9c`. The checker verifies
the full hashes against [the per-build inventory](../../work/analysis/version_comparison.json)
before execution. Python 3.9.6 / Unicorn 2.1.4; no device access or emulated
disk. The script runs original startup data copies and uses the master's
declared ZI interval to fault in RAM. The independent windows do not form
one continuous firmware run.

~~~sh
python3 scripts/check_w8_key4.py C1.70 "$MASTER170" --check-trace
python3 scripts/check_w8_key4.py C1.62 "$MASTER162" --check-trace
python3 -m unittest discover -s tests -p test_w8_key4.py
~~~

Both private master replays **PASS** against the
[public trace](avc-w8-key4-origin.json). C1.70 explores 17 rule packets;
C1.62 replays 8 key cases. Both run the same five default/import controls,
two mirror controls, four native batch controls, a fresh saturated-packet
control, four key-3-only batch controls and seven snapshot controls.

## Expected and observed

### Defaults, import and mirror

| Native entity | C1.70 | C1.62 |
| --- | --- | --- |
| Live key 4 / `168C` (RAM) | `C253D804` / `C253DAB8` | `C253AB5C` / `C253AE10` |
| Mode list / single-group import check | `1198F8A8` / `1010261E` | `11976F60` / `101025EA` |
| Mirror map (RAM) / mirror writer | `C1873DD0` / `10102240` | `C1873950` / `1010220C` |

Both live cells are kind 7, four bytes, and default to zero. The startup
copy (`10101D10`) and all-groups reset (`10101EDA`) replace both sentinels
with zero. `10101D40` does not touch either. The mode-0 list omits both
groups (`0` and `0x16`); mode lists 1 and 2 start at terminators. Both
group import rows are all zero. Direct calls to the single-group check
return 1 without writing either live cell. **A return of 1 in this window
does not mean a saved value was loaded.**

A different 452-entry mirror map does list key 4, at width 2 and offset
`0x10`, but not `168C`. It writes the lower halfword of a disposable
`0x5A5A0000` marker to produce `0x5A5A1234`. The `168C` control leaves the
marker untouched. Neither path writes the live cells in this replay.
This establishes an outgoing RAM mirror only, not a save/load round trip.

### Live batch publication

| Native point | C1.70 | C1.62 |
| --- | --- | --- |
| Outer entry / call to chunk wrapper | `103F7D9A` / `103F7E78` | `103E6202` / `103E62E0` |
| Wrapper / call to `101009B4` | `102890DA` / `10289102` | `10288F22` / `10288F2C` |

The bench submits arrays of one key and one value to the outer entry.
At the two calls, the native scratch addresses carry the copied arrays
in R0/R1 and R2 is the count. `101005DC` receives the same arrays with
R3=1. It reaches the original kind-7 store `10101A8E` (R0=live address,
R4=new word) and requests append at `10101000` (R0=base, R1=key, R2=value).
An entry hit is not an append. At `10101022` the checker uses the original
base and count `n` to read back the key at `base+4*n`, the value at
`base+0x800+4*n`, and the count at `base+0x1000`. It also records all
three native stores, including the zero-to-zero value store when turning off.
On both builds the two changed cases start with `n=0`, store `(4,1)`
or `(4,0)` and leave count 1. Across the four complete calls (key 5
with 0; key 4 with 1, 1, 0) live key 4 is `0,1,1,0`, with just the two
expected live stores and two actual appends. Neither the unchanged nor the
neighboring key attempts an append.

The independent saturation control seeds count 512 and marks the last
valid pair in a native packet. The same key-4 request reaches the same
append entry and writes the live word 0→1, but returns without any
append stores. Count remains 512 and the marked pair is intact. The
outer batch still returns 1. This counterexample separates an actual
append from a request, a live write and outer success. This control does
not run the property consumer or validate delivery of the old packet.
The scalar setter `10100640` is not entered in any batch case, and
`168C` stays zero: the live store and rule processing are separate.

### Key 3 is expanded to key 4 before the inner batch

| Native point | C1.70 | C1.62 |
| --- | --- | --- |
| Key-3 expansion / two default getter calls (same callsite) | `1023FDAC` / `1023FDD0` | `1023FC70` / `1023FC94` |

A third, independent guest passes only key 3 in the input array to the
same native outer entry. It observes the expanded arrays before both native
dispatch calls and the actual live and queue stores. The native producer
appends key 4 with the Boolean predicate `key3 != 0`. These cases enter
with the outer-route flag zero (`C188CCB0` / `C188C7EC`); the static
flag-equals-1 branch handles key 3 separately and bypasses this expansion.

| Input key 3 | Resulting batch | Actual append |
| --- | --- | --- |
| 0, cold | `(3,0) (4,0)` | None; live values already matched |
| 1 | `(3,1) (0576,0) (041D,0) (4,1)` | All four, count 0→4 |
| 2 | `(3,2) (0576,0) (041D,0) (4,1)` | Only `(3,2)`; key 4 does not become 2 |
| 0, after 2 | `(3,0) (4,0)` | Two changed pairs, count 0→2 |

On the nonzero branch, the two extra values come from the original
default getter `1010059E` → `10101930` (kind descriptor `+0xC`, not the live
pointer at `+0x8`). The branch clears distinct synthetic live markers
`0x1234` and `0x5678` for `0576` and `041D` with real four-byte stores
of the ROM defaults, both zero. The initial zero control preserves both
markers and reaches neither getter. The harness does not pass key 4 in
any of these calls or modify either default; the first generated key 4 is
visible in the native outer work arrays. This proves a key-4 producer
in the tested path, not how key 3 originates during a live boot.

### Rule and recording snapshot

The ROM descriptor (`11906C70` / `118EE3B8`) binds
`1033AABA` / `1033A146` to this ordered vector:
`1B0C, 4, 168C, 4000011B, 4000011C, 40000330, 40000112, 40000100`.
The collector confirms the following precedence for the effective byte:

1. `40000100 & 0x2A0`: force zero.
2. Else `40000100 & 1`: use `4000011C` if `4000011B` is nonzero; otherwise zero.
3. Else nonzero `40000112`: retain the previous `168C` low byte, even with an override.
4. Else nonzero `4000011B` selects `4000011C`; otherwise use key 4's low byte.

`40000330` is in the packet but unused by this callback. The rule stages
`168C=effective` and `161F=(effective != 0)` unless the low byte of `1B0C`
is exactly 1 and the full old `168C` equals the effective value. A high
bit in key 4 does not widen its effective byte. The cases show both a
nonzero key 4 that fails to propagate and a zero key 4 with a nonzero
override. These are rule controls, not media or mode changes.

| Native point | C1.70 | C1.62 |
| --- | --- | --- |
| Snapshot initialization window | `1045A9B6` | `10459AE2` |
| Notice receiver / byte store | `1045AE92` / `1045B17C` | `10459FBE` / `1045A2A8` |
| Snapshot `+0x35` (RAM) | `C296E4FD` | `C296B83D` |
| Isolated readiness helper entry | `1045C100` | `1045B22C` |

The original initializer copies live `168C` into `+0x35`. The original
subscriber accepts a `043F0000` packet for `168C` but not one for key 4
or adjacent `168D`. The helper requires `+0x18C != 0` **and** `+0x35 == 1`.
A snapshot byte of 2 or missing `+0x18C` yields zero. This output is only
one input to upper validation, not successful START.

## Evidence and limits

**Static, emulated.** Supported: two native default writes, a separately
bounded mirror, key-3 expansion and native live writes for submitted batches,
and the scoped rule and subscriber semantics. Refuted in these windows: the tested group
import directly supplies nonzero values; key 4 alone necessarily produces
`168C=1`; any nonzero snapshot byte qualifies; or a mirror write is a live
property write. Earlier [upper START](avc-stop-pending.md#avc-w8-upper-start)
and media-admission results otherwise stand.

The bench supplies one-entry arrays, boundary calls and their ordering,
kernel storage for mutexes and event objects, the rule packet and collector,
and RAM-only sentinel/mirror, snapshot and saturated-packet fixtures. Real
firmware executes each body. No firmware patch, injected success, autonomous guest
startup, media device, persistence test or upper START is used. The native
key-3 event producer is outside the window. The record's two admission
checks are different immediate predicates; the evidence here neither
establishes nor excludes a common upstream dependency in a full boot.

## Next step

In an untouched continuous guest, observe the original key-3 input, expanded
arrays, live store, queued pair, rule packet and `+0x35` write while changing
only stock movie-mode input. Repeat with no medium and a validated virtual
medium while logging native slot readiness separately. For any proposed
restore path, identify a reverse mirror lookup and reproduce a default
then reload cycle on synthetic state before asserting persistence.

<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.avc-w8-key4-origin",
  "label": "Live key 4 batch writes, import boundaries, and snapshot +0x35",
  "anchor": "avc-w8-key4-origin",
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
    "scripts/check_w8_key4.py",
    "scripts/avc_w8_property.py",
    "scripts/avc_w8_restart.py",
    "scripts/avc_w8_upper.py",
    "scripts/trace_card_avc.py",
    "scripts/trace_mipu_registration.py",
    "scripts/trace_mipu_wait.py",
    "scripts/analyze_frame_producer.py"
  ],
  "conditions": "Four baseline batch calls, a separate saturated-packet control, four key-3-only batch calls, five startup/import controls, two mirror controls and seven snapshot cases per build; 17 C1.70 rule cases and 8 C1.62 key checks.",
  "limits": "Bounded EG windows. Synthetic inputs and service backing; no continuous boot, medium, persistence, START or physical device.",
  "nodes": [
    {"id":"object.avc-w8-key4-batch","label":"Outer batch property setter","space":"runtime-code","addresses":{"C1.70":"0x103F7D9A","C1.62":"0x103E6202"}},
    {"id":"object.avc-w8-key3-expander","label":"Native batch expansion derives key 4 from input key 3","space":"runtime-code","addresses":{"C1.70":"0x1023FDAC","C1.62":"0x1023FC70"}},
    {"id":"object.avc-w8-key4-word","label":"Live key 4 property word","space":"runtime-ram","addresses":{"C1.70":"0xC253D804","C1.62":"0xC253AB5C"}},
    {"id":"object.avc-w8-key4-168c","label":"Live 168C property word","space":"runtime-ram","addresses":{"C1.70":"0xC253DAB8","C1.62":"0xC253AE10"}},
    {"id":"object.avc-w8-key4-rule","label":"Movie-mode rule stages 168C and 161F","space":"runtime-code","addresses":{"C1.70":"0x1033AABA","C1.62":"0x1033A146"}},
    {"id":"object.avc-w8-key4-snapshot","label":"Snapshot subscriber stores settings byte +35","space":"runtime-code","addresses":{"C1.70":"0x1045B17C","C1.62":"0x1045A2A8"}},
    {"id":"claim.avc-w8-key4-import","label":"The tested mode-group loader imports a nonzero key 4 or 168C. Both groups are omitted, have zero import rows and return success without writing either live word.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-key4-mirror","label":"Key 4 appears as a two-byte field in a distinct RAM mirror; 168C is absent. Neither mirror control writes either live word.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-key4-batch","label":"A supplied batch reaches the original four-byte key 4 store. With room, the changed pair and incremented count are read back; unchanged and neighboring-key controls do not append. 168C is unchanged in this window.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-key4-batch-full","label":"A live key 4 store and a hit at the append entry prove an append. In a saturated packet neither payload nor count is written, although the request and live store both occur and the batch returns 1.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-key3-expander","label":"The supplied key-3-only batch gains key 4 as Boolean nonzero; the nonzero branch also stages ROM defaults for 0576 and 041D, replacing independently seeded live markers.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-key4-override","label":"The original rule selects inhibit, bit-0 override, retained 168C, ordinary override or key 4 in that order; key 4 alone is neither necessary nor sufficient.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-key4-snapshot","label":"Original initialization and the 168C subscriber update snapshot +35; a key 4 notice does not. The readiness helper requires +35 exactly 1 and nonzero +18C.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-w8-key4-source","label":"Which original mode-input publisher supplies nonzero key 3 to the identified expander in continuous boot, independently of slot readiness? Does a reverse mirror path supply key 4?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-w8-key4-import","depends_on","claim.avc-w8-media-key"],
    ["claim.avc-w8-key4-batch","depends_on","object.avc-w8-key4-batch"],
    ["claim.avc-w8-key4-batch","depends_on","object.avc-w8-key4-word"],
    ["claim.avc-w8-key4-batch-full","depends_on","claim.avc-w8-key4-batch"],
    ["claim.avc-w8-key3-expander","depends_on","object.avc-w8-key3-expander"],
    ["claim.avc-w8-key3-expander","depends_on","claim.avc-w8-key4-batch"],
    ["claim.avc-w8-key4-override","depends_on","object.avc-w8-key4-rule"],
    ["claim.avc-w8-key4-override","depends_on","object.avc-w8-key4-168c"],
    ["claim.avc-w8-key4-snapshot","depends_on","object.avc-w8-key4-snapshot"],
    ["claim.avc-w8-key4-snapshot","depends_on","claim.avc-w8-boot-ready"],
    ["question.avc-w8-key4-source","depends_on","claim.avc-w8-key4-batch"],
    ["question.avc-w8-key4-source","depends_on","claim.avc-w8-key3-expander"],
    ["question.avc-w8-key4-source","depends_on","claim.avc-w8-key4-mirror"],
    ["question.avc-w8-key4-source","depends_on","claim.avc-w8-key4-snapshot"],
    ["question.avc-w8-key4-source","depends_on","question.avc-w8-media-endpoint"]
  ]
}
```
<!-- /research-graph -->

</details>
