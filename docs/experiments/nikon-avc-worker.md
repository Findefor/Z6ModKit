<a id="nikon-avc-worker"></a>
# Stage 41 · Is one empty pop enough?

**Yes in the running, forced-refill path.** A single empty pop after
two successes is sufficient for state 7. Two SETs are not required.
The point of no return for further staging here is **service of the
error**, not an empty pop, a repeated address or the next picture.
Both stock masters: isolated replay **PASS**. Same-session recovery
by supplying more input in 7: **refuted** in this worker. No new
camera, cold REC, pixel, MOV or timing observation.

<a id="avc-miss"></a>
## One bank, three attempts, one event bit

**Static + emulated.** The [two signals in W](nikon-stream-boundary.md#stream-worker)
and [loss in full 162R](nikon-display-frames.md#display-log) motivate
a test, not a joined trace. If a counter needed two errors, the
middle case below would still stage result 16. Instead the original
worker and event services give these results on **each** build:

| Input W/R before ACK15 | Pop 19 / 20 / 21 | Bank handed off, by source | SET 200h | Next mask | After callback 16: state · W/R · staged |
|---|---|---|---:|---|---|
| 21/18 | yes / yes / yes | 21,19,20 | 0 | 40h | 4 · 16/16 · 1 |
| 20/18 | yes / yes / no | 20,19,20 | 1 | 240h | 7 · 16/15 · 0 |
| 19/18 | yes / no / no | 19,19,19 | 2 | 240h | 7 · 16/15 · 0 |
| 18/18 | no / no / no | 18,18,18 | 3 | 240h | 7 · 16/15 · 0 |

All addresses below are **C1.70 Thumb runtime PCs**; subtract ED0h
for C1.62 in the 1048/104A slices only. EG1850 little-endian ARM,
load base 10020000h; file offset = PC minus base. Per-build exceptions:

| Object | C1.70 | C1.62 |
|---|---|---|
| Inner task, loop, handler | C1D41B08, 1035C940, 10760530 | C1D3F088, 1035B9EC, 1075D9C8 |
| SET wrapper, WAIT wrapper | 1035C98C, 1035D3A0 | 1035BA38, 1035C448 |
| Input Q, result R | C1D41CA8, C1D41F50 | C1D3F228, C1D3F4D0 |
| Builder, device handoff target | 104D9CC4, 105AB320 | 104D63D4, 105A1748 |

* Q+258/25C are write/read cursors, modulo 30. 104A43CA counts
  **offers** at controller C1808D50+5C even on failure. 104A50EA
  pre-increments, rolls back if equal to read, otherwise copies 20
  bytes. From empty: 29 successes, one rejection, three removals,
  then one successful wrap to 0/3. 104A518C increments read only on
  a hit, copies then clears the entry. No outer queue balance is
  inferred from an inner cursor.
* Initial state 4, both banks busy after six triples. Q+260/261
  are ACK and next bank, +264/268 the busy words. Callback kind 2
  posts bank 1 and 80h. 104A4814 frees that bank; with Q−4C=1
  the matched ACK calls 104A46E6 with R1=1, **without** testing
  depth ≥3. An unexpected bank instead sets 200h even with three
  inputs waiting (negative control: zero pops). A bare 200h is
  not a unique signature of depletion.
* Separate locks around each pop. Equal pitches on success cache
  size, Y, C at Q−C/−8/−4 and pitch at controller+2. On failure,
  104A473E checks cached **Y**. Zero exits without SET or handoff
  (direct forced call on a fresh empty copy). Otherwise reuse all
  three words and pitch, and SET 200h at 104A4764 **per miss**.
  FHD order 3 rotates the three positions to 3/1/2. Each slot
  carries size 3,110,400 and both plane addresses. Assigned rises
  18→21, but the read cursor stops at the last genuine entry.
  No intervening push is established: miss then success is not a
  reachable sequence claimed here.
* ACK service runs with 14/14 result cursors, 14 staged. It returns
  still in 4 with either zero or 200h pending. Callback kind 4 at
  104A4C44 advances the separate 180-slot ring (one reserved),
  copies a 196-byte record and sets 40h. WAIT on the same handle
  (task+20, mask 603F07FFh, mode 21h, infinite) returns **one**
  combined mask. Native event storage is zero at handler entry,
  not a backlog of individual SETs. No explicit second clear in
  the worker. Result 15 is now pending at 15/14.
* In 104A4F1A the 40h test precedes 200h. 104A506E calls 104A48A8
  in states 2, 4 or 5. Pending depth 90 drains; 91 signals 200h
  without copying. At depth 1 result 15 completes the group:
  420C0002 retirement, 420C0003 with all 15 spans, then staging
  reset. Only then does 104A50C6 store 7 (200h in states 1–4);
  if controller+0C is nonzero the tail calls it with 420C0082.
  See [the distinct outer relay in W](nikon-stream-boundary.md#stream-relay).

<a id="avc-rearm"></a>
## Where is result 16 lost?

**Emulated.** With one miss and callback 16 **after** 240h,
the record is byte-identical in slot 16 but 104A5060 sees 7 ≥ 6.
No retirement or copy. With both callbacks already pending at
240h, both drain first: 7 · 16/16 · 1. Serve 200h **before**
both instead: 7 · 16/14 · 14, no group. These are imposed order
controls, not observed scheduler races.

In 7, three new inner pushes still succeed. Callback 17 is also
accepted. ACK18 still frees bank 2 and builds 23,21,22, but
result cursors remain **17/15**, staged zero. This demonstrates
why ACK, available input and even a fresh bank do not prove
publication. It does not show that an upstream inlet is still
open or that a replacement producer is live.

**Static + emulated.** The sole direct BL found to the staging
routine is 104A506E. No literal of its odd entry. At 7, mask
80h can still refill and 20h can account bytes, but 1/2/8/10h,
100h/200h/400h cannot return the state to an active drain.
Exercise every low worker bit separately. The exit via **04h**
runs 104A4BCE → 104A4248, retiring outstanding entries and
clearing banks, cached addresses and both queues, then sets
idle 0. This is teardown, not a pause. The separate explicit
reset 104A42CA has a direct caller at 107605B4 / 1075DA4C.
Scope: these low-bit handlers and direct calls; no exhaustive
claim about indirect callers, high-half services or new sessions.

<a id="avc-guard"></a>
## A guarded path, but not a switch inside state 4

**Static + emulated.** The original 10488BCA opener copy,
104884E8 converter and 104A51F8 → 104A42DE preset copy select
the policy **before** the worker starts. For FHD 1/2/0, outer
+65=1 writes one to preset+10 (Q−4C) unless +64 is nonzero
or +70 equals 1. Worker mask 1 selects initial state 3 for
one, 1 for zero. The normal +64/+65/+70 = 0/1/0 arm uses
08h to enter 4. Clearing the policy alone is not sufficient:
1/1/0 and 0/1/1 select 1 but outer 10h does not request a tick
while +65 remains one.

With **1/0/0** and outer inlet 2, the outer 10h handler takes
1048838E → 10487C40 → 104A520C, posting inner 10h. First success
takes 1→2. Subsequent 10h in 2 calls 104A49F6. The inner ACK and
retry both require at least three unassigned entries for a new
bank. Separately, issued (+270) may advance while below assigned
(+26C). 420C0002 → outer 100h clears the in-flight word before
the next tick. With the same two queued inputs at ACK15:

| Request | Assigned / issued | Reply / outer in flight |
|---|---|---|
| 16, 17, 18 | 18/16, 18/17, 18/18 | 1/1 each |
| 19 after ACK18, still only two | 18/18 | 0/0 |
| Next tick after one more accepted input | 21/19 | 1/1 |

No premature pops, no 200h. After 21,19,20 the supplied result
19 stages at **2 · 19/19 · 4**. This is a conditional retry on
a different startup path. It neither rescues state 7 nor proves
the required configuration, timer, returning graph or sufficient
pixels exist during a live switch.

## Reproduction and limits

Run [the isolated checker](../../scripts/trace_nikon_avc_worker.py)
under [host storage admission](../research-storage.md), with
pinned Unicorn 2.1.4 and Capstone 5.0.9. For example, with
`PY`, `M170` and `M162` exported, use a verifier that checks
empty scratch (all measurements are printed to stdout):

```sh
"$PY" -B scripts/research_storage.py --stage handoff41 --peak-gib 1 \
  --accept ./verify-empty -- /bin/bash -ec '
  "$PY" -B scripts/trace_nikon_avc_worker.py C1.70 "$M170"
  "$PY" -B scripts/trace_nikon_avc_worker.py C1.62 "$M162"'
```

15 arms per master, all matched after rebasing branch observations.
The script also checks [stock slices](../../scripts/trace_nikon_stream_worker.py)
and scans for direct calls. Each arm uses fresh private RAM. Inputs
are synthetic 1920×1080 plane descriptors, ACK order, service turns
and AUD/P-shaped span records, **not VCL bytes**. The kernel fixture
dispatches original CREATE/SET/WAIT services on one modeled CPU;
no contention, scheduler or time inference. Setup, driver start,
issue, submission, timer release, locks, bank allocation/free and
result release are bounded or replaced. Group and fault callbacks
are sinks. Guarded service replays retirement through the outer
handler with the outer dequeue, status and returned-buffer operations
stubbed. State-4 startup and individual rearm probes supply explicit
SET arguments; the backlog stress test seeds state 4 directly.
No guest memory was changed. Next check: can a real selected
REC preset request guarded issue **and** keep its producer live?

<details>
<summary>Research graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-avc-worker",
  "label":"Minimum AVC refill error, result gating and the conditional guarded path",
  "anchor":"nikon-avc-worker",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "conditions":"Private copies, synthetic FHD descriptors, result records and ordered ACK and event service. Original low-bit worker and kernel flag services.",
  "limits":"Not a cold recording. No scheduler, physical codec, pixel or card claim.",
  "scripts":["scripts/trace_nikon_avc_worker.py","scripts/trace_nikon_stream_worker.py","scripts/trace_mipu_wait.py","scripts/check_nikon_codec_order.py"],
  "nodes":[
    {"id":"claim.nikon-avc-miss","label":"A single last miss in forced refill signals 200h; 240h drains pending results before state 7.","anchor":"avc-miss","hypothesis":"supported","evidence":["static","emulated"]},
    {"id":"claim.nikon-avc-rearm","label":"Late accepted input and a successful bank refill rearm result staging in state 7.","anchor":"avc-rearm","hypothesis":"refuted","evidence":["static","emulated"]},
    {"id":"claim.nikon-avc-guard","label":"In the separate guarded state 2 a tick can retry after exhaustion once three inputs are available.","anchor":"avc-guard","hypothesis":"supported","evidence":["static","emulated"]}
  ],
  "edges":[
    ["exp.nikon-avc-worker","depends_on","exp.nikon-stream-boundary"],
    ["claim.nikon-avc-miss","depends_on","claim.nikon-stream-worker"],
    ["claim.nikon-avc-rearm","depends_on","claim.nikon-avc-miss"],
    ["claim.nikon-avc-guard","depends_on","claim.nikon-stream-worker"]
  ]
}
```
</details>
