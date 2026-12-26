<a id="nikon-preroll"></a>
# Single-guest N-Log pre-roll: when are the pixels actually encoded?

**C1.70 PASS, C1.62 PASS** for the 41.96 s diagnostic. **42 s publication FAIL**
on both builds. Hardware NO-GO. This is not live internal N-Log.
The firmware admits Off, not N-Log. A modified QEMU model retains
measured pre-roll in process memory. Only the model reads that
memory, never the firmware. The card, writer, master and controls
remain guest-side; no transfer from another capture, remux or grade.

## Discriminator

Can one original record guest supply verified N-Log W1 to the
[diagnostic #95 callback](nikon-native-avc.md) after an admitted START,
without an input file? Would the active profile still be N-Log?
Compare a second STOP 40 ms earlier, keeping the source interval,
first REC, HPD and second REC fixed. Count **emitted** IDRs against
**stored** samples; file size and successful decode cannot prove this.

Same [masters, address convention, FE43–123 proof and negative
controls](nikon-movie-bridge.md) as the two-boot test. No /feed or
local DI fallback. The separate #96 capture is a reference for equality
of the pre-disconnect traffic only. A cold factory/defaults run is not
a second recording guest. For each eligible W1, the model saves an
immutable 3,110,400-byte surface when the W1 evaluation completes.
Reject any discrepant save list, missing seal, orphan load, wrong
frame, hash or order. The offline checker replays every FE and MIPU,
checks the selected RP/RS row and the sealed last-writer footprint and
binds the measured W1 digest to the in-process load, emitted VCL and
full untrimmed NV12 decode. A held picture always points to its actual
earlier generation. No claim of real-time freshness or audio alignment
to the pre-recorded scene.

## Stock transition inside the diagnostic guest

Lever 20 s, HPD 22 s, first REC 35 s: N-Log cache 0:512, result
0, no intent. At 36 s only **modeled HPD** falls. The original handler
reports [0,18]. The first cache commit already allows 1:0 while the
snapshot still reads [0,1,0]. The following commit shows [1,0,0].
Second REC 39 s passes the condition. The active MIPU jobs change
profile **before** the accepted START. Verify the six RGB windows on
every job, not pitch alone. Times are virtual seconds in each run.

| Observed event | C1.70 | C1.62 |
|---|---:|---:|
| Handler / cache 1:0 | 36.082494552 / 36.083355568 | 36.082412400 / 36.083327192 |
| Snapshot Off | 36.209855440 | 36.374939992 |
| Last N-Log / pitch 3024 | FE132 at 36.225832768 | FE137 at 36.392598768 |
| Intent / upper pre-request | 39.001222152 / 39.693723576 | 39.001471352 / 39.693788680 |
| First Off / pitch 2016 | FE133 at 39.829615000 | FE138 at 39.828601000 |
| Accepted START | 39.914516184 | 39.914585744 |

No **registered 2014×1130 VF jobs** cover that gap. The stronger
original wording ("No MIPU jobs") was wrong: [stage 34](nikon-producer.md#producer-gap)
finds a 1508×846 preview development, 136 / 141, written to both rings.
The table bounds application; it does not timestamp the internal
reconfiguration itself. A snapshot alone is not a pixel witness.
The live path does **not** maintain N-Log through this transition.
The pre-roll replay starts after the admitted START and consumes the
saved surfaces in FE tick order, not current Off output.

## Publication and the missing final bank

C1.70 STOP 41.96: **60/60** syncs → IDRs → FAT samples → exact
decodes, 47 distinct and 13 holds. First sync 40.295384544, upper
STOP returns 41.965265176, last picture sync 42.264123152, terminal
reset 42.282817704. 22 programmed bank triples including two ahead.
The guest records 730950 bytes with SHA-256
`c4631938f1cdcf89f657d5d99b6eefad5561154cf46bd39598c2ad776ad5667f`.

The independent C1.70 cold repeat has a different log digest but
identical proof rows, times, bank count, VCLs and MOV bytes.

C1.62 STOP 41.96: **60/60**, 45 distinct and 15 holds, 753634 bytes.
Host and complete publication PASS. As on C1.70, the first 60 VCLs
also match those in the corresponding separate-writer N-Log test:
a comparison of payloads, not a transfer of provenance across logs.

At STOP 42.00 the same C1.70 **MOV bytes** cover only the first
**60 of 63** emitted IDRs. C1.62 also omits 61–63 (60 decoded,
45 distinct), SHA-256
`fb8639a4d7bde1f37320846c5862f9eb06bf42f8c1790a293e40d10d4dbd995e`.
On both builds the final MOV is byte-identical between schedules
within that build. The extra loads are FE103/104/105 on C1.70 and
FE103/104/104 on C1.62. Both traces have the extra sync triple and
bank receipt, then reset;
the VCL sequence in mdat ends at 60. The loss is bounded between
emission and guest publication, not localized to a particular
firmware routine. A complete decode alone would hide it. C1.70/42
also reports a host QMP quit reset after virtual end (**host FAIL**).
Guest close and extraction are verified separately. C1.62/42
**host PASS** excludes that host failure as a necessary condition.

On both builds, mutating a real load to use the preceding W1 hash,
moving a save before its seal or crediting the unpublished triple in
strict mode fails. In the separate bridge, substituting the local
writer hash on a hold also fails.

Acceptance correction: the first allowing commit could previously
name the wrong cache or mode, and a handler time could fall outside
its key press. Both post-HPD commits must target the same cache as
the decisions and admission, mode 0, same source, gate 110 → 000,
no inhibit. Check each handler against the 100 ms press and its
logged edges. Changing just the first destination, mode, gate word,
dropping a release or advancing the STOP handler to 41.1 s now
fails on all five logs. The original measurements do not change.

Files: H.264 lossless 8-bit 4:2:0, 1920×1080, 30000/1001, 60 coded,
59 edit-visible, four stss entries. CTTS assigns only 20/60; do not
infer complete composition timing. 96096 stereo PCM frames match
2.002 s of coded video exactly, not the pre-roll scene's wall time.
Next question: which per-bank producer/writer handshake limits the
last submitted triple when the STOP phase changes?

## Private reproduction

Use the [same read-only Linux build mounts, offline flags and
LAB_* settings](nikon-movie-bridge.md#private-reproduction). Build
and run the separate ELF below, never the bridge ELF. The relinker
pins SHA-256 `4d02b9ccd991ba8e298c662a13f6a97c190822e7f2d4de83f16af5765f6c3d81`.
Use a fresh /out and sibling combined log per arm. The host reference
is the same-build original #96 N-Log control. Do not mount /feed.

```sh
python3 /tools/relink_nikon_preroll.py
# schedule=preroll_early (41.96); preroll (42.00) is the negative
python3 /tools/run_nikon_preroll.py capture "$build" /master /vendor /out/replay \
  --arm late --observer rec --tone nlog --schedule "$schedule" --end-at 48
"$py" scripts/check_nikon_preroll.py "$capture" "$ref" --model "$model"
# For the 42 s negatives add --audit-tail: prints evidence, still exits 1.
"$py" -m unittest discover -s tests -p test_nikon_preroll.py
```

<details>
<summary>Evidence graph · one recording guest</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-preroll",
  "label":"In-memory pre-roll across a real cache, snapshot and color transition",
  "anchor":"nikon-preroll",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_preroll.py","scripts/relink_nikon_preroll.py","scripts/run_nikon_preroll.py","scripts/check_nikon_w1_series.py","scripts/check_nikon_movie_bridge.py","scripts/check_nikon_live_color.py","scripts/check_nikon_native_avc.py","scripts/check_nikon_avc_inputs.py","scripts/check_nikon_rec.py","scripts/check_nikon_fidelity.py","scripts/run_nikon_ddc.py"],
  "conditions":"One record guest, in-process diagnostic pre-roll, HPD 22/36 s, REC 35/39 s. Same-cache commits and timed key presses. STOP 41.96 s on both builds plus C1.70 repeat. STOP 42 s publication negative on both builds.",
  "limits":"N-Log input was captured before disconnection. START only after Off. Not live or stock internal N-Log. Model 8-bit, explicit holds, partial CTTS; no hardware inference.",
  "nodes":[
    {"id":"claim.nikon-preroll-transition","label":"After HPD removal, the cache admits before the snapshot changes; last measured FHD N-Log job follows the snapshot. The first measured FHD Off job precedes accepted START.","builds":["C1.70","C1.62"],"evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-preroll-closed","label":"A single guest at STOP 41.96 s publishes all 60 diagnostic in-memory pre-roll frames and each decodes exactly to its proved N-Log W1.","builds":["C1.70","C1.62"],"evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-preroll-tail","label":"At STOP 42 s the closed file contains every IDR emitted before AVC reset.","builds":["C1.70","C1.62"],"evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"question.nikon-preroll-tail","label":"What bounds publication of the final post-STOP bank between VCL emission and mdat?","builds":["C1.70","C1.62"],"evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.nikon-preroll-transition","depends_on","claim.nikon-movie-refresh"],
    ["claim.nikon-preroll-closed","depends_on","claim.nikon-preroll-transition"],
    ["claim.nikon-preroll-closed","depends_on","claim.nikon-native-avc-payload"],
    ["claim.nikon-preroll-tail","depends_on","claim.nikon-preroll-transition"],
    ["question.nikon-preroll-tail","depends_on","claim.nikon-preroll-tail"]
  ]
}
```
</details>
