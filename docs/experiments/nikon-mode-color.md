<a id="nikon-mode-color"></a>
# What actually selects mode 10's RGB tables?

**PASS C1.70 and C1.62, isolated ROM, archive and cold checks.** Mode 10
uses the newly normalized narrow cache, not the JOB+24 alternative.
Even when this cache is ordinary, the override decision can select
log RGB. Conversely even an intact log override does not replace the
running RGB set in the tested post-setup path. This is not a cold
mode-10 N-Log recording. No hardware test.

<a id="mode-color-start"></a>
## Inheritance test

Prediction: if mode 10 itself excludes log, the restored
[162R comparison 17](nikon-decision-compare.md#decision-compare-record)
must yield ordinary tables. **Refuted** on a private copy. Select the
unique phase-3 comparison with prior log and new +AC=1, C3C5D040.
Before inheritance the candidate has word 1 and STANDARD. At 10321CF0
the comparison input has word 10000h and log components. With this
unaltered CFG and phase 3, the stock selector returns 10, job 9,
and the isolated setup uploads the six N-Log RGB windows. The
recording trace does not show that F1. Do not equate history,
a queued request or an address with applied settings.

On C1.70 the corresponding *contrast* starts from the actual 170C
phase-1 comparison, prior log, new +AC=1. Use the new ordinary
candidate and separately change only the prior's +AC to 1. Supply
phase 3 to the selector throughout. For the other mode-10 entry
use the original 170V32 depth-1 candidate with +AC=5; on C1.62
change only +AC on the ordinary candidate. These are logic tests,
not a claim that the same calls took place in those boots.

**Static + emulated.** As in the [earlier reader](nikon-documented-behavior.md#nikon-ramp),
supply zero ancillary records, narrow +52=288 decimal, +61=1,
narrow caller flag 1, isolated stack, zero dispatcher state except
phase, selected fragments and mapped RAM. No patched code. The
original narrow converter consumes CFG+4F0. Three byte stores replace
the local work+7C record's +E/F/10, not the upstream
[movie preset cache](nikon-routes.md#routes-components). Mode 10
branches at the decimal-10 comparison to the store of 1 at SP+2C;
wide arguments +10 → wide+7E. At the reuse test the true path
selects args+18's pointer for JOB+148. This is when that narrow
record becomes the wide reader's source, not a reuse of the last
registration's transform. The separate wide enum uses CFG+2CE5=1
and then +46E, +46F. The serializer takes wide+7A and JOB+604
respectively. Both destination bytes were poisoned before execution.

| Input on both masters | Converted | Selected +E | CFG+1508 / +1552 | Isolated RGB |
|---|---|---|---|---|
| Ordinary, AC=1 or 5 | 140/136/132 | 24/28/24 | 0 / 0 | Off |
| Inherited, AC=1 | 128/128/128 | 12/20/20 | 1 / 0 | N-Log |
| Ordinary, replace just cached triple | 140/136/132 | 19/21/23 | 0 / 0 | Off |
| Ordinary, cache+6 from 1 to 0 | 140/136/132 | 24/28/24 | 0 / 1 | Only bank 1 changes |
| Inherited, +2CE5=0, word still 10000h | 128/128/128 | 12/20/20 | 0 / 0 | Off |
| Ordinary, +46E=1 | 140/136/132 | 24/28/24 | 1 / 0 | N-Log |
| Inherited, +46E/F=0/1 | 128/128/128 | 12/20/20 | 2 / 0 | HLG |

The last two are mixed controls, **not** complete matching profiles.
A change confined to bank 1 is not an active RGB replacement in
the [pinned model](nikon-live-color.md#live-color-exposure).

<a id="mode-color-update"></a>
## Why later updates do not repeat setup

Prediction: if a later log candidate is enough, the same accepted
override with an already cleared setup latch must give a non-null
CPU1 list and six store loops. **Refuted** for the isolated mode-10
path. An actual rearm and upload during the same registration would
disprove extrapolation beyond that path.

The original setup sets handler+7/8/9 to 1/0/0. For the second
test execute its post-setup transition (handler C18647BC / C1864344)
to 0/1/0. Enter the original refresh with frame+270=1, work+4=0,
frame mode 10 and frame+144 → copied CFG. It recomputes
context+28 → CFG+1500 and context+18 → W+21C. Run to the return
from the table producer, before later calibration. Both the ARM
copy and Thumb clear execute natively in Unicorn, not host memcpy:
check the exact 64 bytes overwritten at context+3DA0, including
the pointer at +3DC4. Off clears it; log copies the descriptor
from 11C1C238 / 11C038A8 (HLG +40h), yielding 11C164AE /
11BFDB1E for log RGB. Even the later log case copies this block.

Both cases explicitly overwrite six poisoned flags with zeros
inside the same byte loop before testing the latch.
Only the armed case in this pair actually fills the six poisoned
windows and flags at output+39E9. The original attach stores W+21C
at request+360. Supply the worker-local list space K+634h and
parameters K+28 decimal, R6=0. Execute the flag scan and CPU1
consumer as separate fragments, not a scheduled handoff. Six
pointers W+9B4h + 412 decimal × i lead to 618 verified word stores
at channel 0, each padded window checked against all 205 ROM samples.
Without arming, the flags are zero, parameters+5C becomes null,
the same CPU1 call returns with zero RGB stores, and no inactive RGB
bank is updated either. This test does not exclude other register writes.

There is a second, distinct cache. Run the normal **mode 10**
settings save on both ordinary and log inputs. It copies 128 bytes
from CFG+1500 to C2365BE8 / C2362FA8. Poison CFG+1500, supply
handler+14h=1, W+4=0 and frame+270h=1. The W+74=0 control
takes the normal path and leaves the poison intact at its branch;
W+74=1 restores all 128 bytes from the shadow. The refresh entry in
that case returns without even modifying six poisoned flags. This
is a sufficient skip path, not a reconstruction of every skip
predicate in the guests.

<a id="mode-color-cold"></a>
## Cold branch and consumer checks

**Emulated.** Fresh boots, not backfilled probes on the archives.
In each interval match the CPU0 factory to its callback by frame
pointer, sequence, mode, CFG, +AC, +46C and the 32-byte +4F0
sample. Match the CPU0 conversions and selected job address to
that generation, not just the most recent use of the address.
Check the call arguments, return PC, actual 64 bytes after the call,
+3DC4, work destination and settings pointer. The function name
on the passive tap alone is not evidence: the C1.70 factory PC
also executes as unrelated code on C1.62. Exclude 162T/K (observer
faults, not a firmware result). The corrected 162U/L probe uses only
10320E7E for factories. Reject logs with any observer fault.

| Guest | Last log upload end | Last log descriptor copy (TP bounds) | First mode-10 clear (TP bounds) | Mode-10 Off upload end |
|---|---|---|---|---|
| 170T | 31.821034680 | F132 36.129464952–36.129774336 | 39.760653304–39.766345912 | 39.861366304 |
| 170V | 31.854440960 | F133 36.162260224–36.162657400 | 37.758901176–37.763353648 | 37.826485936 |
| 162U | 31.844880216 | F133 36.152629088–36.168728840 | 39.750785368–39.780022656 | 39.819565736 |
| 162L | 31.844880216 | F170 37.388058072–37.389756872 | No mode-10 init | None |

The last log descriptor copy in each row is on 21, **not** a new
upload. In 170T, 170V and 162U, mode 10 is already ordinary
before the first conversion: CFG+50B/C/D is 8C/88/84 at the frame factory.
Both log and Off samples begin with STANDARD. The CPU0 converter
instead distinguishes 119EE338 / 119D59E8 → 80/80/80 from
119EF678 / 119D6D28 → 8C/88/84. The source at W+7C then differs
in both +6 (3 → 1) and the narrow triple (12/20/20 → 24/28/24).
Even **the same C2CF437C** is log in 170T F132 and ordinary in
10 F1. The settings pair starts at 0/0 at the factory in both
cases, reads 1/0 at the old callback and 0/0 at the new one. The
first confirmed loss of the override in the initializer is the
clear; only the full six-window transfer establishes new MIPU RGB.
For example, in 170T the factory sample is bracketed at
39.689026504–39.689026512 s, the first conversion is no earlier
than 39.725603512, and the wide job at 39.738010984–39.755399856
already names that new ordinary cache.

| Mode 10 | F1 CFG / selected | Next initialized F / selected | Last armed callback | Refresh / clear / CPU1 null |
|---|---|---|---|---|
| 170T | C3C63080 / C2CF437C | F8 / C2D11BBC | F5 | 38 / 32 / 31 |
| 170V | C3C5A040 / C2D0B9BC | F7 / C2D0B9BC | F4 | 307 / 302 / 301 |
| 162U | C3C5A040 / C2CF707C | F7 / C2CF707C | F4 | 68 / 63 / 62 |

In each row, F1 refresh is in phase 2, the next initialized
refresh in phase 3. F1 uses +AC=5 only in 170V; all later callbacks
use +AC=1. In 170V that refresh follows START even
though the job sampling interval ends at START. Do not assign
a passive observation the timestamp of an adjacent stop.
For 10 and 21 there are two conversions on every initialized
frame, one on the intervening skipped callbacks. Observe the
handler+7 zero store after the last armed callback. The armed
**initializer** occurs only at F1. Every subsequent initializer
repeats the descriptor operation with the setup byte clear. On C1.70
the mode-10 F1 list names the matching CPU0 work and all six RAM
digests match ROM. The C1.62 tap instead checks the CPU1 call
with R5=C2376904, R1=C2376F1C and LR=102E74B9, not those six RAM
digests. Both have all six padded upload hashes at MIPU.
Later CPU1 table calls pass null. There is no subsequent RGB
upload, even to bank 1, in these recording intervals. This is
not evidence that non-RGB tuning or gain cannot change.

**Separate preview control.** In 162U the first Off operation
precedes mode 10. On 29 the F1 clear falls in
37.750215704–37.778057664 s; the upload ends at 37.887035896.
Check F1–12, including a later initialization. There is only one
conversion per initialized frame here. Wide reuse is 0, args+18
is null, the source is JOB+24 (C2724104), +6=2, triple 24/20/24.
This is the positive control for a *fresh* record. Even with the
same CFG address and ordinary components, 10 does not select it.
On 10 the selected C2CF707C has also served as the cache of
21 F1 in 162U. Unlike the older 162C boot, 162U has F7 as its
next initialized callback, not F10.

**162L is different.** While recording, after the last 21
initialization, the phase-3 factory actually sees frame C2D22300,
sequence 1, CFG C3C5A040, +AC=1, mode 10, word 10000h, 80/80/80
and pre-serialization bytes 0/0 at 37.678326288–37.683588416 s. The next factory
reuses **the same frame and CFG** for 29 after STOP
(37.845163232–37.848264872 s). No CPU0 profile conversion, wide
job selection, refresh or RGB initialization intervenes.
There is no mode-10 callback. The first 29 clear is at
37.918602232–37.919122200 s; its Off upload ends at
38.000920976 s, outside REC. This is not a running update
with rejected log settings: the matching mode-10 decision never
reaches this color consumer.

<a id="mode-color-controls"></a>
## Same-boot archival observations

Times in guest seconds. Count only the recording instance up to the
first finished marker or the 48 s observation limit, not a later
preview, when counting frame callbacks. F2 is not necessarily the
next invocation of the initializer.

| Guest | F1 +AC / word | F1 → next RGB-bearing callback | Refresh / init | CPU1 regular null | Last log upload end → first Off end |
|---|---|---|---|---|---|
| 170C | 1 / 1 | 39.760613888 → F8 39.994709368 | 247 / 241 | 240 | 31.821034680 → 39.861366304 |
| 170V32 | 5 / 1 | 37.757023368 → F7 37.959370864 | 307 / 302 | 301 | 31.854440960 → 37.826485936 |
| 162C | 1 / 1 | 39.751233328 → F10 40.050130328 | 68 / 60 | Not sampled | 31.878498064 → 37.852926752 (29), 39.886695552 (10) |

On 170V32 the next 306 refreshes use +AC=1. In both 170 cases
the F1 CPU1 list contains the six ordinary ROM payloads in the
right work area. No extrapolation of that RAM probe to 162C.
On the two C traces also recheck the [matched CPU0 conversion,
full effective profile](nikon-reroute.md#reroute-color), gain
weights [256,0], exposure and every register witness: 243 / 75
narrow jobs across the archived intervals. The first two measured
AVC reads after START use distinct RAW hashes: FE139/154 and
FE137/152 respectively. This is a color check, not a new verdict
on file closure. Neither C archive samples the clear instruction.

Correction to the [170C color timeline](nikon-reroute.md#reroute-color):
the previously identified first ordinary conversion was the **second**
on that address. Between the preceding refresh and F1, CPU0
converts CFG+4F0 twice. The TP bounds in 170C are
39.725603512–39.738010976 and 39.738010984–39.755399856 s;
in 162C, 39.719696408–39.729213088 and
39.729213096–39.746665712 s. This alone is not proof of
initialization or transfer.

## Address key and replay

EG masters, load base 10020000h. Hex runtime PC / master file
offset, Thumb unless marked ARM. For other ROM addresses subtract
10020000h. RAM and MMIO are not file offsets.

| Landmark | C1.70 | C1.62 |
|---|---|---|
| Frame factory | 103217F2 / 3017F2 | 10320E7E / 300E7E |
| Shadow restore | 1026837E / 24837E | 10268242 / 248242 |
| Shadow save | 10268F1C / 248F1C | 10268DE0 / 248DE0 |
| Job witness | 102D4BDC / 2B4BDC | 102D4828 / 2B4828 |
| Mode 10 compare | 1026849C / 24849C | 10268360 / 248360 |
| Wide +7E flag | 1027565C / 25565C | 10275520 / 255520 |
| Narrow first store (+A, +14) | 10365FB2 / 345FB2 | 103654DA / 3454DA |
| Wide enum +46E read | 102755FC / 2555FC | 102754C0 / 2554C0 |
| Reuse / cache binding | 102D4BA4 / 2B4BA4 | 102D47F0 / 2B47F0 |
| Settings address | 10268532 / 248532 | 102683F6 / 2483F6 |
| Store +8 | 102D496E / 2B496E | 102D45BA / 2B45BA |
| Store +52 | 102D4A86 / 2B4A86 | 102D46D2 / 2B46D2 |
| Set handler+7 | 1026465C / 24465C | 10264520 / 244520 |
| Clear handler+7 | 10266012 / 246012 | 10265ED6 / 245ED6 |
| Refresh | 102686B6 / 2486B6 | 1026857A / 24857A |
| Read handler+7 | 10268852 / 248852 | 10268716 / 248716 |
| Read serialized +8 | 10362896 / 342896 | 10361DBE / 341DBE |
| Clear call | 103628A8 / 3428A8 | 10361DD0 / 341DD0 |
| Copy call | 103628B0 / 3428B0 | 10361DD8 / 341DD8 |
| Post-branch | 103628B4 / 3428B4 | 10361DDC / 341DDC |
| Clear stores (+4) | 1035D2EC / 33D2EC | 1035C394 / 33C394 |
| ARM copy stores (+8) | 1035D200 / 33D200 | 1035C2A8 / 33C2A8 |
| Zero RGB flags | 103628C4 / 3428C4 | 10361DEC / 341DEC |
| RGB gate | 103628E0 / 3428E0 | 10361E08 / 341E08 |
| Read +3DC4 | 103631BC / 3431BC | 103626E4 / 3426E4 |
| Read ordinary +52 | 1036254E / 34254E | 10361A76 / 341A76 |
| Attach work | 10264F2E / 244F2E | 10264DF2 / 244DF2 |
| Test RGB flags | 102C0872 / 2A0872 | 102C04BE / 2A04BE |
| Null list | 102C090C / 2A090C | 102C0558 / 2A0558 |
| CPU1 call | 102E77C0 / 2C77C0 | 102E74B4 / 2C74B4 |
| CPU1 receiver | 102E823A / 2C823A | 102E7F2E / 2C7F2E |
| MMIO store | 1036EBD2 / 34EBD2 | 1036E3D6 / 34E3D6 |

Run under the [host storage contract](../research-storage.md),
1 GiB per command, no guest or scratch products. Use original
[170C, 162C and 162R](nikon-reroute.md#reroute-color) logs and ledgers,
C register witnesses, and [170V32](nikon-routes.md#routes-components)
in its Stage 39 directory. Each MC40 input is one named directory
with points.log, fixture.json, ddc.jsonl and events.jsonl. Log seals are verified before accepting
the results. Missing evidence blocks the respective check.

```sh
.venv/bin/python -B scripts/trace_nikon_mode_color.py C1.70 "$M170" "$decision36/170C" "$routes39"
.venv/bin/python -B scripts/trace_nikon_mode_color.py C1.62 "$M162" "$producer34/162C" "$display37/162R"
for label in 170T 170V; do
  .venv/bin/python -B scripts/trace_nikon_mode_color.py --cold C1.70 "$M170" "$stage/$label"
done
for label in 162U 162L; do
  .venv/bin/python -B scripts/trace_nikon_mode_color.py --cold C1.62 "$M162" "$stage/$label"
done
```

<details>
<summary>Evidence graph · mode 10 cache and refresh</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-mode-color",
  "label":"Does mode 10 itself exclude log RGB at setup or reload RGB at each refresh?",
  "anchor":"nikon-mode-color",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/trace_nikon_mode_color.py","scripts/trace_profile_readers.py","scripts/check_nikon_reroute.py","scripts/check_nikon_routes.py","scripts/check_nikon_producer.py","scripts/check_nikon_rgb_route.py","scripts/trace_nikon_decision.py","scripts/check_nikon_decision_graph.py"],
  "conditions":"Stage 36 170C, 39 170V32, 34 162C and 37 162R. MC40 170T, 170V, 162U, 162L. Original mode-10 fragments on private comparison snapshots, phase 3 and synthetic auxiliary records.",
  "limits":"Not cold N-Log on 10. Separate fragments and CPU1 RAM; no full scheduler, upload of all calibration fields or hardware claim.",
  "nodes":[
    {"id":"object.nikon-mode-color-cache","label":"Wide cache test","anchor":"mode-color-start","space":"runtime-code","addresses":{"C1.70":"0x102D4BA4","C1.62":"0x102D47F0"}},
    {"id":"claim.nikon-mode-color-cache","label":"Mode 10 selects the narrow cache but derives RGB override separately from the wide enum.","anchor":"mode-color-start","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-mode-color-restored","label":"Isolated mode 10 setup on the restored 162R comparison input uploads all six log RGB windows.","builds":["C1.62"],"anchor":"mode-color-start","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-mode-color-pending","label":"A phase-3 factory in 162L sees the log components and mode 10 but no matching conversion, refresh or upload follows.","builds":["C1.62"],"anchor":"mode-color-cold","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-mode-color-cold","label":"The sampled mode 10 F1 calls clear the override and upload ordinary RGB. Later clears do not upload again.","anchor":"mode-color-cold","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-mode-color-update","label":"With setup latch cleared, a copied log descriptor suffices for a six-window RGB upload in this isolated update.","anchor":"mode-color-update","evidence":["static","emulated"],"hypothesis":"refuted"}
  ],
  "edges":[
    ["exp.nikon-mode-color","depends_on","exp.nikon-reroute"],
    ["exp.nikon-mode-color","depends_on","exp.nikon-routes"],
    ["exp.nikon-mode-color","depends_on","exp.nikon-ramp"],
    ["claim.nikon-mode-color-cache","depends_on","object.nikon-mode-color-cache"],
    ["claim.nikon-mode-color-cache","depends_on","claim.nikon-route"],
    ["claim.nikon-mode-color-restored","depends_on","claim.nikon-decision-record"],
    ["claim.nikon-mode-color-restored","depends_on","claim.nikon-mode-color-cache"],
    ["claim.nikon-mode-color-pending","depends_on","claim.nikon-decision-record"],
    ["claim.nikon-mode-color-cold","depends_on","claim.nikon-mode-color-cache"],
    ["claim.nikon-mode-color-update","depends_on","claim.nikon-mode-color-cache"]
  ]
}
```

</details>
