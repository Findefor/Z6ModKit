# What survives the boundary?

15 December 2026 · Z6 II C1.70 primary · C1.62 confirmations only · L0–L1.
[Decision](STATUS.md) · [Stage 3 observations and controls](../experiments/safety-frame-chain.md)
· [Nikon sources, service limits and model distinctions](RECOVERY.md).

**NO-GO.** A runnable task, a completed graph, a readable file and an
operable camera are four different observations. None proves restoration of
the original body. There is no physical reset or recovery result in this study.

## State lifetime, by model

**G** = original EG code in a scheduled partial guest, **H** = synthetic
host policy, **F** = separate file/writer replay. *Unknown* means the
corresponding transition was not executed, **not** that state was lost.
G and F are not one recording. Unless qualified, G is common to the tested
C1.70 and C1.62 controls. H has no firmware version. A fresh G means a new
fixture from initial conditions, not execution through camera boot. A
full volatile H replacement keeps the last committed bytes by construction.

| State | Ordinary completion / next operation | Timeout / interruption | STOP → START | Partial restart | Fresh model |
| --- | --- | --- | --- | --- | --- |
| FIFO, graph and worker queues | G: head checked per frame; terminal removes graph membership 4→0. At F22 the next graph F23 is active but its source is not released. | G: timeout can end the wait without draining a peer; terminal can still run with skip. No hidden restart of the three parked START workers. | Separate [movie STOP](../experiments/avc-stop-pending.md#avc-w8-lifetime): both W8 lists consumed but 120 graphs remain; 119 lane-0 packets still behind the first. Second complete clip **BLOCKED**. | G unknown. H: clearing only the inbox leaves peer/link deliveries possible. | G builds queues anew; H with all three locations purged has no old delivery. Not a shutdown trace. |
| Counters and epochs | G: shared +AC suppresses the first report; +90 and the lane bit can differ. At arg+64 > 5 the word is decremented, not zeroed. [4.2 has a separate +8C threshold](../experiments/safety-frame-chain.md#safety-lane4-word). H: epoch increments on START, sequence per request. | G: 0→FFFFFFFF at F17 persists through F22 with resumed one-for-one service. Signed comparison still waits. H timeout clears request, not epoch or tick. | H: next token (2,1) rejects (1,1); after timeout and reinit (3,1) has deadline 10, not 5. G retention across STOP unknown. | H: replacing Session alone resets counters; old (1,1) can match again. No EG partial-reset analogue measured. | Recreated H also starts at (1,1); only clearing **all** old work removes this alias here. |
| Completion flags | G: lane consumes bit 01000000. A later SET can remain for the following wait. 4.2 and 0.2 use other masks. | G: expiry wins even if a later service leaves the same flags as success. A still-raised old level can outlive six timeouts (C1.70). | No G evidence that STOP drains these sources or clears the device cause. | Clearing a local wait is not evidence that the sender stopped; actual reset routing unknown. | Initial flag groups in each G run; no intervening OFF or proof of quiescence. |
| Frame references and descriptors | G: non-skip terminal retains +94/+A8/+AC. Distinct W8 objects share two alternating spans; RAW and companion addresses repeat every four. | G: skip terminal clears those three pointers here; +68 and +130 stay. Not proof of freeing every allocation. | F/G [lifetime](../experiments/avc-stop-pending.md#avc-w8-lifetime): 120 objects and records live at STOP, even after refused START. | Reuse after restarting a producer or consumer alone unknown. | Fresh allocations in a new guest cannot show prior disposal. |
| Ownership / last reader | G: owner +0C loses mask 2, 3→1 or 7→5. This is not the arg membership field. | Same transition on skip. A signalled turn can have **zero** modeled W8 reads and zero output writes. | [Separate terminal controls](../experiments/avc-stop-pending.md#avc-w8-lifetime): owner 2 can release; 3 retains. Neither establishes physical last use. | No guest proof of retiring retained DMA, cached surfaces or consumers. | Recreating memory destroys the old observer's view; it is not an ownership handshake. |
| Outstanding command / reply | G: E3 transport ACK and E4 reply are distinct. Accepted E4 causes a status store into the reused request; not proof of processing. | G: ACK without reply gives builder 0. Holding E4 beyond F12–15 can satisfy F16. A single level is not a reply log. | No G cross-clip E4 result. H: STOP with outstanding work is rejected. | H: 12 stale commits in 96 constructed orders; preserving epoch or purging all prevents this specific old reply. A matching token cannot validate old payload. | H: no old or fresh reply → timeout, not success. G uses a new peer, not the old mailbox. |
| Current clip, stage, durable bytes | F: independently require bytes, tables, demux, timing and content. H: publish consumes stage, prior artifact replaced only on verified STOP. | F: interrupted media or missing header can survive apparent close. H: graceful fault clears stage; abrupt halt can leave an orphan. | H clean second take works. Separate G/F repeat upper START refuses zero snapshot+18C before OPEN; no new clip inferred. | H: replacing Session while retaining an orphan yields READBACK_MISMATCH even with no old replies. Prior commit survives. No actual card crash model. | H volatile replacement discards orphan **by assumption**. Reopening durable data does not fix a torn write. A new guest/file is not repair. |

Evidence and falsifiers: [IIP and downstream](../experiments/safety-frame-chain.md#safety-image-chain),
[counter fork](../experiments/safety-frame-chain.md#safety-counter-fork),
[IPCU](../experiments/safety-frame-chain.md#safety-reply-chain),
[restart controls](../experiments/safety-frame-chain.md#safety-host-lifetime),
[96 orders and 64 storage outcomes](../experiments/safety-recovery-validation.md#safety-restart),
[short writes](../experiments/hardware-safety-recovery.md#safety-movie-result),
[AV witnesses](../experiments/safety-frame-chain.md#safety-av-sequence).
On a **physical** Z6 II the survival, clearing and independent reinitialization
of all these internal fields, queues, pending DMA and cache contents remain
**UNVERIFIED**. No assertion here requires that the body has the host objects.

## Independence and loss of power

* Separate guest messages and distinct timeout paths are evidence of
  **logical** separation, not separate supplies, clocks, resets or recovery
  entry. The IPCU model signals; it does not run Core B. The [master/EX
  investigation](../RESEARCH.md#ex-receiver) shows changed shadow bytes can
  outlive a missing reply. Re-entering the same cleanup is not independent
  verification. This earlier EX evidence is C1.70 only.
* Normal switch OFF is a software/power-management event. Loss of one input
  is not absence of all power. Nikon documents [a separate clock supply](https://onlinemanual.nikonimglib.com/z7II_z6II/en/03_first_step_06.html)
  and [external power in some OFF states](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_33.html).
  Even a genuine loss of sustaining power on one rail establishes neither
  reset of another domain nor erasure or repair of persistent bytes. See
  [reset scopes and unidentified SPI2 target](../RESEARCH.md#what-power-removal-does-and-does-not-establish).
  There is no evidence for a sufficient dwell time, common POR or safe
  interruption. Do not induce a power fault.
* [Settings and per-body data](RECOVERY.md#individual-data-and-what-a-future-recovery-assessment-needs):
  owner settings, pairings, identifiers and lens adjustments differ from
  candidate sensor, image and stabilization calibration. A [same-model menu
  export](https://onlinemanual.nikonimglib.com/z7II_z6II/en/09_menu_guide_06_36.html)
  has omissions; a masked or cached read is not an inventory. Original
  package bytes, a reported pair of NOR images or a restored version string
  do not prove coverage, unit binding, integrity, calibration or restorability.

## Failure class → minimum recovery evidence

For every row require an attributable starting state (model, build, affected
components and power scope), demonstrated fault, matched control, independent
after-state, repeated operation and retained failure cases. These are criteria
for reviewing evidence, **not** a proposed hardware fault procedure.

| Fault and strongest evidence now | What must be demonstrated to claim recovery | What would disqualify it / decision |
| --- | --- | --- |
| Old image signal, buffer reuse or graph stall — G counterexamples | Trace origin through a distinct payload, owner retirement, next request and independently measured content; account for pending work at all boundaries. | Completion alone, old marker/body, nonzero residual or ambiguous ownership: freshness **FAIL** as a general guarantee; target recovery unknown. |
| Peer expiry, partial reset or hang — G/H | Identify surviving components, distinguish timeout from cancellation, account for outstanding replies and show fresh work on both sides after restart. | UI returns but old work is accepted, operation remains blocked or a store is mistaken for execution: **UNVERIFIED** on body. |
| Interrupted recording, write error or absent media — F/H | Check prior closed assets and current clip separately. Require extent/table consistency, demux and decode, sequence, last image, A/V witness, and an independent later take. | Truncation, lost timeline, colliding timestamps, stale pixels or shifted audio fail file recovery. A newly writable card does not recover the old file. |
| Lost user settings or altered authorization — Nikon documentation and individual report | Itemized before/after comparison including export exclusions, user data and independently observable feature state. | Defaults instead of prior values, masked difference, missing identifiers: complete restore **BLOCKED**. |
| Torn configuration, collateral changes, calibration/actuator fault — H and prior static evidence | Authoritative per-unit coverage and independent durable readback or qualified service calibration with matched image, focus and VR checks. Keep functional recalibration distinct from original bytes. | Unknown cells or board substitution leave original-state restoration **UNVERIFIED**. Escalate suspected damage for authorized diagnosis. |
| Interrupted update, normal startup unavailable or failed recovery — no verified Z6 II path | Demonstrate an entry independent of the affected image, ordinary menu and experimental data; show repeatable return to known stock functions, retained unit data and the failure limits of recovery itself. | [Normal Nikon C1.70 updater](https://downloadcenter.nikonimglib.com/en/download/fw/560.html), a stock file, a restart claim or a different body is insufficient. **NO-GO**; [missing evidence](Z6II_EXTERNAL_VALIDATION.md#evidence-required-before-reconsidering-no-go). |

[Documented troubleshooting and service boundary](RECOVERY.md#hang-service-escalation-and-transfer-limits)
is narrower than emergency recovery. Settings reset, stock software, restored
operation and complete original state must be signed off separately. The next
high-value L0 input is an independently verifiable **Z6 II C1.70** failure
record with the failed path unavailable, domain-by-domain reset evidence and
a comparable per-body after-state. No such input was found in the stage 3 delta.
