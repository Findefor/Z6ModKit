# Why a saved N-Log request stages zero

16 December 2026 · Z6 II · C1.70 primary, C1.62 confirmation · offline.
[Earlier observation](avc-w8-pixel-audit.md#bar-profile) ·
[Ordered witnesses](avc-w8-selector.json) · [Hardware decision](../safety/STATUS.md).

<a id="selector-question"></a>
## Question and prediction

Did the saved request fail to load, miss its callback, lose an append,
or get suppressed before submission? In the last case the callback
must actually receive a 1, compute 0, and append **that zero** to the
collector. Compare with the same recording inputs and a saved 0.
The [earlier synthetic callbacks](../RESEARCH.md#where-the-n-log-selector-reaches-image-settings)
supplied argument words directly; here all six words come from the guest.

<a id="selector-fixture"></a>
## Inputs and method

Base `954a57f`; runner and checker pinned by the commit containing this
card. [Stock package provenance and extraction](mipu-avc-frame-identity.md#inputs-and-method);
both original ARM Thumb masters at `10020000`. Below: runtime hex, not
module offsets. The stock masters are verified before boot and compared
byte for byte with their synthetic board mapping by the [existing launcher](../../scripts/run_w8_full_movie.py).

| Build | Master / bytes | SHA-256 | Selector replay |
| --- | --- | --- | --- |
| C1.70 | `eg1850_mas_01700` / 38,750,138 | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | PASS, request and ordinary |
| C1.62 | `eg1850_mas_0162a` / 38,637,882 | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | PASS, same decisive request and control |

[Single-master board](avc-w8-full-movie.md#full-fixture), [bars](avc-w8-pixel-audit.md#bar-fixture)
and [byte-traced model](avc-w8-input-bytes.md#input-method), qemu-expeed
`main` at [663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975).
No late-clock option. Each arm uses a fresh defaults guest, synthetic
settings journal and card, then a new recording guest with timed inputs
`v@20,r@25,r@28`. Only the saved `126E` tuple differs within a pair.
C1.62 uses its existing `record` case with that same tuple appended to
the initial settings after checking the build's descriptors. No live
register, property, gate or function replacement. GDB hardware breakpoints
and watchpoints observe original execution; serialized instrumentation
can change the schedule. No physical I/O or service interaction.

<a id="selector-rule"></a>
## The request reaches the rule and the collector

`static`, `emulated` · **Supported on both builds.** The same ordered
keys are registered independently. The [checker](../../scripts/check_w8_selector.py)
also verifies exact byte equality across builds for the 94-byte callback,
8-byte helper and 142-byte extended-key lookup window, not for the whole dispatcher.

| Landmark | C1.70 | C1.62 |
| --- | --- | --- |
| Registration / input key vector | `11906FA0 / 119009E4` | `118EE6E8 / 118E812C` |
| Saved `126E` / effective `1688` | `C25730E8 / C253DAA8` | `C257043C / C253AE00` |
| Extended key `40000113` | `C23C8B6C` | `C23C5ECC` |
| Pass selection / initial gate setter call | `10353C02 / 1035C130` | `10352CCA / 1035B1DC` |
| Argument builder / vector in RAM | `1035333C / C23C42BC` | `10352404 / C23C161C` |
| Extended read / store into vector | `102CAD70 / 102CAD72` | `102CA9BC / 102CA9BE` |
| Secondary / primary callback | `1033A91C / 1033A8B6` | `10339FA8 / 10339F42` |
| Low-byte helper / collector | `1034162A / 10327C98` | `10340CB6 / 10327324` |
| Profile dispatch / later comparison | `1035BEBE / 10356512` | `1035AF6A / 103555D6` |

1. On the first observed pass selector, the original `1B28` read and
   live word are zero. With the observed flags the caller supplies
   pass 0, then 1. Both execute the initialization branch (pass != 2)
   setting `40000113=1`. Two access watch hits follow the actual stores
   at `102CADA0 / 102CA9EC`, including the same-value second store.
   The 27-entry list omits the rule. The 515-entry list includes it
   once, at zero-based index 40.
2. The builder reads the extended key at vector +`C` via a one-entry
   lookup. The access watchpoint sees the resolved cell, loaded value 1,
   key pointer, exact packet destination and saved return into the
   builder. Both callback entries see this packet, matching the six live
   cells. The first field is context-dependent in the builder; equality
   with the live word here does not establish a general direct load.

| Ordered key | `1B0C` | `126E` | `1688` | `40000113` | `40000134` | `40000137` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Request | 0 | **1** | 0 | **1** | 0 | 0 |
| Ordinary | 0 | 0 | 0 | **1** | 0 | 0 |

3. The helper returns zero for the nonzero gate byte. The override
   is inactive. The first word is not 1, so equality with the old
   effective word does **not** suppress the append. Both arms submit
   one pair. Capacity 512, count **30 → 31**, last key/value read back
   as **`1688=0`**. This is a collector append, not evidence that a
   later publisher rewrote a zero or that every consumer received it.
   The profile selector is zero. At admission, START and STOP in the
   request guests `1B0C=1`, saved `126E=1`, effective `1688=0`.

<a id="selector-later"></a>
## Why later state does not repair it here

`emulated` · In both request guests, later checks see `1B28` values
7 or 15 and pass 2. None of the 16 observed later worklists contains
the registration. The gate is not reinitialized by that branch.
Four later input records go through `106BF1D8 / 106C1EF4` into
`103563FE / 103554C2`. The same pointer in each chain carries bytes
`+44,+45,+50 = 1,0,0`. The original comparisons with gate, override
and forced value all find equality. No gate change or second target
callback is observed. A saved request lost at load, an absent rule,
and collector exhaustion are **refuted** as explanations here.

`static` · A preceding builder has two possible stores to +44:
`106BF3B8 / 106C20D4` writes 1; `106BF3BE / 106C20DA` writes 0.
The control depends on whether a preceding result equals 1. This
is not a physical HDMI identification. **Next:** follow that result
and its two possible producers through the same guest, including an
independently observed change in the input record. A different profile
or a valid tone pair has **not** been demonstrated. Hardware NO-GO.

<a id="selector-replay"></a>
## Replay and limits

Use the [runner](../../scripts/run_w8_selector.py) in a networkless Linux
environment with the pinned model, tools and fresh private output.
`vendor` is the upstream checkout and `out` an absolute path.
No late-clock or other timing override. Local public checks used macOS
arm64 Python 3.9.6 and Capstone distribution 5.0.9.

```sh
python3 -B scripts/check_w8_selector.py
python3 -B -m unittest discover -s tests -p test_w8_selector.py
# Static private comparison, independently hashed inputs
python3 -B scripts/check_w8_selector.py --master-170 "$master170" --master-162 "$master162"
# Fresh isolated guests, QEMU set as in the byte-traced build
unset LAB_LATE_CLOCK
export LAB_BARS=1 LAB_BYTES=1
mkdir -p "$out/pair" "$out/confirm" "$out/repeat"
for case in ordinary nlog_requested; do
  python3 -B scripts/run_w8_selector.py "$master170" "$vendor" "$out/pair/$case" "$case"
  python3 -B scripts/run_w8_selector.py "$master162" "$vendor" "$out/confirm/$case" "$case" --build C1.62
done
python3 -B scripts/run_w8_selector.py "$master170" "$vendor" "$out/repeat/ordinary" ordinary
python3 -B scripts/check_w8_selector.py --root "$out"
```

The [tests](../../tests/test_w8_selector.py) reject a shifted gate read,
wrong override, missing or wrong append, late inclusion and mixed builds.
The public JSON preserves ordered relevant events and counts unrelated
multi-key gate reads separately. The private check rereads event logs,
runner metadata and any extracted MOV hashes. These are provenance
markers, not decoder, color or completeness checks. The complete replay
includes the ordinary repeat and must equal the ordered public record.
Use `--json` to print observations rather than require full equality.
Missing entire comparison or worklist groups still fail.

**Negative control and recording boundary.** Both C1.70 ordinary runs
produce identical event logs (SHA-256
`52dd3c13cbae04c3371d26ef5775118894de208706d5c803f40670ad1a1d626b`).
They reach the same target callback, zero append and profile, but only
12 later lists and two comparisons. **FAIL** for reaching observed
admission or extracting a MOV in these ordinary runs, unlike the
[earlier ordinary fixture](avc-w8-pixel-audit.md#bar-profile). This is
not proof that a saved request enables recording. Probe choice and
model timing remain possible confounders. C1.62 ordinary and both
requested runs reach admission (1,0), START, STOP and a file, with
16 later lists and four comparisons each. **BLOCKED** for a matched
C1.70 recording comparison, independently of the resolved zero append.
No attribution of MOV or admission differences to a color curve.

<details>
<summary>Evidence graph — original guest rules, not a tone pair</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-w8-selector",
  "label":"Full guest: saved 126E, extended gate writer and actual 1688 collector pair",
  "anchor":"selector-question",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_w8_selector.py","scripts/run_w8_selector.py","scripts/run_w8_full_movie.py"],
  "conditions":"Independent full guests with saved 126E=0 or 1, synthetic recording inputs and read-only GDB observations. Default first-tick timing.",
  "limits":"Not a transfer curve or HDMI identification. C1.70 ordinary twice lacked observed admission and MOV. No hardware observation or effective selector edit.",
  "nodes":[
    {"id":"condition.avc-w8-selector-fixture","label":"Original rule in this board model. A collector append is not downstream application, matched recording, color or physical behavior.","anchor":"selector-fixture"},
    {"id":"claim.avc-w8-selector-zero","label":"The registered rule receives the saved 1 but extended gate 40000113 is 1. The original helper yields zero and the collector appends 1688=0, count 30 to 31, also for saved zero.","anchor":"selector-rule","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-selector-later","label":"A later worklist re-evaluates 126E during the observed request guests. All 16 later lists omit it, and four incoming gate bytes match the existing 1.","anchor":"selector-later","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.avc-w8-selector-source","label":"Which native input determines the later +44 byte, and can another original input change this state and trigger a new rule evaluation?","anchor":"selector-later","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-w8-selector","depends_on","exp.avc-w8-full-movie"],
    ["exp.avc-w8-selector","depends_on","exp.avc-w8-pixel-audit"],
    ["claim.avc-w8-selector-zero","refutes","claim.avc-w8-saved-log"],
    ["claim.avc-w8-selector-zero","limited_by","condition.avc-w8-selector-fixture"],
    ["claim.avc-w8-selector-later","depends_on","claim.avc-w8-selector-zero"],
    ["claim.avc-w8-selector-later","limited_by","condition.avc-w8-selector-fixture"],
    ["question.avc-w8-selector-source","depends_on","claim.avc-w8-selector-later"],
    ["question.avc-w8-selector-source","limited_by","condition.avc-w8-selector-fixture"]
  ]
}
```

</details>
