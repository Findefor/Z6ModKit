# Does the periodic Ex MCU packet stop the stream?

<a id="nikon-stream-wire"></a>

**C1.62 only · offline · hardware NO-GO.** [Overlap O](nikon-overlap.md)
has no wire ledger. X repeats its cold ready-card FHD 30000/1001 N-Log
request, HDMI 10-bit request, lever 20, HPD 22/36, REC 36.086/36.350,
end 48 s. Compare the guest clocks, not just the input labels.
Master eg1850_mas_0162a, base 0x10020000. All instruction addresses
below are Thumb runtime PCs, not file offsets. Synthetic Ex MCU blocks,
sensor, MIPU, IIP and AVC; no physical timing claim.

[PR #90](nikon-exmcu-phase.md#nikon-exmcu-receiver) demonstrated a
mask-4 wait and phase 4 under **different** inputs. If the 37.6 push
stops job 9 directly, its reception must precede that release. If it
unblocks an outstanding request while a distinct CPU1 path issues
readiness, moving the packet may move STOP without moving the stream
end. A signed time difference alone cannot identify the sender.

## Controls

O supplies only boundaries. X adds the passive [packet and instruction
observer](../../patches/nikon-exmcu-phase.patch) to the same GDB sites.
The ledger requires every push, synchronous reply, transfer and reuse
in order with checkpoint totals. A due label is not RX. The request
must match the actual XT operands, not a command number guessed from
the scheduled payload. XP positions are ordered; only neighbouring
TP/XQ clocks bound them. The 2,5 key is a GDB observation inside
this guest, not a timestamp imported from another run.

| Virtual ns | O | X |
|---|---:|---:|
| START | 36675315032 | 36675315032 |
| Job 9 release | 37348172752 | 37348172752 |
| MP34 end | 37385265264 | 37385265264 |
| Key 2,5 | 37692150416 | 37692150416 |
| STOP | 37692604248 | 37692604248 |
| MOV close | 37795125648 | 37795125648 |

<a id="wire-chain"></a>
## What was waiting?

X: 0109/02 TX at 37348609312, after job 9 release but before MP34
end. The send returns 1 and CPU0 waits at 1039876E with mask 4,
object C1867E2C and timeout argument 3000. No automatic reply
and no other complete transfer intervenes. Packet 154 is enqueued at
37600000000, taken at 37600076552 and received at 37600085696.
The decoder and subtype-3 adapter reach 03030021, bit 2 and
03030001. The callback signals the same object and the original
waiter returns 1 at 10398772 on the same stack. This is the #90
ordinary probe, not the extra format/filter depth arm.

In X, CPU1 sees 43040109/3 at 10491620 **before RX**, bounded by
37519093904–37544898512. It sets mask 1000 (hex) on C296B570.
The upper path consumes it in state 1, runs the helper and emits
04180101/3 at 104765E2 **after resume**, bounded by
37685558312–37687877728. These are separate observations.
The later arrival cannot directly initiate the earlier source call,
release or model end. It can unblock the waiting CPU. Nothing here
establishes that the packet alone decides to stop.

The key at 10247232 precedes even the readiness post. Between
37692195600 and 37692567488 the 10320303 callback is copied and
dispatched; CPU0 selects 4, copies 00 04, acknowledges, signals
and dispatches 10319005 with argument 0400. The STOP tail at
1045AABC takes argument 0. The queue checks bind the same callback,
payload, stack and receiver, not an arbitrary earlier post.
RX to STOP is 92518552 ns. RX follows release by 251912944 ns and
model end by 214820432 ns.

**Run PASS (O/X).** Equal boundaries, 129 XQ / 51 XP at 10 s,
754 XQ / 9819 XP at 48 s. In memory, deleting the XT, full RX,
resume or stage-4 tail each fails ledger validation. Changing the
resume result or tail phase while preserving row counts fails the
native checks.

<a id="wire-delay"></a>
## Delay only the 37.6 s instance

**Run PASS (D), no closed MOV by 48 s.** Identical initial inputs,
observer ELF, key schedule and periodic packet bytes. Only one
deadline moves to 38.1 s. The ledger has 129 XQ / 51 XP at 10 s,
746 XQ / 8930 XP at 48 s. Times are virtual ns. Brackets bound
ordered XP rows, not interpolated clocks. The wait duration subtracts
the latest possible entry from the earliest return and vice versa.

| Observation | X | D |
|---|---:|---:|
| START | 36675315032 | 36675315032 |
| Job 9 release | 37348172752 | 37348172752 |
| 0109/02 TX | 37348609312 | 37348609312 |
| MP34 end | 37385265264 | 37385265264 |
| 04180101/3 | 37685558312–37687877728 | 37652201368–37668747728 |
| Key 2,5 | 37692150416 | 37668747728 |
| CPU1 readiness copy | 37692195600–37692567488 | 37668794256–37678326288 |
| Full 09:03 RX | 37600085696 | 38100073512 |
| Mask-4 wait duration | 251332960–263003088 | 751320776–752381056 |
| CPU0 readiness dispatch and phase-4 copy/dispatch | 37692195600–37692567488 | 38100073512–38100990368 |
| STOP | 37692604248 | 38101015688 |
| RX to STOP | 92518552 | 942176 |
| MOV close | 37795125648 | Not observed |

D takes packet 155 at 38100064368. One intervening 0208/04
reply (packet 154, RX 37747565400) does not release the waiter.
The original 43040109/3 source remains in the same bracket.
The movie message, key and CPU1 readiness copy now all precede
the target RX. The CPU0 callback dispatch still follows the
same wait return at 10398772, then the phase-4 job is posted.
Readiness is not phase 4. The key moves **earlier** by 23402688 ns,
RX later by 499987816 ns and STOP later by 408411440 ns.
This supports a scheduling constraint on dispatch, not a fixed
RX-to-STOP delay, a software AND gate or an Ex MCU STOP command.

The ordinary #90 completion probe sees 04190042 before stage 6
in X and after it in D (38152555528–38178680448). Both dispatch
the corresponding callback. X then reaches 04190041, 041B0060
and mask 40 (hex); D has none through the terminal checkpoint.
D has six phase observations and no file-close sequence or MOV.
This is the same **order split** as #90, not a new depth trace
of the ROM decision. The precise state transition remains open.

## Replay

Run the following on finished guest directories, each with a sibling
log. The checker validates the original fixture and master, controlled
inputs and output ledgers. Reproduce the O control with the
[overlap recipe](nikon-overlap.md); X uses the stream runner in
wire mode with deadline 37600 and D with 38100. No camera access. The delayed arm
requires the same binary and a manifest differing only at the
37.6 s instance.

```sh
"$py" scripts/check_nikon_stream_wire.py "$O" "$X" "$D"
"$py" -m unittest discover -s tests -p test_nikon_stream_wire.py
```

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-stream-wire",
  "label":"Periodic 09:03 reception and STOP ordering in the C1.62 overlap",
  "anchor":"nikon-stream-wire",
  "runs":{"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_stream_wire.py","scripts/check_nikon_exmcu_phase.py","scripts/nikon_exmcu_fifo.py","scripts/check_nikon_producer.py","scripts/run_nikon_stream.py","scripts/relink_nikon_stream.py"],
  "conditions":"Cold C1.62 overlap, single 09:03 instance at 37.6 versus 38.1 s, 48 s terminal checkpoint.",
  "limits":"Synthetic input and model only. XP order, bounded clocks, no physical result. No C1.70 replay of the C1.62-only admission.",
  "nodes":[
    {"id":"claim.nikon-stream-wire-late","label":"The 37.6 s instance directly causes earlier job 9 release or MP34 end.","anchor":"wire-chain","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-stream-wire-wait","label":"The periodic 09:03 instance reaches the mask-4 waiter backing the outstanding 0109/02 request.","anchor":"wire-chain","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-stream-wire-order","label":"In X the 43040109 source precedes RX and the 04180101 message follows resume. The 2,5 key precedes the phase-4 post.","anchor":"wire-chain","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-stream-wire-delay","label":"Moving just the periodic instance delays STOP without moving release or MP34 end. In D the key and readiness copy precede RX; CPU0 dispatch and the phase-4 post follow resume.","anchor":"wire-delay","hypothesis":"supported","evidence":["emulated"]},
    {"id":"claim.nikon-stream-wire-close","label":"The 04190042 delivery crosses stage 6 between X and D. Only X reaches close by 48 s.","anchor":"wire-delay","hypothesis":"supported","evidence":["emulated"]},
    {"id":"question.nikon-stream-wire-state","label":"Does the same stage-6 ROM decision as in the early HPD controls explain the bounded D outcome?","anchor":"wire-delay","hypothesis":"open","evidence":["unverified"]}
  ],
  "edges":[
    ["exp.nikon-stream-wire","depends_on","exp.nikon-overlap"],
    ["exp.nikon-stream-wire","depends_on","exp.nikon-exmcu-phase"],
    ["claim.nikon-stream-wire-order","depends_on","claim.nikon-stream-wire-wait"],
    ["claim.nikon-stream-wire-delay","depends_on","claim.nikon-stream-wire-order"],
    ["claim.nikon-stream-wire-close","depends_on","claim.nikon-stream-wire-delay"],
    ["question.nikon-stream-wire-state","depends_on","claim.nikon-stream-wire-close"]
  ]
}
```
</details>
