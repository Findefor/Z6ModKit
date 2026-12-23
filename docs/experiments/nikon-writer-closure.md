<a id="nikon-writer-closure"></a>
# Native writer closure and live recording clocks

## Discriminating the fifth operation

The [native staging capture](nikon-preroll-tail.md#nikon-preroll-native-staging)
identifies a fifth accepted writer packet of three AUs with no FS sample
request. Success at insert and status clear are not a witness of a
worker reading, removing or delivering it. The next contrast:

- If packet 5 stayed pending at closure, the same writer-ring slot and exact
  AU span table would remain live at the `fs_close` entry.
- If the recording writer selected and then rejected it, a same-item peek
  or route decision would precede removal.
- If closure drains the pending work without formatting it for FS, the
  same packet would return from the native ring-pop helper on a **different
  caller/lane** from the four published predecessor groups. Its slot
  would be absent after the pop and before `fs_close`.

The [observer](../../scripts/run_nikon_writer_closure.py) reads the original
worker's packet on insert, the occupied ring slots after success, all
three writer peek returns, the matched formatting site, the returned
packet and caller on the **specific writer** pop wrapper, and the ring
at `fs_close`. It does not change guest memory or return values.
The [checker](../../scripts/check_nikon_writer_closure.py) matches the
entire address/length table to the existing native callback, staged
bytes, bank readback and file ledger. It verifies the native Thumb
lane/call instructions at the two observed callers. A preliminary
C1.70 global pop probe also removed the same tail but perturbed preview
timing and some VCLs; that run is not used as a matched media control.

| Item | C1.70 | C1.62 |
| --- | --- | --- |
| Writer ring | `0xc1f59880` | `0xc1f56e00` |
| Pop return observation (Thumb PC) | `0x104a7638` | `0x104a6768` |
| Published lane 2 pop call | `0x104a851a` | `0x104a764a` |
| Close flush lane 0 pop call | `0x104a7664` | `0x104a6794` |

The ordinary writer first peeks the packet, formats it and requests FS;
the later release takes lane 2. The closure flush loops over lanes 2,
0 and 1 without going through the video formatter or issuing a video
sample request. The fifth packet's stored sequence and sample count
separate it from the four older packets eligible for service.

## Measurement

**C1.70 and C1.62 measurement and host PASS; publication remains FAIL
(60/63).** Both current fixtures record two paused QMP barriers and
both actual processes exit 0.
The narrow observer preserves all 63 selected source and VCL identities,
matched DMA/terminal bytes and the byte-identical 60-sample control MOV.
Four groups (sequence 1/3/5/7, each 15 pictures) traverse peek, ordinary
type selection, format and FS before being released through lane 2.
Sequence 9 (pictures 61–63) is accepted in slot 4; no successful writer
peek, ordinary type/format or FS request has its span table. The closure
flush pops that exact table through **lane 0**, with successful result,
and the ring is empty at native FS close. The tested loss is not a
failed insert, a packet left pending after close, failure of the
pre-roll staging threshold, or a request rejected by FS.

| Build | Final enqueue (virtual s) | Final packet pop (virtual s) | FS close (virtual s) | Host |
| --- | ---: | ---: | ---: | --- |
| C1.70 | 42.383503160 | 45.392612128 | 45.396775040 | PASS |
| C1.62 | 42.383679560 | 45.394099760 | 45.398573744 | PASS |

Reconstruct the resident slot → full packet map after each enqueue
and every pop (including empty attempts), through close. An acceptance
mutation removing slot 4 from the sequence 7 pop snapshot used to pass
despite its reappearance at pop 9. It now fails on both builds. In the
originals slot 4 survives the sequence 7 release; on C1.70 it also
survives the sequence 5 release, whereas on C1.62 it enters later.

The delayed pop is an observation, not an identified timeout. It occurs
after both earlier pending groups have issued their FS requests. Current
combined log SHA-256s:
C1.70 `7ced1452e03096964d060e37a12788e2a0681647e6c698bdaff3dc20f84b9626`;
C1.62 `d9140b42e056d238f2265230d052dc0ed415dd844f5164782ced9d781b0fed27`.

## START, STOP and the timeline readers see

Read back 13 archived **live** MOVs, joined to their own
[verified trace reports](nikon-live-verifier-gates.md). This is separate
from the pre-roll STOP 42 s comparison, whose source pictures were saved
before START. Timing below is **model virtual time**, acceptance is
Nikon's START notification and STOP is the native finish notification.

| Build | Acceptance → first selected RAW | Acceptance → first sync | Active FE before selection, not selected | Selected RAW after STOP | Syncs after STOP | Final sync after STOP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| C1.70 | 348.909–351.911 ms | 380.868–384.873 ms | 10 | 8–9 | 9–10 | 296.283–310.172 ms |
| C1.62 | 381.195–385.014 ms | 381.457–385.795 ms | 11 | 9–10 | 9–10 | 296.525–310.459 ms |

The timing reader is for these Live27 reports, not the later active
route. A matching log and MOV hash alone did not bind edited report
fields. Swapping the build or host, moving acceptance by 100 ms,
duplicating RAW time, shifting sync by 1 ns or dropping unselected
ticks now fails on both short runs. Check original process status,
stop-site timestamps, TP RAW/sync, LV takes and coverage for every
clip separately; retain the full upstream pixel proof as a prerequisite.

The ranges include both cycles of each restart, 8-bit and modeled
10-bit controls, and the extended clip. A selected RAW's age at encoder
sync is not first-frame latency. STOP does not flush the model
synchronously; neither a later RAW generation nor a later callback is
automatically a file sample.

All 13 have a video edit beginning at media tick **1,001** with the
original coded duration as edit length, unit rate and 30,000-Hz
timescale. With edits applied, FFprobe exposes one fewer picture
(29/59/299/359) than independently decoded without edits
(30/60/300/360). The **first third** of each track has stored zero
composition offsets; the other two thirds have no stored offset, not
implicit verified zero. The apparent linear PTS suffix is a reader
interpretation, not recovered native timing. PCM has no edit; every
byte of the 48 kHz, stereo 16-bit PCM payload is zero in all 13 files.
PCM length equals the coded video duration exactly. The Bayer scene
fixture has no audio marker to align; **source-scene A/V sync BLOCKED**.
A silent, exact-duration track is not proof of when any source event
occurred, nor of publishing every emitted AU.

## Reproduce privately

Use the [readback fixture and separate same-build compressed
reference](nikon-preroll-tail.md#nikon-preroll-drain), pinned
QEMU 9.1.0 ARM64/Linux ELF
`26553154c74465f8550f25c5d5c53252feff9ba531258799e4d7375b961659ef`,
network disabled, immutable masters and fresh private outputs.
Replace the launcher with `run_nikon_writer_closure.py`, use the
`preroll` schedule at 42 s with `--end-at 48`. The launcher enables
`LAB_QMP_BARRIER=1`. Native ARM/Thumb master base is `0x10020000`;
listed instruction addresses are runtime PCs. Host checker: macOS arm64,
Python 3.9.6, FFmpeg 6.0 and the pinned repository packages. The checker verifies each
master's identity at that load base and keeps the narrower host, video and
publication results separate.

```sh
"$py" scripts/check_nikon_writer_closure.py queue "$drain" "$writer" "$reference_movie"
"$py" scripts/check_nikon_writer_closure.py timing "$live_capture" "$live_report"
"$py" -m unittest discover -s tests -p test_nikon_writer_closure.py
```

The queue verifier exits 1 after the expected publication FAIL and
exits 2 for a missing/mismatched witness. Regression controls reject a
borrowed or altered pop payload, correct payload attributed to the
wrong caller, a slot still present after a claimed pop, a missing pop,
an alternate route and an extra FS request. The refactored staging
verifier produces byte-identical reports for both original staging
guests. Time replay reads the logs
and original MOVs; the separate live report comes from the same
verified capture. No hardware run or modification. The next unresolved
control is why the eligible recording-writer service did not select the
fifth bundle before the close flush.

<details>
<summary>Evidence graph · writer close disposition</summary>

<!-- research-graph -->
```json
{
  "id": "exp.nikon-writer-closure",
  "label": "Writer ring ordinary file service versus close flush",
  "anchor": "nikon-writer-closure",
  "runs": {"C1.70": {"module": "eg1850_mas_01700", "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4", "status": "PASS"}, "C1.62": {"module": "eg1850_mas_0162a", "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b", "status": "PASS"}},
  "scripts": ["scripts/check_nikon_live.py", "scripts/run_nikon_writer_closure.py", "scripts/check_nikon_writer_closure.py", "scripts/run_nikon_drain_stage.py", "scripts/check_nikon_drain_stage.py"],
  "conditions": "Read-only writer queue observation after the late pre-roll STOP at 42 s, with same-build readback, native-stage and closed-file controls. Separate historical live time and PCM audit.",
  "limits": "Model only. Regular output and close removal are distinct. Source-scene sync and upstream service eligibility are separate open questions.",
  "nodes": [
    {"id": "claim.nikon-writer-tail-close-flush", "label": "The unsubmitted fifth packet is removed by lane 0 close cleanup rather than lane 2 ordinary file service.", "builds": ["C1.70", "C1.62"], "evidence": ["static", "emulated"], "hypothesis": "supported"},
    {"id": "claim.nikon-live-silent-capture", "builds": ["C1.70", "C1.62"], "label": "The audited 13 live PCM tracks are entirely zero despite exact coded duration; their contents cannot align source scene events.", "evidence": ["emulated"], "hypothesis": "supported"},
    {"id": "question.nikon-writer-tail-ready", "builds": ["C1.70", "C1.62"], "label": "Which native state and scheduler conditions prevent regular file service of the fifth packet before close cleanup?", "evidence": ["unverified"], "hypothesis": "open"}
  ],
  "edges": [
    ["exp.nikon-writer-closure", "depends_on", "claim.nikon-preroll-native-stage-enqueue"],
    ["claim.nikon-writer-tail-close-flush", "supports", "question.nikon-preroll-file-dequeue"],
    ["question.nikon-writer-tail-ready", "depends_on", "claim.nikon-writer-tail-close-flush"],
    ["claim.nikon-live-silent-capture", "depends_on", "claim.nikon-live-verifier-clock"]
  ]
}
```
</details>
