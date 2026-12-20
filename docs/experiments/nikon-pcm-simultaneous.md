# PCM tail with simultaneous lever and HPD and earlier STOP

<a id="nikon-pcm-simultaneous"></a>
## Question and prediction

Keep lever and HPD at 22 s and the first REC key at 35 s; move only
the second REC key from 38 to 37.8 s. Does the earlier STOP align the
file clocks as it did in the separate lever-at-20 s control, or does
it still leave a partial 15-picture group?

Source for the PCM prediction: #69, `5939e9926f4431d51efbfa3f092557a3a415d66b`,
`docs/experiments/nikon-pcm-origin.md`, `scripts/check_nikon_pcm_origin.py`
(`verify_ledger` and bounded stock-code controls). That series observes
the PCM writer truncate the picture-derived frame target, then clear the
low five bits of the remaining **byte count** only if the offer exceeds
the budget. Its 30p C1.62 `stop_33` guest independently produced 72 coded
pictures, with 96,096 audio frames already submitted, target 115,315,
and 96,096 bytes offered → 76,864 bytes submitted. C1.70's separate
84-picture guest had 120,120 already submitted, target 134,534, and
96,096 offered → 57,632 submitted. At master load base `0x10020000`,
the clipping instructions are at runtime `0x104a7a1c` (C1.70) and
`0x104a6b4c` (C1.62); subtract the base for master offsets.

For these FHD30 (`30000/1001`) stereo PCM16 files, predict the
full chunks at 24,024 frames each and conditionally predict the partial
tail assuming a full-group offer. At 72 coded pictures the remaining
76,876-byte budget would clip to 76,864 bytes (19,216 frames);
at 78, 19,216 bytes to 19,200 bytes (4,800 frames). At 75, five
complete groups require no partial tail. In contrast, 1,600 frames
per remaining picture predicts 19,200 frames at 72 and cannot account
for an observed 19,216 there. The 78-picture file alone cannot
distinguish these predictions.

<a id="nikon-pcm-simultaneous-result"></a>
## Observed differential

**Emulated:** two new independent cold guests (one per build), compared
against the corresponding two existing [late REC](nikon-late-rec.md#nikon-late-simultaneous)
controls per build. FHD30 Off, 10-bit request, 48 s, synthetic XQD, sink
and scene, marked model output with the late REC state observer. Same
QEMU pin and observation ELF as late REC, matched initial input hashes,
settings and observer within each build. Checked original stock START
and STOP, wide descriptor-bound disjoint Y/C row stores, paired
STANDARD returns, final exported MOV against both backing FAT copies,
native MOV/AVC structure and both FFmpeg edit-list paths. No new ROM
trace or QEMU run in the recheck.

| Schedule (lever / HPD; REC keys, s) | Active W8 jobs / stores at 3024 | Coded / presented | PCM frames / final partial chunk | Strict clock (frames) |
| --- | ---: | ---: | ---: | --- |
| 22 / 22; 35 / 37.8 | 74 / 148 | 72 / 71 | 115,312 / 19,216 | FAIL (−16/5) |
| 22 / 22; 35 / 38 | 80 / 160 | 78 / 77 | 124,920 / 4,800 | FAIL (−24/5) |
| 20 / 22; 35 / 37.8 | 74 / 148 | 75 / 74 | 120,120 / none | PASS (0) |

Same counts on both builds. Same-lever START and prior resolved edges
are identical within each build after the STOP-only edit. On C1.70
START is 35.328133040 s and STOP shifts from 38.000970280 to
37.800570280 s; on C1.62 START is 35.327530384 s and STOP shifts
from 38.000814048 to 37.800587720 s. The two simultaneous C1.62
guests log 74 and 80 non-end syncs respectively, two more than their
published coded counts. C1.70 shows 72 and 78. The lever-20 control
has 75 non-end syncs on both. Use the MOV sample table, not sync,
presented or elapsed-time counts, for the file-level comparison; the
unmatched syncs are not identified here.

| Build | Log SHA-256 prefixes: 22/37.8, 22/38, 20/37.8 |
| --- | --- |
| C1.70 | `a87c50616390`, `abcb0e1a323e`, `bae6bd351073` |
| C1.62 | `93dccffa0e9e`, `173df3a1007d`, `4355c554e26e` |

Recheck run **PASS** for each build. The hypothesis that 37.8 s
restores exact PCM also when lever=HPD=22 s is **refuted**. **Inferred**:
all three tables agree with #69's conditional prediction; the offer,
compare and submission PCs were **not** observed in these guests.
Matching a file count does not establish that the mask was reached in
this capture, the ownership or freshness of PCM, or a hardware clock
or recording format. Exact duration at 75 is not proof of correct
timing at other schedules. Next: if needed, instrument the PCM offer and
submission in this exact simultaneous state, with a same-schedule
observer control; keep independent traces separate.

## Recheck privately

Use the [late REC recipe](nikon-late-rec.md#reproduce-privately).
The only new launch schedule is `simultaneous_short`; use the
existing `simultaneous` and `late_short` archives for the two controls.
The host checker needs the six capture directories with their sibling
logs and the matching local masters. It does not launch a guest.

```sh
"$py" -B scripts/check_nikon_pcm_simultaneous.py --master "$master" \
  --simultaneous-short "$new/stop$n" \
  --simultaneous "$previous/simul$n" --late-short "$previous/short$n"
"$py" -B -m unittest discover -s tests -p test_nikon_pcm_simultaneous.py
```

Set `n=170` and `n=162` separately. Host controls reject 1,600 frames
per remainder, substituting the sync count for coded pictures, reuse
of a log, an unclosed guest, and a different START path. Incomplete
and interrupted inputs do not emit PASS or partial JSON. Keep raw
traces, masters, ROMs, card images and media local.

<!-- research-graph -->
```json
{
  "id":"exp.nikon-pcm-simultaneous",
  "label":"Earlier STOP with simultaneous lever and HPD: closed MOV PCM differential",
  "anchor":"nikon-pcm-simultaneous",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_pcm_simultaneous.py","scripts/check_nikon_late_rec.py","scripts/run_nikon_ddc.py"],
  "conditions":"Matched independent 48 s cold FHD30 Off guests, 10-bit request, synthetic sink and XQD; compare simultaneous lever/HPD at 22 s and keys 35/37.8 against 35/38 and against lever 20 with keys 35/37.8.",
  "limits":"MOV and FAT witness plus independent stock-rule prediction; no same-guest PCM submission trace, physical microphone, or hardware clock proof.",
  "nodes":[
    {"id":"claim.nikon-pcm-simultaneous-exact","label":"A 37.8 s STOP restores exact PCM duration with simultaneous lever and HPD at 22 s.","anchor":"nikon-pcm-simultaneous-result","hypothesis":"refuted","evidence":["emulated"]},
    {"id":"claim.nikon-pcm-simultaneous-tail","label":"The closed simultaneous 72- and 78-coded MOV PCM tables match the conditional stock byte-mask prediction, not unconditional 1600 per tail picture.","anchor":"nikon-pcm-simultaneous-result","hypothesis":"supported","evidence":["emulated","inferred"]}
  ],
  "edges":[
    ["exp.nikon-pcm-simultaneous","depends_on","claim.nikon-late-simultaneous"],
    ["claim.nikon-pcm-simultaneous-tail","limited_by","condition.nikon-late-rec"]
  ]
}
```
