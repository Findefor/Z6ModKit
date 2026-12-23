<a id="nikon-active-validator-order"></a>
# Active recording validator: causal order and RAW freshness

## Question and predictions

Can the #101 verifier credit a row resolved after W1, or report a frame
with a newer RAW already present as younger than the measured period?
The review's first control keeps the IIP bus base at `200` and the
resolved W8 at `100`, but moves `AC written` before `AC row`. The
second sets age to 33,360,000 ns, the observed period to 33,356,944 ns
and puts a newer RAW before sync. Both must fail their respective
causality or measured-freshness checks. A failed off/color take with
no W1 write, and a valid write from the pre-selection window, must
remain valid observations.

## Inputs and observed results

Against #101 main `ec38204`, the reduced row control was accepted,
as was the same mutation of the W1 order and bus join on each original
60-picture route replay. The old age report returned
`status: PASS, newer_raw: 1`. No master or guest is needed for either
reduced test. The changed verifier rejects the late resolution on both
builds, a bind before programming or against an already superseded
slot, inverted path and DMA proof, and a read before completion.
Unbound control arms still do not require a synthetic bind. C1.70 and C1.62 use the same
validators and existing build-specific #101 evidence at load base
`0x10020000`. No new QEMU execution or device I/O is needed.

Replay the original active, handoff and wide reports with the same
checker commands and model/tape pins in the
[active](nikon-active.md#reproduce-privately),
[handoff](nikon-handoff.md#reproduce-privately) and
[word](nikon-word-route.md#reproduction) cards. Compare every field
against the original output after stripping the newly added
`freshness` object and `frames[].next_raw_period_ns`. Unit controls:

```sh
python3 -m unittest discover -s tests -p test_nikon_active.py
python3 -m unittest discover -s tests -p test_nikon_handoff.py
```

The 22 original #101 host reports (11 per build) reproduce all original
fields, including the log hash, picture hashes, host status and MOV
clock. This includes the six discontinuous off/color/W8 controls;
they were not promoted to full-stream passes. For the other sixteen
reports (route, handoff, word route and word handoff, 60 and 300 each),
the observed intervals include both 33,356,944 and 33,370,000 ns:

| Build | Host recheck | Fixed age | Actual period | Newest RAW at sync |
|---|---:|---|---|---|
| C1.70 | PASS 11/11 | PASS | PASS | PASS |
| C1.62 | PASS 11/11 | FAIL on every sample | FAIL on every sample | FAIL on every sample |

## Transfer boundaries found in integration review

A separate review of the integration candidate found additional false
passes despite correct timestamps. On each build's unredirected color
control we moved (a) an FHD W8 store past the corresponding VCL, (b)
the first bank status/ACK pair before sync, between sync and load, or
between load and VCL, and (c) the W1 write receipt past its completion
tick. All ten mutations passed before the fix with unchanged frame
reports; all ten are now rejected. No input log was edited on disk.

The validator checks the FHD store inside the matching development
span, requires the W1 receipt before its synchronous completion
witnesses and checks the uninterrupted sync → byte load → optional
word load → VCL span. Bank receipts and timer events must also be
monotone together. These checks use the pinned trace grammar, not a
claim that real DMA executes synchronously.

## Evidence and limits

Each W1 DMA path and complete receipt must follow the take and any
resolution/bind in log order, even when their virtual timestamps
are identical. The bound arm must see both current programmed slot
words before binding, after the previous sample's read; all arms
require the current words before sync. A frame consumes
only completions observed before sync, with matching virtual times,
planes and hashes. The absence of a full W1 for a refused source is
not a completed write. No change to source selection, period,
emulator, firmware, or movie bytes.

The legacy `single_period` stays a strict fixed **33,370,000 ns**
threshold. The new `freshness.actual_period` uses each selected
RAW's interval to the next observed RAW (strictly younger);
`freshness.newest_raw_at_sync` uses the latest RAW at the sync
event in trace order. A next RAW at the same timestamp but logged
after sync can fail the former without failing the latter. Neither
metric implies scene synchronization, silicon timing or native
buffer ownership.

**Next:** use those separate results when testing W1 ownership and
the phase difference across builds.

<details>
<summary>Evidence graph · Active recorder validator regressions</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-active-validator-order",
  "label": "Active recorder causal order and freshness regression controls",
  "anchor": "nikon-active-validator-order",
  "runs": {"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts": ["scripts/check_nikon_active.py","scripts/check_nikon_handoff.py","scripts/check_nikon_word_writer.py"],
  "conditions": "Synthetic mutations of the #101 witness grammar; replay of existing active byte and word checker inputs, without new emulation.",
  "limits": "Host validation only. Fixed age, observed RAW interval and newest RAW in log order are independent of picture continuity and physical camera behavior.",
  "nodes": [
    {"id":"claim.nikon-active-validator-order","label":"A late row resolution or out-of-order W1 witness can satisfy the corrected active validator.","evidence":["static"],"hypothesis":"refuted"},
    {"id":"claim.nikon-active-validator-span","label":"The tested deferred W8 store, late W1 receipt or premature bank receipt still passes the corrected active validator.","evidence":["static"],"hypothesis":"refuted"},
    {"id":"claim.nikon-active-validator-age","label":"The fixed 33,370,000 ns age limit alone can imply newest observed RAW at sync.","evidence":["static"],"hypothesis":"refuted"}
  ],
  "edges": [
    ["claim.nikon-active-validator-span","depends_on","claim.nikon-active-validator-order"],
    ["claim.nikon-active-validator-order","depends_on","claim.nikon-handoff-programmed"],
    ["claim.nikon-active-validator-age","depends_on","claim.nikon-active-age"]
  ]
}
```
</details>
