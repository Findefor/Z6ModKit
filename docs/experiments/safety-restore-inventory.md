# Recovery evidence: what is observable, what survives initialization?

15 December 2026 · Stage 5 · Nikon Z6 II C1.70 · L0–L1 only · base
`182d66f`. [Decision](../safety/STATUS.md) · [Stage 4 observer and
dependency model](../safety/RECOVERY_SCOPE.md). **Hardware NO-GO.**

<a id="inventory-question"></a>
## Question and predictions

Can the published EX region geometry or a freshly initialized working
copy establish an exact per-body backup? Three independent tests:

1. If totals measure coverage, every selection summing to the parent
   union or more should cover it. If child views cover all parent data,
   changing any one parent byte should change their combined output.
2. If scatter initialization reconstructs or clears the working bytes,
   different RAM prefills should converge. A write of the same value
   could look unchanged, so make just those pages read-only in a second
   guest. A nearby page known to be written must stop that guest.
3. If an exact read is sufficient, retained, incomplete and wrong-epoch
   observations should be as trustworthy as an independent comparison
   after a specified fault. Check this with synthetic data only.

## Inputs and method

[Provenance and extraction](../RESEARCH.md#inputs-provenance-and-reproducibility)
· [package manifest](../../work/analysis/modules.json) ·
[prior region evidence](../RESEARCH.md#ex-receiver) ·
[original numerical report](../../work/analysis/ex_service.json)
from `86b4ec0670811a9373b847dc0cbf946ab4b66583`, file SHA-256
`f1b89cf45cae6e6e1275a20f0d9e608f320f348626a43d69f684bd3fc7d392fb`.
Use **only** the report's geometry, identity and initial digest, not a
service interaction. Code pinned by the commit containing this card.
macOS arm64, Python 3.9.6, Unicorn 2.1.4, NumPy 2.0.2, Capstone 5.0.9.

| C1.70 input | Size / SHA-256 | Scope |
| --- | --- | --- |
| `Z6_2_0170.bin` | 49,002,888 / `5a9640b4c07abe1ecbf5a52655cbec6b893bba045bb2a1a1d21055b9f8f9d06d` | Published container provenance, not re-extracted here |
| `eg1850_mas_01700` | 38,750,138 / `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | L0 matched local master, package offset 581876, nominal base `0x10020000`; **hash only**, no EG execution |
| `ex1850_012000.bi` | 524,290 / `9c65cad554ed02f83d37fbc825a8eb9efe79e3f32f98894dd5dd73edee416983` | Local pair matched to same manifest, package offset 240, Thumb base `0x08000000`. Only seven EX scatter entries executed |

The graph records the C1.70 EG **pairing** check; it has no EX run type.
The EX and host outcomes below are explicitly separate, not an EG reset.
All EX addresses below are runtime hex, not package or module offsets.
No C1.62 EX transfer claimed or requested; the C1.62 confirmation is
[separate video evidence](safety-surface-lifetime.md).

[Runner](../../scripts/check_safety_restore_inventory.py) ·
[Public tests](../../tests/test_safety_restore_inventory.py).
With pinned dependencies, from the repository root:

```sh
python3 scripts/check_safety_restore_inventory.py
python3 -m unittest discover -s tests -p test_safety_restore_inventory.py
# Optional, exact local extracted pair only; both hashes checked before emulation
python3 scripts/check_safety_restore_inventory.py --master-170 "$master170" --ex-170 "$ex170"
```

SHA-256 of sorted, indented JSON stdout including trailing LF:
public `12412431bdb782517833139e9c97b4a7dd2ff7a080cb1e876e9422e0de143fed`;
paired `7d3fed210153b3c8ce5d1a0822b5a8388ce90f7c76fdf54be84646b2c9a044e1`.
No payloads, body data, credentials, or copies of a unit are used or emitted.

<a id="inventory-coverage"></a>
## Expected and observed: geometry and a blind observation

`static`, `inferred` · **PASS** for exhaustive fixture checks; **FAIL**
for summed length or the six refresh views as complete coverage.

Use the reported **post-binding** view relationships. For every working
offset require one unique corresponding source offset, including aliases.
Compare merged source intervals to an independent working-offset bitset.
No gap between source ranges is assumed to belong to the inventory.

| Parent ID | Working offset interval, decimal | Child IDs | Visible / distinct bytes |
| --- | --- | --- | ---: |
| 0 | [0,3628) | 1 | 3,608 / 3,628 |
| 2 | [3628,8168) | 3–6 | 4,520 / 4,540 |
| 7 | [8168,8192) | 8 | 4 / 24 |

* Nine entries sum to **16,324** but cover **8,192** unique offsets.
  Of all 512 subsets, 64 cover the union: exactly those containing
  0, 2 and 7. Of the 250 meeting the naive length threshold, **186**
  miss data. Omitting only ID 7 still reports 16,300 bytes, yet the
  last parent contributes only four visible bytes. These are counts,
  not failure probabilities.
* Invert bit 0 at each offset in turn, compare complete concatenated
  views, then undo the change. All **8,192** mutations change the parent
  observation; exactly **60** do not change the child observation.
  Per parent these are its first 16 and final four bytes. Adjacent
  omissions merge in the contiguous working coordinates, not necessarily
  in source space. Length-preserving shifts of either side of one
  mapping must fail the correspondence check.
* These are unobserved by **this projection**, not necessarily unreadable
  or important. No attribution as checksum, header, calibration or user
  setting. Even all three parents cover only a named table, not a body.

<a id="inventory-scatter"></a>
## Startup discriminator: table and payload have different lifetimes

`emulated` · C1.70 **PASS** for the paired control, **refuted** that
these scatter entries initialize the working span. Reproduce the seven
entries in [ExFirmware.initial_ram](../../scripts/ex_inspect.py) at
`080038CC..0800393C`, mapping only the read-only original EX image and
synthetic RAM. Start each trial with a new CPU, the same arguments,
stack and return sentinel as the helper, no patched functions. Stop
after each return, not after a full boot. The zero trial equals the
entire helper image, SHA-256
`9ce2057c6f44fd87c6b1aa6ee700ee4ebf209f8d121ae18d6fe0619015b0c497`.

| Window | Before | Observation after the seven entries |
| --- | --- | --- |
| Descriptor table `2000E79C`, 180 bytes | `00`, `A5` or `5A` throughout RAM | After entry 2 all nine IDs, lengths and eligibility flags agree with the prior report. Both pointer fields are still zero in every row. The later pointer setup is **not** executed. |
| Working span `[20038000,2003A000)` | Same three independent prefills | Every byte still equals its prefill after **each** entry. Protecting both pages from writes makes no difference to any return or the final full RAM in each pair. A zero-only replay would hide this distinction. |
| Adjacent `[2003A000,2003AC30)` | Nonzero controls | Entry 7 yields 3,120 zero bytes. Protecting its page stops entry 7; protecting the table page stops entry 2. These are expected emulator protection faults, not camera faults. |

**Instrumentation control.** An exploratory all-RAM Unicorn write hook
diverged in the first conditional Thumb copy loop (unmapped store);
even an empty callback reproduced the divergence. That run was discarded,
not counted as a firmware fault. The accepted test instead compares
unguarded execution with page protection, control faults and the original
helper, without a write hook. A guest store to the protected working span,
different final RAM within a pair, or a failed adjacent-page control
invalidates this conclusion.

This narrows only one early startup interval. No reset-vector sequence,
later initialization, retained power, NVM writeback, user state reload,
actual pre-reset RAM, independent controller boot or durable recovery
was observed. A prefill is a counterfactual, **not** proof that a
particular power event preserves RAM.

<a id="inventory-acceptance"></a>
## Which observations would support exact recovery?

`inferred` · Host-only. The target is a deterministic 8,192-byte
synthetic vector, not packaged defaults. The six-slice refresh is a
projection of known geometry, not an EX command. Compare first to a
same-specimen epoch-1 reference, then to separately labelled epoch-2
observations with MAIN unavailable. Use the Stage 4 dependency model.
Identity, epochs, independence, scope closure, availability and an
unchanged outside guard are **supplied premises**, not discoveries.

| Change to the complete control | Expected and observed result |
| --- | --- |
| All named prerequisites supplied | 1 fixture match, never a camera PASS. No writer is executed. |
| Child-only copy, disagreeing aliases, mixed specimen or epoch, hidden or visible medium change under an independent reader, changed neighbor, replay of the old readback | 8 failed checks. Exact duplicates add no coverage. Reject conflicting values in either order. |
| Shared supply lost or verifier needs failed MAIN | 2 blocked routes even if offered exact bytes. |
| Writer, inventory or guard unknown; partial post-read; two retained shadows | 6 unverified. A good shadow can hide a one-byte error at offset 0; a bad one can report a difference when the backing is exact. Starting with zeros also produces identical child-refreshed shadows for two different backings. |

These 17 controls distinguish rejection of an evidence record from
failure of a physical restoration. A mismatch in independently established
state refutes exact recovery; a difference seen only in retained RAM is
inconclusive. A working or recalibrated device need not have its original
state.

<a id="inventory-open"></a>
## What is still missing, and how to resolve it

`static` for cited documents as reviewed 15 December 2026;
`unverified` for device outcomes. No interaction with a camera.

| Question | Strongest available scope | Discriminating evidence still needed |
| --- | --- | --- |
| Does the stock export bind or include all personal adjustments? | [Nikon Save/Load](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_36.html) documents same-model portability, not body binding. Custom Picture Controls map to Auto; date/time and timecode origin are excluded. [Lens tuning](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_13.html) can include WIDE/TELE values and lens identifiers for up to 40 types. AF fine-tuning is not enumerated in the export table; this is **not** a byte-level absence finding. | L0: authorized redacted paired observations differing in one named setting and a separately verified load result; distinguish file changes from actual restored values. Never publish personal settings or lens IDs. |
| Is the inventory closed, including factory adjustments? | No table-to-calibration mapping or board-wide list. A package identity is not a specimen identity. [Nikon USA maintenance](https://www.nikonusa.com/content/factory-maintenance) describes calibration services, not exact preservation for this body. | L0: revision-matched authoritative inventory of stores, distinct instances, writers, aliases, excluded ranges and rationale. Cross-check an authorized independent before/after attestation with guards beyond each changed domain. A previously unnamed domain reopens the inventory. |
| Which reset actually removes stale views? | This EX interval leaves the supplied bytes alone. [Switch OFF, retained supplies and settings reset](../safety/RECOVERY_SCOPE.md#documented-facts-not-device-observations) answer different questions. | L1 next: identify the first **later** independently evidenced initialization of each region, with distinct synthetic pre-state and source, not a forced refresh. Board-level loss needs attributable rail/reset evidence and matched readback after the specified event. |
| Can recovery complete without the failed firmware? | [US self-service catalogue](https://ssr.downloadcenter.nikonimglib.com/en_US/) limits support to listed products. [Index](https://ssr.downloadcenter.nikonimglib.com/en_US/1/product_data.xml) at review: 7,978 bytes, SHA-256 `0865c1c7ee419a3fe862194a9553cb485558efa722d71710a2586791c3b56b93`. Of 49 product names normalized to uppercase alphanumerics, exact Z6II: 0, Z6III: 1. This is US public coverage only, not a negative finding about Nikon internal service or another region. | L0 can audit a pre-existing, independent C1.70 record: fault and failed dependency, entry, viable supply, restoration, separate verification after loss of volatile views, protected individual data and stock-function results. A model alone cannot supply such a record. |

The most valuable external input is a **redacted same-unit recovery
comparison with an authoritative scope**, not another boot count. Keep
the [admission decision](../safety/STATUS.md) at **NO-GO**.

<details>
<summary>Evidence graph — EG pair identity only; EX and synthetic outcomes scoped separately</summary>

<!-- research-graph -->
```json
{
  "id":"exp.safety-restore-inventory",
  "label":"Safety: C1.70 package pairing, EX scatter lifetime and synthetic recovery inventory",
  "anchor":"inventory-question",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}},
  "scripts":["scripts/check_safety_restore_inventory.py","scripts/ex_inspect.py","scripts/check_safety_recovery_scope.py","scripts/check_safety_restart.py"],
  "conditions":"EG hash pairs the C1.70 input only. Paired EX 01.20.00 executes seven scatter entries with three RAM prefills. Published geometry and synthetic snapshots separately.",
  "limits":"No EG execution, board reset, verified power domains, complete body inventory, physical recovery or identified calibration content.",
  "nodes":[
    {"id":"condition.safety-inventory-scope","label":"Only nine reported EX views. Pointer setup follows scatter. No claim that these views contain per-body calibration, exhaust storage, or identify a physical reset.","anchor":"inventory-open"},
    {"id":"claim.safety-inventory-length","label":"A total of 8192 bytes guarantees complete coverage of the reported EX union. 186 of 512 subsets meet or exceed that threshold but miss data; 60 bytes are invisible to the six child views.","anchor":"inventory-coverage","evidence":["static","inferred"],"hypothesis":"refuted"},
    {"id":"claim.safety-inventory-scatter","label":"In paired EX only, seven scatter entries establish the unbound descriptors but leave the 8192-byte working span at each supplied prefill, even with those two pages protected.","anchor":"inventory-scatter","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.safety-inventory-shadow","label":"A matching working view implies a matching medium. The synthetic projection can hide a one-byte backing change and also preserve a stale difference over correct backing.","anchor":"inventory-acceptance","evidence":["inferred"],"hypothesis":"refuted"},
    {"id":"question.safety-inventory-closure","label":"Which later initializer first establishes each view, and what independent same-body inventory and post-failure evidence close the remaining domains?","anchor":"inventory-open","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["claim.safety-inventory-length","limited_by","condition.safety-inventory-scope"],
    ["claim.safety-inventory-scatter","limited_by","condition.safety-inventory-scope"],
    ["claim.safety-inventory-shadow","depends_on","claim.safety-inventory-length"],
    ["claim.safety-inventory-shadow","limited_by","condition.safety-inventory-scope"],
    ["question.safety-inventory-closure","depends_on","claim.safety-inventory-shadow"],
    ["question.safety-inventory-closure","depends_on","claim.safety-inventory-scatter"],
    ["question.safety-inventory-closure","depends_on","question.safety-recovery-observer"],
    ["question.safety-inventory-closure","depends_on","question.safety-restart-scope"],
    ["question.safety-inventory-closure","limited_by","condition.safety-inventory-scope"]
  ]
}
```

</details>
