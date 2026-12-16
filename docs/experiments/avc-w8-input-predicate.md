# Who puts 2 in the lookup predicate?

16 December 2026 · Z6 II · C1.70 primary, C1.62 decisive confirmation.
[Prior lookup](avc-w8-selector-input.md#input-path) ·
[Ordered guest witnesses](avc-w8-input-predicate.json).

<a id="predicate-question"></a>
## Question and prediction

Did the failed lookup see a literal set earlier by the guest, a later
message-dependent update, or simply an unexplained initial byte? The
literal hypothesis predicts an old value different from 2 before the
store, the value 2 in the source register, a change watchpoint at its successor
and the same object and value at the later comparisons. Distinguish the
other store explicitly; a matching final byte alone is insufficient.

<a id="predicate-method"></a>
## Inputs and method

Base `3b5a0e7` plus this change. [Acquisition and extraction](mipu-avc-frame-identity.md#inputs-and-method)
and [board fixture](avc-w8-selector-input.md#input-method). Stock little-endian
Thumb masters at `10020000`. Addresses are runtime hex unless marked file
offset. One requested guest per build after fresh defaults, saved
`126E=1`, original timed inputs `v@20,r@25,r@28`. Same pinned qemu-expeed
`main` [663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975),
single-master model, synthetic settings, scene, board replies and card.
The [observer](../../scripts/run_w8_input_predicate.py) adds GDB hardware
breakpoints and watchpoints, not register changes or guest calls.
No network, device, timing override or image edit.

| Build | Master / bytes | SHA-256 |
| --- | --- | --- |
| C1.70 | `eg1850_mas_01700` / 38,750,138 | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` |
| C1.62 | `eg1850_mas_0162a` / 38,637,882 | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` |

<a id="predicate-path"></a>
## Original writer and lookup

| Landmark | C1.70 | C1.62 |
| --- | --- | --- |
| CRT master file offset | `2381C14` | `23691D4` |
| First dispatch array / element 20 | `C185E058 / C185E0A8` | `C185DBE4 / C185DC34` |
| Getter / second callback | `10760104 / 10760166` | `1075D59C / 1075D5FE` |
| Call / initializer | `10760182 / 104DB3B4` | `1075D61A / 104D7AC4` |
| Literal 2 / store | `104DB3FC / 104DB432` | `104D7B0C / 104D7B42` |
| Object / observed byte | `C1D0D0BC / C1D0D390` | `C1D0A63C / C1D0A910` |
| Other store / lookup read | `104DFB06 / 104DFA96` | `104DC216 / 104DC1A6` |

`static`, `emulated` · **Supported on both masters.** The first observed
change was **0 → 2**, before the first observed selector rule. It was an
explicit constant store, not a byte supplied by the later lookup.

1. An access watchpoint on `C1807F9C` first stops at `1002BE9C`, after
   an ARM block store at `1002BE98`. The slot matches the Thumb pointer
   in each original CRT image at file offset `CRT + 7F9C`. This is a
   **callback slot**, not the predicate byte.
2. At `10200416` the guest sets R0 to 2. At `1020041C` it branches through
   the second word of a function table into `10201A12`. The loop's first
   array has 27 entries. At zero-based index 20 the getter returns
   `C1807F98`. The load at `10201A20` reads the second callback slot
   (watch PC `10201A22`); `10201A24` calls it. At entry R4 is 20, R5 and
   R0 are 2, the live array element and slot match the two Thumb
   pointers and LR is `10201A27`.
3. Only a low byte of 2 takes the initializer path. The initializer sets
   **R7 to a separate literal 2**, not a copy of the input. The probe
   after that instruction and the probe at the store see R7=2 and the
   same saved return address. Two calls intervene; this is a check
   at both boundaries, not a continuous register trace.
   R5=`C1808068`; `[R5+1C]` and R0 agree at the store.
   The target byte is still 0. At `104DB436 / 104D7B46`, immediately
   after the store, the byte-change watchpoint sees the same object,
   R7=2 and memory=2.
4. **Natural negative control:** `10200586` supplies 3. The same loop,
   index, slot and callback run again, but the callback exits with no
   initializer call or store. The byte is 2 on entry and exit. This is
   not a synthetic third setting. The separate register-fed store was
   not hit in either trace. A static caller can supply 0 or 1 to that
   store; the probes do not establish that it is the only possible caller.
5. The rule sees `[0,1,0,1,0,0]` with the byte already 2. The first
   later record exits on `168C=0`. In the next three, `168C=1` and
   the same pointer and byte are observed at the lookup. It compares
   2 with 1 and returns zero. Each of the four records reaches the
   comparison with `+44=1` and `40000113=1`. No intervening **change**
   was observed. A write watchpoint is not proof against every
   same-value write or unmodeled producer.

<a id="predicate-limits"></a>
## Run status and limits

| Guest | Predicate trace | Host exit | Raw events.jsonl SHA-256 |
| --- | --- | --- | --- |
| C1.70 record | PASS, 56 events | PASS, 0 | `e4078740f3cea5b34b5ec165f0b9b86eaa3b28eb9b44c1fe8c54103dee3f93d5` |
| C1.62 confirm | PASS, 56 events | PASS, 0 | `d0eb1425bc8eb838a17c1afc3f7362042a4c404a7ac5292f525c7010eb3002d1` |

Both new runs reached 34 virtual seconds, `VTIME-END` and a matching
`run.json`. This does not revise the [previous post-end QMP failures](avc-w8-selector-input.md#input-control).
The probe set differs; no change in outcome is attributed to the probes.
Both logs report blocked re-entrant XDMAC I/O. C1.70 additionally reports
a **refused** 1,024-byte IIP write at `C2D0C600` at 29.711 s. No physical
behavior or connector identity follows. This trace does not show a
transition to 1, another rule evaluation or a different color profile.

**Next:** what original event, if any in this model, reaches the other
store with 1? Even that would leave the separate `126D` test open.

<a id="predicate-replay"></a>
## Reproduce

Public checks: arm64 macOS Python 3.9.6, Capstone distribution 5.0.9.
For private replay use the [byte-traced build](avc-w8-input-bytes.md#input-method)
in an isolated Linux environment (Python 3.12.3, `gdb-multiarch`,
three CPUs, 4 GiB). The local QEMU executable SHA-256 was
`71760e9de43528a06504a9427fc364f985d9d47e82253f4653782e851b07396b`.
Use a fresh private absolute directory `out` and read-only upstream
checkout `vendor`. Preserve the combined logs and process exit codes.

```sh
python3 -B scripts/check_w8_input_predicate.py
python3 -B -m unittest discover -s tests -p test_w8_input_predicate.py
python3 -B scripts/check_w8_input_predicate.py --master-170 "$master170" --master-162 "$master162"

unset LAB_LATE_CLOCK
export LAB_BARS=1 LAB_BYTES=1
python3 -Bu scripts/run_w8_input_predicate.py "$master170" "$vendor" "$out/record" >"$out/record.log" 2>&1
python3 -Bu scripts/run_w8_input_predicate.py "$master162" "$vendor" "$out/confirm" --build C1.62 >"$out/confirm.log" 2>&1
python3 -B scripts/check_w8_input_predicate.py --root "$out"
```

The [checker](../../scripts/check_w8_input_predicate.py) reuses the
[previous capture checks](../../scripts/check_w8_selector_input.py)
for master mapping, build, input and host metadata, including the
separate diagnostic for a post-end quit reset. The [tests](../../tests/test_w8_input_predicate.py)
mutate observations only. Use `--json` to print independently validated
records instead of comparing them with the public JSON.

<details>
<summary>Evidence graph — original predicate initialization</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-w8-input-predicate",
  "label":"Full guest: the conditional initializer writes 2 to the later lookup predicate",
  "anchor":"predicate-question",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_w8_input_predicate.py","scripts/run_w8_input_predicate.py","scripts/check_w8_selector_input.py","scripts/run_w8_selector_input.py","scripts/check_w8_selector.py","scripts/run_w8_selector.py","scripts/run_w8_full_movie.py"],
  "conditions":"Full offline requested guests with a natural argument-3 control inside each trace. Original inputs, default clock, read-only probes.",
  "limits":"The first observed change is not an exhaustive write history. No other setter hit, transition to 1, different color profile or physical inference.",
  "nodes":[
    {"id":"condition.avc-w8-predicate-scope","label":"Original guest startup, not physical hardware. Changed-value watchpoints do not count identical writes.","anchor":"predicate-limits"},
    {"id":"object.avc-w8-predicate-writer","label":"Literal-backed byte store at object +2D4","anchor":"predicate-path","space":"runtime-code","addresses":{"C1.70":"0x104DB432","C1.62":"0x104D7B42"}},
    {"id":"claim.avc-w8-predicate-init","label":"Argument 2 reaches the initializer through dispatch index 20. A distinct literal 2 changes +2D4 from 0 to 2 before the rule. Argument 3 reaches the same callback but skips the initializer. Three later lookups see 2.","anchor":"predicate-path","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-w8-predicate-update","label":"Which original event, if any in this fixture, reaches the other +2D4 store with 1, and what happens at the later tests?","anchor":"predicate-limits","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-w8-input-predicate","depends_on","exp.avc-w8-selector-input"],
    ["claim.avc-w8-predicate-init","depends_on","question.avc-w8-input-predicate"],
    ["claim.avc-w8-predicate-init","depends_on","object.avc-w8-predicate-writer"],
    ["claim.avc-w8-predicate-init","limited_by","condition.avc-w8-predicate-scope"],
    ["question.avc-w8-predicate-update","depends_on","claim.avc-w8-predicate-init"],
    ["question.avc-w8-predicate-update","limited_by","condition.avc-w8-predicate-scope"]
  ]
}
```

</details>
