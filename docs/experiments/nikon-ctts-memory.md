<a id="nikon-ctts-memory"></a>
# Who writes the CTTS seed before attachment?

**C1.70 PASS, C1.62 PASS** for the measured cold lever-20 guests and
the separate lower OPEN controls. Static + emulated; master load base
10020000. [Earlier counter audit](nikon-ctts-origin.md) remains the
source for the three full operation traces and the one sparse run.
Hardware NO-GO. No change to a transfer, counter, frame, or W1 choice.

## Allocation, first change and source

Predict zero throughout for an eight-byte repeated zero pattern;
a linear copy instead needs a successful **per-slice** source read.
Fresh processes, not reset of a running machine: the pinned
[board reset](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/z6ii.c#L69-L74)
does not recreate RAM. Defaults and record are separate; use record
only. #83 alone has no earlier CTTS writer trace. The original CT
observer first sees FF at attachment, not its origin.

1. Initial master-RAM words at context, first and second counts and
   end are zero. CPU1 registers workspaces 0..4 at 10492868 / 10491998
   (C1.70 / C1.62). Only index 3 intersects the window: FE125000,
   length ADF800; context FE125800. At all five calls, all 432 bytes
   are zero. This is one registration generation in the process,
   not an inferred previous allocator ID.
2. At 105507F8 / 1054CC34, LR 10623E6D / 106242FD, CPU1 passes
   value zero, context and length ADF000. At 103A607A / 103A534E
   the Thumb code prepares eight bytes in a per-channel scratch area.
   At 103A60A8 / 103A537C after the call, R4=04008FE8,
   R5=1, R7=0; the first 16 bytes of expeed6.sram04 there are zero.
3. Channel 1, GO 11109003. The observed upstream
   [xdmac_write](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_xdmac.c#L124-L135)
   performs one **linear** read then write. At +2A0CA8 it reads
   [042A9C90,042A9E40), not the seed. This is the master
   expeed6.mas.as fallback
   [periph04](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6.c#L450),
   base 04040000. Each of the 54 successive eight-byte steps
   returned MEMTX_OK and eight FF bytes. Do not assume a constant
   for every access to this model. Whole-read status **4** is real:
   1024 failed four-byte reads in [04251000,04252000), the XDMAC's
   own register range, **outside** this slice. The observer never
   substitutes a sentinel for a failed read.
4. Immediately before the write: destination 432 zero bytes, first
   eight source bytes zero. Write status 0; all 432 bytes match the
   FF source, as do the adjacent bytes on either side. CPU exit sees
   FF, no later measured change before attachment. No overlapping
   IDMAC fill or HDMAC copy, second flat-view writer or earlier FF
   transition was observed. CPU exits are samples: same-value writes
   or transient changes between probes are not excluded.
5. The table [FE3C64A8,FE3C6658) and the sampled context header
   translate VA=PA to expeed6.ram (80100000; offsets 7E2C64A8
   and 7E025800). CPU1 index 1, cpu-secure-memory-1, not the slave.
   Each map needs a contiguous RAM span, successful physical and
   [virtual debug reads](https://github.com/qemu/qemu/blob/v9.1.0/system/physmem.c#L3538-L3569)
   and byte equality. Neighbor words are direct observations in the
   same physical bank, not separate VA translations. FF through site
   80; first offset already written at 82; first counter wraps to
   zero by 84. Check byte populations and three sentinel words on
   all 136 update/header maps, all 245 CT observations and serialized
   MOV independently. This is a 54-pair window, not a capacity claim.

| Record process | Registration 3 | DMA / first exit FF | Attach | First 82 / 84 | Header | #83 projected lines |
|---|---:|---|---:|---:|---:|---:|
| C1.70 | 1149459 | 1150321 / 1150322 | 1155699 | 1210414 | 1317652 | 38567 |
| C1.62 | 1150415 | 1151251 / 1151252 | 1156631 | 1211368 | 1318628 | 34347 |

Numbers are local counts of completed cpu_exec slices, not time.
The two runs respectively logged 51 / 52 changes to the observed
window (including the fill), seven context/marker changes each.
After attach, CPU exits can coalesce updates; check the ordered
subsequence of reachable populations and marker transitions, not a
one-to-one mapping between a change and a guest store.
Both original-lever controls and final observed processes preserve
each build's projection, manifest apart from observer, and byte-exact
81-sample MOV: 54 rows, 27 assigned. Do not join CPU slices across
runs. A preliminary C1.70 sweep with a wrong direct RAM offset
(7D instead of 7E high byte) was discarded. A second localized the
writer; only the final observer measures seed and per-read status.

## Lower OPEN and limits

The lower bridge separately maps fresh memory at 93001000 (ADF000),
registers index 3 at 93000000, then DiskTasks._dma_fill explicitly
calls Uc.mem_write with zero over 93000800..93ADF7FF. Both fresh
mapping **and** explicit overwrite supply zero. Address 932A14A8
is again at +2A0CA8. First guest stores after attach are offset 3003
then count 1 (1035D230 / 1035C2D8); 25 guest writes per run, 15/15
assigned. No cold memory-bank inference from flat Unicorn memory.

Repeated-seed prediction refuted in this QEMU only. No fix applied.
Lever 22 is not covered by this writer observer: C1.70 full tap FAIL
81 vs 78 remains excluded; 13 snapshots are not 52 fully traced rows.
Of 212 late rows only 160 have the prior paired operation trace; the
212 unassigned samples are a different count. Is the copy replicated
on lever 22 without perturbing scheduling? Hardware behavior unknown.

## Reproduce

Use the [origin build recipe](nikon-ctts-origin.md), scope memory,
on #83 with its pinned relinker and a fresh output directory; pinned
ELF reproduced twice. Keep original #83, a fresh #83 without extra
observers, and a fresh memory guest, each bars 1, after_wide, 48 s.
The memory patch observes existing copies, not a new DMA model.

    python3 scripts/check_nikon_ctts_memory.py C1.70 --cold "$TAP20" "$FRESH" "$MEMORY"
    python3 scripts/check_nikon_ctts_memory.py C1.70 --master "$MASTER170"
    python3 -m unittest discover -s tests -p 'test_nikon_ctts*.py'

Repeat with C1.62 inputs. Negative controls: wrong bank or translation,
failed/duplicated/skipped slice, changed fault range, wrong data and
self-comparison. No firmware or private traces in the public tests.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-ctts-memory",
  "label": "Who writes the CTTS seed before attachment?",
  "anchor": "nikon-ctts-memory",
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
    "scripts/check_nikon_ctts_memory.py",
    "scripts/check_nikon_ctts_origin.py",
    "scripts/relink_nikon_ctts.py",
    "scripts/movie_file_backend.py"
  ],
  "conditions": "Two fresh lever-20 guests per build (unmodified #83, then observed); separate lower OPEN replay.",
  "limits": "Only the modeled slice and one workspace epoch. No guarantee about same-value writes, lever 22, real DMA or presentation.",
  "nodes": [
    {
      "id": "claim.nikon-ctts-xdmac",
      "label": "Cold 20: the first measured FF transition is the modeled XDMAC copy from periph04. Read errors elsewhere do not explain this slice.",
      "hypothesis": "supported",
      "evidence": [
        "static",
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-ctts-fixed",
      "label": "The observed XDMAC repeats the eight zero bytes throughout the workspace.",
      "hypothesis": "refuted",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-ctts-bridge",
      "label": "The lower bridge writes zeros again after the zero-initialized mapping.",
      "hypothesis": "supported",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "question.nikon-ctts-fill22",
      "label": "Does the same transfer cover the counter window under simultaneous HPD without shifting the original schedule?",
      "hypothesis": "open",
      "evidence": [
        "unverified"
      ]
    }
  ],
  "edges": [
    [
      "exp.nikon-ctts-memory",
      "depends_on",
      "exp.nikon-ctts-origin"
    ],
    [
      "claim.nikon-ctts-xdmac",
      "depends_on",
      "claim.nikon-ctts-prior"
    ],
    [
      "claim.nikon-ctts-fixed",
      "depends_on",
      "exp.nikon-ctts-memory"
    ],
    [
      "claim.nikon-ctts-bridge",
      "depends_on",
      "exp.nikon-ctts-memory"
    ],
    [
      "question.nikon-ctts-fill22",
      "depends_on",
      "exp.nikon-ctts-memory"
    ]
  ]
}
```
