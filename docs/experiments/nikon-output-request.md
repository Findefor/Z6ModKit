<a id="nikon-output-request"></a>
# What waits after the display report?

**Z6 II · C1.70 discovery, C1.62 verification · offline.** The
[phase-6 observation](nikon-rec-state.md#nikon-rec-state-selector) did not
identify a caller. The discriminant here is **what survives a rejected
connection**, and whether the movie owner can cause a new build while
that object is unchanged. All addresses, offsets, masks and event codes are
hex; property values and fallback inputs below are decimal.

**Result: two requests, not one delayed output record.** The display
subscriber requests connection. The controller retains a callback, not
a work item carrying an output record. Its eventual success signals the
output worker. Independently, the movie owner signals that worker on the
way to stage 6. The latter path builds even without HPD; the *byte it
builds* differs with HPD. These are bounded original-code results, not
a scheduler trace, a recording, or a demonstration of physical HDMI.

<a id="request-connection"></a>
## Connection: what is pending?

`static`, `emulated` · **Supported on both masters.** If the connection
already put a build on the worker, the worker signal should be present
while the controller is blocked. Instead the sequence is:

1. Same [report](avc-profile-state.md#state-event) and
   [subscriber](avc-display-notice.md#notice-path) as before. Command 5
   registers the Thumb callback at display `+2D0` with `+2D4=2`. The
   `4206101E` handler stores 1, then the callback sees **`42061200(1)`**.
   One 28-byte message has command `2C` at `+10`, argument 0 at `+14`.
   The host hands this unchanged packet to the original receiver.
2. Controller 4 advances the HDMI channel byte `+21` from 0 to 1 to 2.
   Device `+154` now points at the tested row, **not** the prior reset
   row with a null service. For index 4, row method `+34` returns 0 if
   the word at row `+108` is 5, 6 or 7, before the service check.
   This row word, the movie owner's byte, the movie dispatcher phase,
   and the channel byte are **different storage**.
3. On rejection the controller arms slot 5: active word 1, Thumb retry
   address, channel pointer. The `45` handler walks eight 12-byte slots,
   calls the stored pointer with the stored channel, and tests again.
   This is not a second `2C` packet. Controller command `45` is supplied
   by the harness, not a measured timer interval.
4. A zero value in the **same** selected row (`+108=0`) removes that veto.
   With the other checks clear, the initialized service can still reject
   index 4: its nonzero veto word does so. With that word zero, the next
   retry submits `3300=1`, advances 2→3→4, clears the slot, and status
   `(4,2)` signals `2000`. One extra `45` does not duplicate the submit
   or signal. The earlier [empty 3300-only resolver pass](avc-display-notice.md#notice-contrast)
   did not test this separate notification.

| Runtime landmark | C1.70 | C1.62 |
| --- | --- | --- |
| Display handler / state store / registered callback | `104DFB4A / 104DFB06 / 1042FA24` | `104DC25A / 104DC216 / 1042EB3C` |
| Queue / receiver / controller | `C209FA58 / 102050C8 / 1042FA6E` | `C209CE18 / 102050C8 / 1042EB86` |
| Device / selected row / index guard | `C1818BE0 / C1819614 / 10246ED0` | `C1818980 / C18193B4 / 10246D94` |
| Channel / rejection test / slot 5 | `C20986A0 / 1042FB92 / C209892C` | `C2095A60 / 1042ECAA / C2095CEC` |
| Command 45 / indirect call / retry entry | `10431416 / 1043143C / 1042FB78` | `1043052E / 10430554 / 1042EC90` |
| Service check / index switch / veto word | `1029AD16 / 104AD978 / C181A6FC` | `1029AAEA / 106382C0 / C181A49C` |
| Submit / status handler / signal object | `1042FC22 / 104AD842 / C181C584` | `1042ED3A / 1063818A / C181C324` |
| App / worker bit test / event 6 handler | `C181D9E4 / 1053FFCC / 10543C1A` | `C181D784 / 1053C4BC / 105400A2` |

There is a **second, separable** defer path. The worker tests bit 13 of
R4; `80` alone skips that branch. With `2000` it dispatches event **6**
through the app's `+70 + 4 × byte(+6C)` vector. Forcing app `+D7=1`
in this fixture reposts `2000` instead of building. Clearing the byte and
consuming that repost enters the builder. This counterfactual is **not**
evidence that a post-admission defer occurred during REC.

<a id="request-movie"></a>
## Movie: an independent cause

`static`, `emulated` · **Supported on both masters.** The
[mode-2 owner](avc-stop-pending.md#movie-mode2) receives `0416001B`
and requests a one-byte handoff to its stage-6 handler. With owner byte
5 and input 1 it reaches the stage-6 API **without** the `3F` notification.
With input 0 the owner advances to 6 and emits `0410003F` **before** the
call to the stage-6 API. The positive slice stops after the event callback,
not after that API. The separate START emitter produces `0410003C`.

Both notifications pass through owner vector `+C` → `10204E3C` → device
forwarder → subscriber. START posts latch index 3, STOP posts 5. Each
writes the payload pointer and sets a word at `latch + 4 × index`, then
signals `80`. This is not the controller retry slot numbered 5. Worker
event **9** polls latches; it is **not** a one-to-one decode of wake bit
`80`. The latch reader returns the prior word and clears it. For the
tested mode 5, STOP enters the build path. A second read falls through;
a fresh value in mode 4 is consumed without taking that build branch.
The pending connection and `3300` remain unchanged across the STOP test.

| Runtime landmark | C1.70 | C1.62 |
| --- | --- | --- |
| Owner receiver / handler / stage-6 API | `103EAE80 / 103E9D26 / 10325C62` | `103EC5A4 / 103EB45C / 103252EE` |
| Owner byte / vector / subscriber slot | `C23E2BBC / C18694B0 / C1886150` | `C23DFF1C / C1869030 / C1885CD0` |
| START / STOP calls to event prefix helper | `103EC0D2 / 103E9D7E` | `103ED7F6 / 103EB4B4` |
| Subscriber / latch base / store / clear | `104ACC6A / C201BEA0 / 104ABD0E / 104AC158` | `106375B2 / C20192C4 / 10636656 / 10636AA0` |
| Worker event 9 call / mode-5 poll | `1053FF90 / 10541BAA` | `1053C480 / 1053E09A` |
| Dispatch / wrapper / builder | `10632ABA / 106BF4E8 / 106BF32A` | `1063471E / 106C2204 / 106C2046` |
| Store 1 / store 0 / read back R4+44 | `106BF3B8 / 106BF3BE / 106BF3C2` | `106C20D4 / 106C20DA / 106C20DE` |

At dispatch, `R0..R2=(1,1,0)` in all three cases. The common helper
`10620E38 / 106212F8` saves four registers and reserves `18` bytes;
**[SP+24]** at dispatch is its saved Thumb LR. STOP and connect have
the **same** R3. Their distinct return addresses disambiguate them,
including the connect tail branch through `10620F68 / 10621428`.
We check the builder LR, the actual store site and the byte afterwards.

| Cause | Saved LR C1.70 / C1.62 | R3 | 3300 / fallback input / +44 with HPD | Four low samples |
| --- | --- | --- | --- | --- |
| START emitter control, before monitor | `10541C65 / 1053E155` | 1 | 0 / 3 / 1 | 0 / 3 / 1 |
| STOP, before admission | `10541D75 / 1053E265` | 0 | **0 / 16 / 0** | **0 / 3 / 1** |
| Connect after admission | `10543D15 / 1054019D` | 0 | 1 / 16 / 0 | absent |

**Interpretation.** H1 holds only for the connection's worker signal
while the row blocks it; the upstream connection request exists. H2
holds for that pending connection, not a queued profile record. H3 is
supported: STOP neither needs nor consumes the retry. These slices do
not establish H4 or when an effective property becomes visible. A
changed candidate is not a profile commit.

<a id="request-controls"></a>
## Reproduce and delimit

Base `f7b889d` plus this change. [Package provenance and master extraction](mipu-avc-frame-identity.md#inputs-and-method).
Stock little-endian ARM/Thumb at `10020000`; ROM file offset = VA minus
base, not applicable to RAM. Python 3.9.6, Unicorn 2.1.4, macOS arm64.
[Replay](../../scripts/check_nikon_output_request.py) ·
[public counterexamples](../../tests/test_nikon_output_request.py).

```sh
.venv/bin/python scripts/check_nikon_output_request.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
.venv/bin/python scripts/check_nikon_output_request.py C1.62 work/analysis/Z6_2_0162/eg1850_mas_0162a.bin
.venv/bin/python -m unittest discover -s tests -p test_nikon_output_request.py
```

| Master | SHA-256 checked before execution | Run |
| --- | --- | --- |
| C1.70 eg1850_mas_01700 | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | PASS |
| C1.62 eg1850_mas_0162a | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | PASS |

Two fresh CPUs per master. Same [display fixture](avc-display-notice.md#notice-method)
with original command registration, synthetic EDID and four high versus
four low samples. START is an emitter control at fixture installation,
**before** property defaults and the initial resolver, not a full START
or admission test. Both STOP cases follow defaults and movie selection.
For high samples, deliver `2C` with row value 6. The controlled `45`
sequence tests row values 6, 7, 5, 0 (service veto), 0 (clear), 0
(duplicate). These are interventions, **not** a natural phase order.
Only the prefix of the stock row setter through its store runs.
The low arm has no report or connection command.

Host scaffolding: bind the row and initialize service lookup
`C1811E50=1`, `C1811E60=503`, `C1811E94` from the getter at `C1811E90`;
choose app vector index 1, an uncontended counter and a synthetic event
handle. Copy the original device and subscriber pointers to their
respective slots, not a replay of their full installation. Optional
owner `+18` callback absent. Set owner state 5 for each handoff and
restore idle 0 before the connect worker. Transfer owner arguments,
packet and wake masks manually. Stop each worker at the first
post-store PC; **do not** call the prior harness's separate builder.
Inherited display, lock, allocation and scheduling stubs remain.
Additional boundaries: timer operations, clocks, port `(8,1)`, helper
`104AE77A / 104AAF7E`, and the connect-only side service
`1057F840 / 1057A060 (16,1,0,0)` return zero. The latter's immediate
return is unused; its task and side effects are unmeasured. No host
write to the retry slot, latch, `3300` or `+44`. No physical timing or
RTOS causality inferred from the host joins.

**Next discriminator:** in continuous execution, pair the actual
controller verdicts and latch writes/clears with these parent PCs,
then follow the changed byte into the resolver and live properties.

<details>
<summary>Evidence graph — connection retry versus movie latch</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-output-request",
  "label":"Connection retry and independent movie worker entries through output +44",
  "anchor":"nikon-output-request",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_nikon_output_request.py","scripts/movie_mode2_upper.py","scripts/trace_display_notice.py","scripts/trace_avc_profile_state.py","scripts/check_w8_selector.py","scripts/check_w8_selector_input.py"],
  "conditions":"Synthetic display levels, selected DeviceState row and service, manually joined commands, owner notification and event flags. Each worker stops after +44.",
  "limits":"Not continuous execution. No measured scheduling, property application, pixels or hardware inference.",
  "nodes":[
    {"id":"condition.nikon-output-slices","label":"Original code with manual handoffs, controlled state and service boundaries","anchor":"request-controls"},
    {"id":"object.nikon-output-retry","label":"Controller timer slot 5","anchor":"request-connection","space":"runtime-ram","addresses":{"C1.70":"0xC209892C","C1.62":"0xC2095CEC"}},
    {"id":"object.nikon-output-latch","label":"Movie event latch array, not the timer slots","anchor":"request-movie","space":"runtime-ram","addresses":{"C1.70":"0xC201BEA0","C1.62":"0xC20192C4"}},
    {"id":"claim.nikon-output-request","label":"Row values 5, 6 and 7 hold the connection retry before 3300 and the worker signal. Releasing both vetoes permits one submit and signal.","anchor":"request-connection","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-output-stop","label":"The movie owner independently triggers a build via latch 5. Before admission STOP yields +44=0 with HPD and 1 without it.","anchor":"request-movie","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-output-repost","label":"A separate nonzero app +D7 control reposts the admitted event instead of immediately building.","anchor":"request-connection","hypothesis":"supported","evidence":["static","emulated"]}
  ],
  "edges":[
    ["exp.nikon-output-request","depends_on","exp.avc-display-notice"],
    ["claim.nikon-output-request","depends_on","object.nikon-output-retry"],
    ["claim.nikon-output-request","depends_on","claim.avc-display-notice"],
    ["claim.nikon-output-stop","depends_on","object.nikon-output-latch"],
    ["claim.nikon-output-stop","depends_on","claim.nikon-rec-state-selector"],
    ["claim.nikon-output-repost","depends_on","claim.nikon-output-request"],
    ["claim.nikon-output-request","limited_by","condition.nikon-output-slices"],
    ["claim.nikon-output-stop","limited_by","condition.nikon-output-slices"],
    ["claim.nikon-output-repost","limited_by","condition.nikon-output-slices"],
    ["exp.nikon-output-request","depends_on","question.nikon-rec-state-worker"]
  ]
}
```

</details>
