# AVC STOP with an accepted input still pending

<a id="avc-stop-pending"></a>
## Question and prediction

Does either the ordinary AVC service reply or the STOP client's own acknowledgement retire an accepted input? If so, the marked record should leave the ring before that reply. The original controls below test the service reply; the [one-shot alarm control](#stop-alarm) follows the client to return.

**C1.62 PASS; C1.70 PASS** for the STOP prefix, native alarm and client return. The inner service reply occurs even with an empty inlet. The later STOP reply acknowledges the outer worker's transition to state 3, not retirement of a tagged record. **BLOCKED on both** for encoder completion, physical buffer last use and output/container. For the later software releases and discards, see [movie teardown](#movie-teardown) and the [continuous mode-2 execution](#movie-mode2). See [worker payloads](#movie-worker-pixels) and the [pinned IIP and JPEG replay](#movie-iip-deadline). The [JPEG consumer and FS trace](#movie-jpeg-consumer) follows the four views to movie metadata. The [AVC output replay](#avc-output-lane0) follows a separate modeled stream to writer admission and FS rejection. The [file replay](#movie-file-backend) then tests this same synthetic group with a local backend; no camera recording was made. The [Full HD run](#avc-pixel-movie) replaces the supplied AVC with an encoder model and marked Y/C inputs.

<a id="stop-trace"></a>
## What executed

The stock movie handler checks event mask `0x02` and movie state 1, then calls the STOP client. The replay starts at that **client**, not at a button press or a fabricated flag post. Its handshake posts `0x02` to the outer worker, then waits for **`0x04` on its own reply object**. This is distinct from the timer-driven inner worker's **`0x10` service reply**.

| Checkpoint (independent fresh sessions) | One accepted 32-byte input at STOP | Empty inlet at STOP |
| --- | --- | --- |
| STOP request, before timer delivery | Inlet depth 1; ring write/read `(28,28)`; pending byte set, client waiting | Depth 0; same ring cursors, pending byte and wait |
| First timer delivery | Inlet reads **hit, miss**; depth becomes 0. Adapter appends a 20-byte record for Y/C `50C6CC80/514B5380` to ring entry 29. Inner depth **1**, no take. | Inlet **miss**; adapter not called; inner depth **0**. No ring bytes change. |
| Inner reply and deliveries through 199 | Service replies `0x10`; ring stays `(29,28)` with the exact same bytes. STOP client remains parked. | Same `0x10` replies and parked client; ring stays `(28,28)`. |
| Delivery 200, no additional input or codec response | After the same service reply the outer worker posts **`0x02` to the inner worker** and changes outer state 1 → 2. Pending record still unread. | Same post and state change with an empty ring. |

The full ring and both cursors were checked after every turn. The STOP fallback compares a software counter with `0xC8`; 200 here counts **delivered IRQs in this fixture**, not wall-clock milliseconds or frames. In both primary runs the monitored frame-slot pointer (`frame+0xA8 = 0x20006400`) and pool field (`pool+0x78 = 1`) stayed unchanged; no slot return is inferred from a queue pop. No `0x04` satisfied the client before the observation boundary.

**Late-input control:** in a third, independent session with the first record still pending, offer a *different* Y/C pair (`51C6CC00/524B5300`) through the original submit entry after outer state 2 but **before scheduling inner stop**. Native enqueue returns 1; inlet depth rises 0 → 1; ring remains `(29,28)`. Thus the STOP request does not itself close this upload entry. This does not say that the upstream producer normally makes such a late call, or what eventually happens to either packet.

| Stock landmark (runtime PC) | C1.62 | C1.70 |
| --- | --- | --- |
| Movie-handler STOP call → client → handshake | `10488204 → 10487F48 → 10487D2C` | `104890D4 → 10488E18 → 10488BFC` |
| Submit entry → upload body (tail branch) | `10486644 → 10487DC6` | `10487514 → 10488C96` |
| Set pending byte / advance outer state | `10487934 / 104879F4` | `10488804 / 104888C4` |
| Increment ring write cursor / compare stop counter to 200 | `104A4226 / 10487288` | `104A50F6 / 10488158` |
| Inner codec-stop call / timer setup call | `104A4094 / 104A40A0` | `104A4F64 / 104A4F70` |
| End of the historical prefix, before ARM `svc #6` (selector `0x805A0200`) | `101048E0` | `10104914` |

<a id="stop-checkpoints"></a>
## Five checkpoints, not five observations of one frame

The comparison uses JKWTCN's MIT-licensed Z7 II C1.70 release on `main`, [tag v0.30.0](https://github.com/JKWTCN/z7ii-extensions/commit/bcfd45e50b46fd7a8c26b1bd935380d45bd217f1) (`bcfd45e50b46fd7a8c26b1bd935380d45bd217f1`). The diff adds Open Gate telemetry; not every function it observes is new. VFR also changes behavior: it fences new submissions during stop, uses elapsed recording time for the drain gate, and changes audio/tail bookkeeping. No Z7 II code, addresses or event ordering were transplanted. The two Z6 II columns below are **C1.62 / C1.70**, Thumb runtime PCs, not file offsets.

| Checkpoint | What the Z7 II extension measures or changes | What the two stock Z6 II masters establish |
| --- | --- | --- |
| Stop new input | [VFR encoder task](https://github.com/JKWTCN/z7ii-extensions/blob/bcfd45e50b46fd7a8c26b1bd935380d45bd217f1/extensions/plugins/movie_slow_shutter/movie_slow_shutter_vfr.h#L93-L107) latches the first stop time on mask `0x02`. [The input gate](https://github.com/JKWTCN/z7ii-extensions/blob/bcfd45e50b46fd7a8c26b1bd935380d45bd217f1/extensions/plugins/movie_slow_shutter/movie_slow_shutter_vfr.h#L34-L37) checks that latch **or** stopping. [Graph upload](https://github.com/JKWTCN/z7ii-extensions/blob/bcfd45e50b46fd7a8c26b1bd935380d45bd217f1/extensions/plugins/movie_slow_shutter/movie_slow_shutter_frames.h#L326-L379) avoids both submission and native fallback when closed; [`vfr_submit`](https://github.com/JKWTCN/z7ii-extensions/blob/bcfd45e50b46fd7a8c26b1bd935380d45bd217f1/extensions/plugins/movie_slow_shutter/movie_slow_shutter_vfr.h#L306-L328) checks again under the video mutex. Open Gate's first stop-event timestamp is not an admission fence. | Native upload at `10487DC6 / 10488C96` tests the outer state against **0 and 3**, not the STOP request bit. A stop request and a closed inlet are distinct checkpoints. |
| Acknowledge accepted work | Open Gate [counts successful fresh/repeat enqueues separately from queue-full](https://github.com/JKWTCN/z7ii-extensions/blob/bcfd45e50b46fd7a8c26b1bd935380d45bd217f1/extensions/plugins/movie_open_gate/open_gate_native_record.h#L318-L345). [Bank notices and acknowledgements](https://github.com/JKWTCN/z7ii-extensions/blob/bcfd45e50b46fd7a8c26b1bd935380d45bd217f1/extensions/plugins/movie_open_gate/open_gate_native_record.h#L133-L173) credit matching Y **and** C on eligible type-2/3 notices. The [VFR drain](https://github.com/JKWTCN/z7ii-extensions/blob/bcfd45e50b46fd7a8c26b1bd935380d45bd217f1/extensions/plugins/movie_slow_shutter/movie_slow_shutter_vfr_dispatch.h#L85-L95) still distinguishes produced from submitted. | The original 32-byte inlet, 20-byte ring and service reply are different objects. The [original timer/control](frame-event-contract.md#frame-avc-wake) returns the same bit with no work. Following the stored record, not counting wakes, distinguishes STOP progress below. |
| Release a buffer | [Slow-shutter lease checks](https://github.com/JKWTCN/z7ii-extensions/blob/bcfd45e50b46fd7a8c26b1bd935380d45bd217f1/extensions/plugins/movie_slow_shutter/movie_slow_shutter_frames.h#L61-L134) require no pending uses and no remaining bank reference or applicable cached-Y reference. A notice or zero counter alone is insufficient. | Z6 II type-2/3 notice controls latch bank events; the [six-request replay](mipu-avc-frame-identity.md#ev-avc-depth) follows Y/C into two banks. [IIP F1](mipu-avc-frame-identity.md#ev-f1-writes) releases scheduler ownership, not the watched Y/C slot. Neither control proves last use of the pending STOP record. |
| Reject an output packet | [Open Gate output observer](https://github.com/JKWTCN/z7ii-extensions/blob/bcfd45e50b46fd7a8c26b1bd935380d45bd217f1/extensions/plugins/movie_open_gate/open_gate_live_codec.h#L176-L206) saves bundle status and payload for the expected output notice before calling stock code, then samples the rejection latch afterwards. It records fault events separately; this is not input-queue-full. | **Static:** independently found the registered output receiver at `10487C0A / 10488ADA` via the stock event literal and registrar. For `0x420C0003`, with the prior latch clear: status other than 1 or zero [member count](#avc-output-lane0) sets the latch (`10487C8A / 10488B5A`, post `0x1000`); failed output enqueue sets the same latch (`10487C80 / 10488B50`, post `0x800`); successful enqueue posts `0x40`. No codec output bundle for the pending input was supplied. |
| Finish the container | Open Gate records a header update and observes encoder phase zero on finish event 4; neither proves a closed file. [VFR mux finalizer](https://github.com/JKWTCN/z7ii-extensions/blob/bcfd45e50b46fd7a8c26b1bd935380d45bd217f1/extensions/plugins/movie_slow_shutter/movie_slow_shutter_vfr.h#L151-L249) compares submissions with mux samples, permits fewer samples on a bounded clean tail, adjusts sample timing, calls native `finish` and distinguishes its success from failure. | **Static landmarks only:** `10536594 / 1053A050` load the `moov` type for a box header; `105372E8 / 1053ADA4` load the `stts` type. Neither a header write nor the AVC reply is execution of the mux finalizer or a successful close of this clip. |

JKWTCN [reports](https://github.com/JKWTCN/z7ii-extensions/blob/bcfd45e50b46fd7a8c26b1bd935380d45bd217f1/Version.md#L28-L33) matching audio and video durations in a 6 min 43 s FX 4K 30p / one-second shutter / AAC test (`hardware-reported`, Z7 II only). VFR can extend the last written picture over submitted but unwritten positions. Equal track lengths therefore cannot distinguish an intact sequence from missing tail pictures; this would require per-input identity compared with output samples.

<a id="stop-boundary"></a>
## Reproduce and interpret the boundary

[Runner](../../scripts/check_avc_stop_pending.py), extended from the prefix at `afd7440`. Inputs are the [stock packages/EG masters and SHA-256 provenance](mipu-avc-frame-identity.md#inputs-and-method); the runner verifies the selected master. ARM Thumb image base `0x10020000` (file offset = runtime PC minus base); SVC stubs enter ARM state. Tested on macOS arm64, Python 3.9.6 with [pinned dependencies](../../requirements.txt). The default runs the original three controls and the extension. Add `--prefix-only` for the old boundary alone.

```sh
py=work/.venv/bin/python
"$py" -B scripts/check_avc_stop_pending.py C1.62 'Библиотека старых прошивок/Z6_2_0162.bin'
"$py" -B scripts/check_avc_stop_pending.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
```

The session opener, queue, adapter, task handlers and original kernel flag operations execute locally. The model supplies the card descriptor/backing, open and timer IRQ delivery, task scheduling and uncontended locks. It supplies **no codec completion, output packet or finalizer return**. The late offer is deliberately scheduled by the harness. `static`, `emulated`; the hypothesis that a wake retires the pending record is **refuted** for the tested preset. Astra independently replayed all three cases on both masters and accepted this boundary.

**Why the original prefix ended at `afd7440`:** the inner worker called timer setup with argument `3000` and reached the kernel service with handle zero. The fixture omitted the timer constructor at `104A3242 / 104A4112`. This was a fixture limit, not a stock timeout or failed encode.
The three original controls were replayed on that revision before extending the fixture. The extended prefix retains their measured outcomes; it additionally logs the codec-stop return value between the same two previously observed calls.

<a id="stop-alarm"></a>
## Which transition does the one-shot alarm permit?

**Prediction:** if alarm delivery, rather than a periodic AVC turn or an encoder result, permits the STOP reply, holding only the registered callback at its deadline should keep both waiters parked. Releasing it should change the inner task first, not the client or packet. Tested on both stock masters; no output bundle or success code was injected.

| Runtime landmark (original code unless noted) | C1.62 | C1.70 |
| --- | --- | --- |
| Alarm wrapper in RAM → registered Thumb callback PC | `C1D3F1C0 → 104A3214` | `C1D41C40 → 104A40E4` |
| Kernel handlers: create / start or replace / cancel | `1011B9F4 / 1011BD9C / 1011C09C` | `1011BA28 / 1011BDD0 / 1011C0D0` |
| Due-list adapter → deferred dispatch | `1011CABC → 1011B990` | `1011CAF0 → 1011B9C4` |
| Receiver of lifecycle notice → outer state 3 store | `10487C0A → 10487ACE` | `10488ADA → 1048899E` |
| Separate client-delay kernel handler | `1011A060` | `1011A094` |

**Initialization and expiry.** [The clock fixture](../../scripts/avc_stop_timer.py) supplies one kernel alarm block at model RAM `20008600`, a name table, empty list sentinels, a clock (now 100, quantum 1) and controlled scheduling; it does not emulate whole-camera boot. The stock boot loop links the free block. The inner setup runs its constructor, calls `0x80580100` with the wrapper, attributes 1 and callback, and stores the allocated handle in the wrapper. In these sessions the handle is `0x01000001`, **not** the wrapper address, the kernel block or a flag recipient. Each SVC selector resolves through that master's own table.

On inner STOP the stock codec-stop call returns **4**: the fixture has no matching active encoder lane (wrapper lookup at `104D5BDA / 104D94CA`). The caller does not branch on this return. It starts the alarm, passing the wrapper and a relative duration of 3000. The stub supplies the wrapper's **handle** and the duration to `0x805A0200`; the kernel schedules the node at 3101. This is a modeled clock deadline, **not milliseconds** or a measured camera timeout. The earlier 200 periodic `IRQ 0xAC` deliveries belong to a different scheduler input.

| Matched A+B controls | Both builds: first difference and consequence |
| --- | --- |
| At 3100; then at 3101, hold at the registered callback | Nothing is due at 3100. At 3101 **both** execute the kernel due scan, unlink the same node and enter deferred dispatch with the wrapper as callback argument. No flag post yet. Inner state 5, outer state 2, inner and client parked. |
| Run just that callback and the woken workers | First new operation: `SET(inner,0x100)`. The callback targets the inner task pointer at `CONTROLLER+4` and the task's own flag group. Inner 5→6 emits lifecycle notice `0x420C0001,0`; the registered receiver posts `0x80` to the outer worker. The outer worker goes **2→3**, then posts **`0x04` to the client's group** (handle stored at `AVC_ACTIVE+8`). The inner service-reply group at `CONTROLLER+0x10` is separate. These are session registrations, not global meanings for masks. |
| Client consumes the reply | State 3 already refuses a new marked input **before the client runs**. The client clears its own bit with `0xFFFFFFFB`, requests delay 100 via `0x80520100`, becomes runnable at model time 3202 via the stock clock scan and returns. The fixture selects runnable tasks; no manual ring advance or client reply. |

**Cancel and restart.** In an independent fresh alarm session, starting the same handle again replaces deadline 104 with 109; 104 produces no callback. Native cancel (`0x805B0100`) unlinks 109 without posting an event. Restart at 109 gives exactly one callback at 113. These wrapper calls are deliberate API controls, not an observed cancellation of this STOP. **Static alternative:** the codec notice type-8 branch calls cancel at `104A3DF4 / 104A4CC4` and then independently posts inner `0x100`; the state-5 reset branch can do likewise at `104A40D2 / 104A4FA2`. Thus a bare inner `0x100` would not identify expiry. No such codec notice was supplied in the paired runs.

<a id="stop-tail"></a>
## What happened to each generation?

| Input and schedule | Admission → inlet → ring | Consumer selection / encoder handoff |
| --- | --- | --- |
| A before STOP; all A+B schedules | Accepted. Original service copied the 32-byte input to 20-byte ring entry 29 (cropped Y/C `50C6CC80/514B5380`); identical bytes still there at the boundary. | Not selected; no encoder command. |
| B in outer state 2; no additional periodic service | Accepted. Native non-destructive queue peek still returns the exact 32 bytes (input Y/C `51C6CC00/524B5300`); not in the ring. Same result with callback held or after client return. | Neither selected nor submitted to encoder. |
| Same late generation B in a fresh session; one extra periodic IRQ after arming but before expiry | Accepted. IRQ `0xAC` alone moves B to ring entry 0 (cropped `51C6CC80/524B5380`). A and B remain unread, write/read `(0,28)`, inlet **lane 0** empty; same STOP reply. | No consumer selection or encoder command. |
| C offered in state 3, before the client consumes its reply | Upload does **not call enqueue**. Never accepted; not an output rejection. | Not applicable. |

The [group-size control](#stop-group) follows three other marked generations through selection. In none of these runs was a corresponding codec completion/cancellation, last-use release, rejected output packet, written sample or closed container observed. The code reaches the receiver for **lifecycle** event `0x420C0001`, not **output** event `0x420C0003`. Neither the absence of that output in the fixture nor the [external RAW counts](zrv-export-manifest.md#pin-and-method) establishes a lost exposure.

**Boundary of the earlier client-only run** (followed below in [movie teardown](#movie-teardown)): the upstream *movie task* is not the AVC outer worker. After the ordinary stop call its handler stores movie state 2. A separate movie-task mask `0x04` with state 2 can advance it to 3 (`10488216 / 104890E6`); this is not the AVC client's `0x04`. Movie-task mask `0x10` with state 3 gates teardown (`10488276 → 1048859A / 10489146 → 1048946A`). These events were not delivered by the traced client return. Which original sender supplies the subsequent movie-task phases in this session, and does teardown consume or discard A/B, rather than merely resetting queue metadata?

**Acceptance:** `static`, `emulated`. C1.62 and C1.70 separately **PASS** for alarm delivery versus delay, cancel/restart, phase acknowledgement, admission closure and the group comparison; **BLOCKED** for per-packet completion/release/output. Astra independently reran the default CLI and the group CLI on both masters, checking the same first differing post, packet locations, rejected admission and absence of an encoder command. The project regression checks also passed: 45 unit tests with both local converter binaries, and the MIPU surface replay's 16 cases on each master.

<a id="stop-group"></a>
## Does STOP itself prevent consumption of the tail?

On each SHA-verified master, the non-override consumer compares ring depth with **3** and branches if lower (`104A383C / 104A470C`). In two independent sessions the **same** STOP client was already pending; only the number of admitted inputs changed. A single delivery of the original periodic service ran in each. The submission reuses a descriptor address, but each generation has a different Y/C payload. The check compares all 20 bytes in append and dequeue order, then reads the Y/C pairs back from the grouped descriptor. This tests the threshold **under STOP**, not just the earlier [running-session result](mipu-avc-frame-identity.md#ev-avc-depth).

| Inputs present at STOP | First service turn (both builds) | Last proven location |
| --- | --- | --- |
| G1, G2 | Depth 2; no take, write/read `(0,28)` | Both records in the ring |
| G1, G2, G3 in another session | Depth 3 then 0; three successful takes in order, write/read `(1,1)` | All three Y/C pairs in the first encoder input bank; **no** plane-writer or device-command call |

Thus STOP does not by itself prohibit a take. The ordinary depth check explains the unread singleton on that service turn. It does **not** make a later timer acknowledgement a flush or prove that a group was encoded. `static`, `emulated`; **C1.62 PASS, C1.70 PASS**. Reproduce with [check_avc_stop_group.py](../../scripts/check_avc_stop_group.py) and the same two build/master arguments as above.

<a id="movie-teardown"></a>
## Does movie-session teardown consume the two marked inputs?

**C1.62 PASS; C1.70 PASS** (`static`, `emulated`). In these two schedules the stock code **discards** the unread ring records. The 32-byte input descriptors have a different lifetime from their 20-byte ring copies. No marked payload was read by the CPU during the observed teardown. This is not a last-use measurement of the Y/C surfaces.

### Who sends the movie events?

These are runtime Thumb addresses (load base `0x10020000`), not file offsets. The phase caller, movie task, outer and inner AVC tasks, and writer task use **different flag objects**. The registration subscribes the phase client to eleven notices starting at `0x43040100`.

| Stock landmark | C1.62 | C1.70 |
| --- | --- | --- |
| Movie task object → handler (wait mask `0x771F`) | `C1F565C8 → 104881CA` | `C1F59048 → 1048909A` |
| Phase clients for movie `0x02 / 0x04 / 0x10` | `10491BAE / 10491BD6 / 10491C28` | `10492A7E / 10492AA6 / 10492AF8` |
| Movie posters for the same three masks | `1048856C / 10488574 / 10488592` | `1048943C / 10489444 / 10489462` |
| Common teardown caller → calls for `0x04`, then `0x10` | `10459454 → 10459462, 104594A6` | `1045A328 → 1045A336, 1045A37A` |
| Phase-reply handle field (not the AVC client's reply field) | `C188A72C` | `C188ABCC` |
| Writer task → handler | `C1F567C8 → 104A7522` | `C1F59248 → 104A83F2` |
| Lifecycle lane-1 pop / ring clear / outer input-queue reset call sites | `10487C2A / 104A33C6 / 104874FE` | `10488AFA / 104A4296 / 104883CE` |

Observation starts with A admitted and the movie task parked, **before** its STOP event. The native upper STOP helper (`1045B61A / 1045C4EE`) enters the phase client, which posts movie `0x02`. The real movie handler calls the AVC client, survives its wait, resumes at the state-2 store and emits `0x43040101` to acknowledge that phase. The upper STOP helper consumes the response and returns (cancel of its absent, separate cyclic returns `FFEE0000`, ignored by the caller). No movie `0x04` or `0x10` was posted before the AVC client returned **in this schedule**; writer cyclic posts on a different group are not movie phases.

The common teardown caller is entered separately. From **that entry** the two sends are continuous: the caller posts movie `0x04`, waits, resumes its saved stack after notice `0x43040102`, then posts movie `0x10` and waits for `0x43040104`. The replay never writes either movie bit or calls the mask-10 sender to advance a stalled task. In movie state 2, mask 4 asks the writer to stop and waits for its separate reply 2. In state 3, mask 10 requests AVC outer close (4/reply 8); the outer worker requests inner close (4/reply 4). After both close, the movie handler obtains writer reply 8, stores movie state 0, and the original phase caller consumes reply 0x10.

**Writer control.** The writer starts before STOP via its native opener, a modeled 4K config, a filename in guest RAM, and the registered file-service task. No host file is opened. Its stock 50-unit cyclic is independent of the AVC one-shot and of IRQ `0xAC`. On the tested stop path, the writer's close helper returns 1 (return PC `104A690A / 104A77DA`); the error latch at `C18117A8+0x18` becomes 1, but the writer still replies. The upper phase-10 result word is **1**, not evidence of a successful clip.

### Fate of A and B

The earlier “inlet empty” observation counted only lane 0. Service first moves the allocated slot **index** to lane 1 (`10487364 / 10488234`), then appends the cropped coordinates to the ring. At each checkpoint the [inventory](../../scripts/movie_tail_inventory.py) traverses each live list, checks the allocation flags, and compares the full records; bank references and the ring's separate read/write cursors are not inferred from leftover bytes.

| Schedule (separate fresh sessions per master) | At AVC client return | Inner close | Outer close |
| --- | --- | --- | --- |
| A in ring; no extra IRQ for B | A: slot 0/lane 1 **and** ring[29]. B: slot 1/lane 0. Ring write/read (29,28). | One `0x420C0002,0`: the receiver pops A from lane 1 with **null copy destination**. Inner reset discards ring[29]. B remains allocated on lane 0. | The original queue reset invalidates B without a pop or payload read. |
| One extra periodic IRQ before AVC alarm expiry | A and B: slots 0,1 on lane 1 **and** ring[29], ring[0]. Ring write/read (0,28). | Two `0x420C0002,0` notices: A, then B, popped with null output. Inner reset discards both ring copies. | Both lanes already empty; no further marked record to retire. |

The lifecycle-loop count comes from the difference of the two controller counters at offsets `+0x5C/+0x60`; the notice carries no A/B identity. The trace identifies each removed generation at the **actual pop**, checks success and the allocation transition, then records the live set at each reset. The ring zero-fill covers `0x260` bytes including both cursors, which finish at **(0,0)** without a ring take. Across teardown, watches on the marked input/ring bytes, native ring-take entry and encoder-command entry record **zero reads/takes/commands**. Both encoder input banks were empty before teardown. Queue ownership was retired; neither an encoder handoff, output rejection, sensor frame loss nor a written sample follows from that.

**Independent reference to A's source slot.** Unlike the earlier client-only run, the integrated run executes the original list constructor and the registration for first-record notice `0x43040200`. On the first AVC service turn, **after the STOP request but before its reply**, the native sender at `10487482 / 10488352` forwards A's first 28 bytes plus a zero trailer. Its registered receiver (`103CE9E8 / 103CF818`) uses A's **uncropped** Y address `50C6CC00`. The two guarded pool lists change from (1,0) to (0,1): the original slot moves from `pool+0x10` to `pool+0x30`. The subscriber appends an **8-byte receipt** `{1, 20006400}` to its own ten-entry list (`C2377C54 / C237A8D4`); the second word is the same modeled source-slot pointer, not a copy of ring[29]. B does not produce that notice even when it reaches ring[0]. The receipt and the slot in the second pool list are **still logically live at the last checkpoint**, in both schedules. The upper worker consuming that list has not been scheduled. Thus the negative claim about AVC ring consumption does not establish that all owners have released A.

### Paired delayed-event control

In two otherwise matched runs, native `SET(movie,4)` has **already happened**: movie is runnable in state 2; the phase producer is parked waiting for 4. In the held run only dispatch of that movie task is deferred. The writer cyclic still runs at the same deadline **3251**. The producer stays parked, no movie 0x10 is posted, and the full A/B inventory and cursors match the checkpoint. In the released run the **first** movie-handler entry has argument 4; its first flag operation is `SET(writer,2)`, followed by `WAIT(writer_reply,2)`. Neither record has moved at that point. Only after the writer reply does the movie reach state 3 and the common caller proceed to phase 0x10.

**Upstream timing boundary of the separate-entry run.** Static analysis finds the higher receiver (`10459C26 / 1045AAFA`): in state 1 its mask `0x20` requests movie phase 2; in state 2 its `0x80` reaches the common teardown caller. A separate `0x40` branch can also request phase 4. In the mode-2 route, notice `0x04180001`, the callback for `0x0416001B`, and the work result `0x041B0060` participate in scheduling stage 7, which posts the *higher* 0x80. That separate-entry run did **not** execute the asynchronous bridge. The [continuous run below](#movie-mode2) now does. The standalone teardown entry tests disposition *if requested*, not whether the AVC client return alone requests it or when every possible producer posts in a camera session.

**Reproduce.** Use the [teardown CLI](../../scripts/check_movie_teardown.py) on each SHA-verified master; its JSON includes both schedules, held event, checkpoints, all marked discard sites and phase replies. The [writer fixture](../../scripts/movie_mux_worker.py) uses native task handlers and kernel flag/timer implementations, with modeled scheduler, clock, workspace, heap, cache and uncontended mutexes. Movie recording state is supplied; neither the physical codec lane nor media is supplied.

```sh
work/.venv/bin/python -B scripts/check_movie_teardown.py C1.62 'Библиотека старых прошивок/Z6_2_0162.bin'
work/.venv/bin/python -B scripts/check_movie_teardown.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin
```

Astra independently reproduced both dispositions, the surviving source-slot reference and the matched, delayed movie event on **each** master. Regression checks: original STOP and group-size CLIs on both builds, MIPU 16/16 per build, 45 unit tests, dependency smoke, repository and graph validation. **Supported:** software release and reset in the two schedules. **Refuted here:** teardown drains the short ring tail to the encoder. **Question carried into the [next run](#movie-mode2):** can the real mode-2 worker consume A's queued receipt, produce its work result `0x041B0060` and reach stage 7 / higher `0x80` (possibly via `0x40`), without a second caller entry? The marked input → codec output → MOV sample relation remains **BLOCKED**.

<a id="movie-mode2"></a>
## One mode-2 STOP, including the first-record list

**C1.62 PASS; C1.70 PASS** (`static`, `emulated`; base `0x10020000`, master hashes above). The same upper task that stops AVC reaches the common teardown **once**, without a second caller entry. The prediction was that if the list result selected a detour rather than authorizing teardown, an empty list would change the intermediate requests but still reach upper `0x80`. It does. This extends the [separate-entry control](#movie-teardown) at `f11a76d`; it does not change that control's observations.

### One execution, distinct owners

Runtime Thumb PCs are listed as C1.62 / C1.70. The [machine trace](movie-mode2-trace.json) orders guest observations, not camera timestamps. Each case starts with a new session. The model schedules the two dispatcher queues and resumes flag waits when their own kernel results are ready. Offsets and masks below are hexadecimal; indices, counts and clock ticks are decimal. The rows below describe the **subscribed A** case.

| Order | Original code and observed transition |
| --- | --- |
| 1 | Call the session owner's STOP entry `103E7EF0 / 103E67A4` once with 5. The dispatcher delivers mode 2, stage 4. Upper mask `0x20` in state 1 requests movie 2. A was already admitted; late B enters lane 0. No upper bit or movie phase is injected. |
| 2 | **Before** the AVC reply, the first service emits `0x43040200`. The registered subscriber looks up Y `50C6CC00`, queues receipt `200A1088 = {1,20006400}`, and moves the original source slot from pool list +10 to +30. At the AVC reply A still occupies ring[29] (write/read 29/28) and input lane 1; B is still on lane 0. |
| 3 | Movie enters state 2 and acknowledges 2. Upper state becomes 2. `0x04180001` schedules stage 5; the owner's `0x0416001B` callback uses its **own** dispatcher (mask `0x8000`) to reach `103EB45C / 103E9D26`. Stage 6 requests one item. The original enqueue `103D2D90 / 103D3BC0` installs the pending work pointer and posts `0x100000` to the list worker. |
| 4 | Worker `103CE292 / 103CF0C2` pops the same receipt, handles the slot and requests frees **before** its result callback (details below). It stores 1 at work+0x28, clears the pending pointer and branches at `103CE32A / 103CF15A` to `1031D5B0 / 1031DF24` with **R0 = 0x041B0060, R1 = C23D8F50 / C23DBBF0**. This is a work notification with a pointer, not a codec output or a file status. |
| 5 | The receiver queues substage 3. The result test at `10326686 / 10326FFA` takes the nonzero path, increments current 0→1 and copies a 36-byte report (index plus four address/length pairs in view order 3,0,1,2). All lengths are zero. Upper `0x40` at index 0 calls movie 4 at `1045B4AA / 1045C37E`. Movie state 2 → SET(writer,2) → wait → cyclic at 3251 → close return 1, error latch 1 → writer ACK 2 → movie state 3, ACK 4. |
| 6 | In this session the index is below the available count and 10: `1045B4F2 / 1045C3C6` requests **movie 8**. In state 3 this posts writer 4, waits for writer ACK 4 and acknowledges movie 8. Upper `0x04180002` then queues substage 4. |
| 7 | At `103193EC / 10319D60` the unsigned test is **current ≥ target** (1 ≥ 1); a smaller value would re-enqueue work. Mode 2 takes the 1/2 branch to stage 7. Stage 7 stores 7 at `10326486 / 10326DFA` and posts upper **0x80** via `1045AAE2 / 1045B9B6`. The high-level handler is in state 2 and enters `10459454 / 1045A328`. This is a teardown request, **not** a success flag. |
| 8 | Common teardown posts **another** movie 4. In state 3 the handler replies without another writer 2. The same saved caller posts movie `0x10`. Inner close pops lane 1 with null output and clears ring[29] without a take; outer reset discards B. After writer reply 8 the code reads `C18117C0` at `104A79C0 / 104A8890`, propagates 1 to movie+4 at `104885F4 / 104894C4`, returns movie state 0 and ACKs `0x10` with result 1. |
| 9 | After the ACK the **same upper stack** continues. Command-sender entries include `2E02, 2E03, 1918` (not device confirmations). The final upper notifications are `04180101(3)` then `04180003(0)`. Upper returns to state 0 and parks on its original mask. The dispatcher has one unconsumed substage-1 item (`10319817 / 1031A18B`, payload `01`); this is not global quiescence. |

### What the worker consumed

The slot watch starts at the initial 28-byte input-descriptor copy and stays active through teardown. After two subscriber reads of slot+0C, the worker path reads only +22 (width 3840), +2C and +0C (uncropped Y key), and +04 (pointer `20006470`). No slot write. The work list loses its logical entry. Pool counts at +18/+38/+78 change **(1,0,1) → (0,1,1) → (1,0,1) → (0,0,0)**. Pool cleanup `102CDCB2 / 102CE066` requests frees of `20006470` and the slot; the worker requests a free of the receipt. The native heap registry does **not** match these model allocations. These are software removals and free **requests**, not observed reclamation. The frame pointer remains `20006400`; it no longer demonstrates a live list owner.

The descriptor routine `102B5984 / 102B5D38` initializes its return to **1**. Resource lookups 0x2D and 0x0C both return null in this bootstrap. The branch at `102B59CC / 102B5D80` skips both processing calls and preserves that default. Thus even a nonzero result and a copied report do **not** establish processed data. No guest CPU access to the watched A/B plane windows or view backing, no ring take or codec command, and only lifecycle `0x420C0001/2` (not output `0x420C0003`) were seen. There are two accepted inputs but no observed job launch for either. Codec completion, sample delivery or rejection, physical surface lifetime and successful MOV close remain **unverified**. No pixel or storage device is modeled.

### Paired controls and scope

| Condition | work+28 | Upper masks | Movie masks (hex) | Writer latch before writer 2 → after ACK |
| --- | --- | --- | --- | --- |
| A via subscriber | 1 | 20, 40, 80 | 2, 4, 8, 4, 10 | 0 → 1 |
| Empty ten-entry list; only the first-record subscription omitted | 0 | 20, 80 | 2, 4, 10 | 0 → 1 |
| A; writer error already latched before STOP | 1 | 20, 40, 80 | 2, 4, 8, 4, 10 | 1 → 1 |

All three have identical AVC inventory at reply. Empty does not remove A from AVC: the worker sees no receipt, returns 0, sets current to target and schedules substage 4 directly. The first writer STOP now occurs **after** upper 0x80. The error control changes just the initial latch, not the result or route; the baseline itself fails during close. There is **no successful-close control**. The [held movie 4](#movie-teardown) comparison is reused for dispatch versus mere posting in state 2, not as evidence about the second, state-3 ACK.

**Fixture.** Inherit the alarm, recording preset, synthetic IRQs, writer open, model stacks, scheduler, RAM, heap, cache and uncontended lock boundaries above. Supply recording checkpoints (owner 3, dispatcher stage 3/mode 2, upper state 1), one free 0x0F allocator node for the stock view initializer (model span `56000000 + 34C800`, no payload), and space for a 12-byte pool node. Before STOP, the original ROM selector/binder at `10484800 / 104856D0` installs the media table `108ADA68 / 108B05E8`; `10101044` and `1010107A` initialize the command locks and 256-node pool. These permit the upper handler to return without fabricating command replies. Original constructors/registrars, wait results, FIFO callbacks, relative task order and model substitutions are inspectable in [upper dispatch](../../scripts/movie_mode2_upper.py), [work](../../scripts/movie_mode2_work.py) and [the replay](../../scripts/check_movie_mode2.py). No event completion, upper mask, work result, successful close or tail flush is supplied.

### External checks, not ports

The five files below were read at the requested immutable revisions; branch membership was not inferred. Only the observation methods transfer:

- JKWTCN/z7ii-extensions `ff115cf4f6fc9b679b4765bb1532d428edaeffde`: [vfr_codec_task](https://github.com/JKWTCN/z7ii-extensions/blob/ff115cf4f6fc9b679b4765bb1532d428edaeffde/extensions/plugins/movie_slow_shutter/movie_slow_shutter_vfr.h#L83-L112) packs **completed** partial bundles while input is **open**; it is not a STOP flush. [vfr_build_dispatch](https://github.com/JKWTCN/z7ii-extensions/blob/ff115cf4f6fc9b679b4765bb1532d428edaeffde/extensions/plugins/movie_slow_shutter/movie_slow_shutter_vfr_dispatch.h#L68-L95) distinguishes the elapsed-time gate from produced/submitted counts. [z72_slow_shutter_mux](https://github.com/JKWTCN/z7ii-extensions/blob/ff115cf4f6fc9b679b4765bb1532d428edaeffde/extensions/plugins/movie_slow_shutter/movie_slow_shutter_vfr.h#L266-L302) checks sample count separately. Here the marked items are still inputs, not pending compressed samples. Neither equal durations nor ACKs identify a sample.
- The same revision's [frame_ready](https://github.com/JKWTCN/z7ii-extensions/blob/ff115cf4f6fc9b679b4765bb1532d428edaeffde/extensions/sdk/display/live_frame.c#L7-L28) observes a descriptor at a display handoff; [screenshots_frame](https://github.com/JKWTCN/z7ii-extensions/blob/ff115cf4f6fc9b679b4765bb1532d428edaeffde/extensions/plugins/screenshots/capture.c#L183-L209) checks metadata around actual Y/UV copies. On both Z6 II builds we instead watched the AVC source slot, list membership and CPU accesses. Display is **not** AVC; unchanged metadata does not establish pixel preservation.
- WonderLantern/wonder-lantern-z30 `61c9e381fd8f5fb63ce23187fd9794cdc117d438`: [codec event and first stop-reason observations](https://github.com/WonderLantern/wonder-lantern-z30/blob/61c9e381fd8f5fb63ce23187fd9794cdc117d438/docs/movie-slow-shutter-research.md#L414-L458) distinguish bank release, encoded output and the first latched reason. Here the observed 0x80 belongs to the **upper task**, not a Z30 codec bank. No external address, structure, event identity or patch was reused.

```sh
work/.venv/bin/python -B scripts/check_movie_mode2.py C1.62 'Библиотека старых прошивок/Z6_2_0162.bin' --check-trace
work/.venv/bin/python -B scripts/check_movie_mode2.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --check-trace
```

Use `--trace` instead for the per-build reference fields, or omit both switches for the full diagnostic. Astra independently verified all three cases on both masters. **Supported:** one STOP reaches upper 0x80 and movie teardown. **Refuted:** a nonzero work result requires completed payloads, or writer success is required to reach 0x80.

**[Follow-up below](#movie-worker-pixels):** give the two missing resources their stock initialization. Does the handler then read A's planes and fill any view before the free requests? This is separate from finding an AVC sample. Regression results: STOP, group-size and legacy conditional teardown PASS on both builds; MIPU 16/16 per build. Dependency, repository, graph and CLI smoke checks passed; 45 unit tests passed with both local converters enabled.

<a id="movie-worker-pixels"></a>
## With both resources, does the list worker use A's pixels before free?

**C1.62 PASS; C1.70 PASS** for the negative result below (`static`, `emulated`). In the [previous run](#movie-mode2) both lookups failed. If the missing allocations alone explained the lack of payload, supplying both would produce a CPU access to A or a changed output before slot cleanup. **Refuted in this schedule.** What changed was the work issued and the route through STOP. The CPU programs both devices, but does not touch the watched payloads. DMA and the successful-completion path are **BLOCKED**.

### Resource selection precedes STOP

The [startup slices](../../scripts/movie_worker_resources.py) execute the original common iteration, profile selector and selected profile iteration. The model supplies the profile byte and loop indices, **not** resource records, registry pointers, typed objects or allocation results. Runtime Thumb addresses are C1.62 / C1.70; base `10020000`, hashes as above. Table entries and address pairs below are hexadecimal.

| Resource | Startup iteration | ROM table → record | Stock span and allocation |
| --- | --- | --- | --- |
| Common `0C` | `10302BE2 / 1030341A` | `1197AB38 → 1197B448 / 11993480 → 11993D90` | `CEA00000`, 3 × `49B600`; first object `200B0054` |
| Profile 3 `2D` | `10302C24 / 1030345C` | `1197AE30 → 1197B8F8 / 11993778 → 11994240` | `A6C0D800`, 2 × `FD2000`; first object `200B0438` |

The inspected startup caller (`103243D4 / 10324D48`) passes **2**. The selector (`10302BFE / 10303436`) then picks `1197ACB4 / 119935FC`, where entry `2D` is null. **Profile 3 is an explicit test input**, compatible with the 3840 × 2160 allocation; we have not established when a real recording selects it. Neither resource profile is the movie dispatcher's mode 2.

### One STOP, two devices, no synthetic completion

The [ordered trace](movie-worker-pixels.json) starts before the one owner STOP and ends at movie ACK `0x10`. Each replay keeps A, late B and the original `0x43040200` subscriber. It resumes the waiting tasks through the same upper dispatch and teardown as before. Times are model ticks, not milliseconds.

1. The worker pops `{1,20006400}`. Both typed allocations succeed. The image builder reads slot offsets `+2C/+30` at `102BF010/16 / 102BF3C4/CA`, **addresses**, not the planes. The kernel delivers `42193009` to `103B3820 / 103B457C`. The image task passes a seven-entry job to the IIP worker (`103B6184 / 103B6EE0`). Stores at `103BF528 / 103C02C4` put A's `50C6CC00/514B5300` in `20100564/568` and the `2D` destination `A6C0D800/A73F6800` in `201005A4/5A8`. This is the uncropped slot pair, not the AVC ring's +80 pair.
2. IIP waits indefinitely for mask `4`. Without a channel IRQ the **list worker's separate** mask-1 wait (3000 ticks) expires at 6203. The transform returns 0. The caller at `102B59DE / 102B5D92` proceeds anyway. There is no completed transform and no evidence that `2D` reached `0C`.
3. Packet `42191801` reaches `103C7F7C / 103C8DAC`. Its first attempted view is **index 1**: `0C` pair `CEA00000/CEA38400` (640 × 360) to `56292200`, capacity `12600`. Stores program `24072430/434/440` and `24072004` changes from `80000000` to `80000001`. These are MMIO writes, not output bytes or an AVC sample.
4. The sender waits on mask `10` for up to 5000 ticks. The receiver waits on **the same group**, mask `5` for 1000 ticks. The latter expires first at 7204. Native callbacks `42191806` then `42191803` leave status **2**; only the second sets `10`. The sender's kernel wait returns **0** (awakened), but the operation fails. A real store at `102B41B0 / 102B4564` writes **zero over zero** to view 1's length at `200A217C`. No further view is attempted.
5. The two objects are now on their managers' `+2F2C` lists. The source pool requests frees of `20006470` and `20006400`; the worker then requests a free of its receipt. The model heap declines all three requests. **At the slot free request**, IIP is still parked, bits 0, active mask 1. Bank `+28` still points to packet `C235B32C / C235DF6C` → image job `C235AB9C / C235D7DC` → `+75C = 20006418`. A parked wait's prefilled timeout word is **not** an expiry. This reference establishes neither physical retention nor reuse.
6. Only then does `041B0060` carry work+28 = **0**. Upper `20 → 80` requests common teardown once, movie `2 → 4 → 10`. The list was **not empty**. Writer close returns 1 with the error latch set. No AVC take, AVC encode command, `420C0003` or matching writer sample was observed.

### Controls and limits

- Watch guest reads **and** writes over the 16 MiB A window, both complete resource spans and all `34C800` bytes of the four-view backing. Zero accesses; all four SHA-256 values match at the slot free call. All four lengths remain zero. Inverting just A (`5A → A5`) changes only the source marker and hashes, not the retained trace.
- Profile 2 with common `0C`, or profile 3 omitting common `0C`: exactly one lookup succeeds. The null gate at `102B59CC/CE / 102B5D80/82` skips both submissions, preserves default 1 and restores upper `20 → 40 → 80`, movie `2 → 4 → 8 → 4 → 10`. This narrows the previous association of nonempty A with `40` to the tested result path.
- [Replay](../../scripts/check_movie_worker_pixels.py) inherits the [single-STOP fixture](#movie-mode2), including its model `0F` node, with RAM patterns instead of camera data. Additional model boundaries: empty metadata heap blocks (`1D4` and `108`), packet and list-node space, cache service, task stacks, mailbox storage and task scheduling at the activation boundary. The original kernel creates both mailboxes, transfers their packets and expires waits. MMIO is storage only. No new completion IRQ, file outcome, work result or tail drain is injected.

```sh
work/.venv/bin/python -B scripts/check_movie_worker_pixels.py C1.62 'Библиотека старых прошивок/Z6_2_0162.bin' --check-trace
work/.venv/bin/python -B scripts/check_movie_worker_pixels.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --check-trace
```

Use `--trace` for the retained fields. Astra independently replayed both builds and blocked guest access to the payloads with page permissions. STOP still completed; separate CPU probes after STOP faulted on Y and C reads and a view-1 write on each build. Regressions: previous mode-2 reference unchanged (including empty and writer error), STOP and group controls PASS, MIPU 16/16 per build. Project checks: dependencies, repository, graph, both CLI help checks and 45 unit tests PASS.

**[Follow-up below](#movie-iip-deadline):** separate the IIP timer, actual pixel writes and the view encoder.

<a id="movie-iip-deadline"></a>
## Can the modeled IIP deliver this job before the list worker expires?

**C1.62 PASS; C1.70 PASS** for the controlled replays below (`static`, `emulated`).
The [single-STOP trace](movie-iip-deadline.json) separates three tests:
did the peripheral write the submitted destination, did the original scheduler
complete *that* request, and did the separate view encoder return anything?
A timely IIP callback by itself proves neither of the other two.
**Supported:** the model transforms A and the guest obtains JPEGs 0–2
that change with A. **Refuted:** reaching upper `40` requires that
transformation. **Blocked:** a faithful fourth view of A and hardware
format equivalence.

### Where A and the outputs actually live

Same two master hashes and runtime base `10020000` as above; address pairs
are C1.62 / C1.70, hexadecimal. The [resource setup](#movie-worker-pixels)
is unchanged: **profile 3 is a harness input**. `2D` provides two `FD2000`
chunks; `0C` provides three `49B600` chunks. The first typed objects live in
the modeled metadata heap, *not* at the pixel addresses. The stock allocator
and image builder supply the following descriptors and ports on both builds:

| Source or destination | Descriptor | Y / C start | Pitch × storage rows | Active | Tag |
| --- | --- | --- | --- | --- | --- |
| A (slot `20006400`) | `20006418` | `90C6CC00 / 914B5300` | 3984 × 2176 | 3840 × 2160 at x=128 | 2 |
| Pass 1, `2D` | `200B0438+18` | `A6C0D800 / A73F6800` | 3840 × 2160 | 3840 × 2160 | 1 |
| Pass 2, `0C` | `200B0054+30` | `CEA70800 / CEC6E800` | 1920 × 1088 | 1920 × 1080 | 1 |
| Pass 3, `0C` | `200B0054+14` | `CEA00000 / CEA38400` | 640 × 360 | 640 × 360 | 1 |
| Pass 4, `0C` | `200B0054+4C` | `CEE6C800 / CEE71300` | 160 × 120 | 160 × 120 | 1 |

Every pass uses the preceding row as input. A is a synthetic row/column and
two-lane pattern, with guard columns, not sensor data. Window 5 reads 3968
bytes per source row on pass 1; the 128-column offset is in the scale phase.
The original slot capacity is `C6CC00`, smaller than the 16 MiB watch window.
The only placement change in the DRAM cases is the **initial fixture**
`2C` base, `50000000 → 90000000`, before construction. The guest derives
slot 1, all pointers and MMIO writes. No translation at the ports or bus.

### Data before the model's interrupt

We ran the hash-checked one-shot code from abaeyens/qemu-expeed, main
[`663416a2`](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu):
[`iip_write` and `expeed6_iip_job_done`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_iip.c#L188-L255)
with pixels enabled, the original DMA guard, and
[`iip_out_trace` / `iip_out_run`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/iip_model.c#L628-L879).
The [host adapter](../../scripts/movie_iip_probe.c) replaces QEMU plumbing,
not the renderer: it bridges to the same guest RAM, supplies a virtual clock
and exposes the IRQ level. CPU hooks, model bus callbacks and verifier reads
are separate. The [verifier](../../scripts/movie_iip_model.py) compares the
entire ordered payload bus log and every produced byte against independent
NumPy box sums from pre-transfer RAM and the submitted scale descriptor.
It also checks bytes outside the written portion; no result buffer is seeded
with an expected image.

* **Counterexample:** with the previous fixture addresses
  `50C6CC00/514B5300`, `ev_window` rejects window 5 below `80000000`.
  Pass 1 makes 18 metadata reads, zero payload reads and zero writes. Yet
  the timer publishes the same unit bit. Four callbacks follow; later
  passes consume the original `2D` marker, **not A**.
* **DRAM input:** the path `w6<32<4a<2c<(9)w5` reads 2160 distinct Y and
  1080 distinct C rows (4319 and 2159 reads with repeats). Pass 1 writes
  8,294,400 + 4,147,200 bytes before the unit IRQ. Passes 2 and 3 write
  3,110,400 and 345,600 bytes. The plane hashes at the first view submission
  equal the verified pass-3 output.
* **Limit of the format:** all source/destination format bytes here are 0,
  but window controls change from `09000201` to `09000001`. The tag-1
  allocations have room for full-height C. The pinned resampler uses a
  half-height, interleaved C plane regardless of tag (NV12-like); 4,147,200
  active-capacity C bytes of the first destination retain their marker.
  The same is true of the lower half of each smaller C plane. This verifies
  the model's layout, not a hardware conversion or full-height C.
* **Pass 4:** the pinned signed-32 interpretation of vertical phase
  `7FC48000` (scale descriptor +4 at `C2BC0604 / C2BC07AC`) gives
  +32708.5 rows. All boxes are outside the 360-row
  source. No source pixels are read; 28,800 bytes of Y=0 and C=128 are
  written. This is a real model write, **not** a thumbnail derived from A.
  No alternate sign convention is applied.

### Binding a callback to this submission

The original mailbox handler activates the native task loop. Its seven-entry
request commits both windows and writes `20100960=1` at
`103BEA14 / 103BF7B0`. The active bank `C1D4F5C8 / C1D52048` holds
`+28` packet `C235B32C / C235DF6C` and the list `C2375E08 / C2378A88`.
The scheduler job is `C1D4F940 / C1D523C0`, not the caller's image object
`C235AB9C / C235D7DC`. These addresses repeat. Sequence, observed port
commits, activation, packet, bank clear and the next wait distinguish passes.

After the configuration interrupt, the timer raises raw unit bit `2`
for channel `32`. Stock ISR `103BE7C8 / 103BF564` acknowledges it and
satisfies job mask `4`. Event `421930F1` enters the scheduler. Its write
to `20100004` causes a separate flag interrupt (idle wait mask `2`).
Translation at `103B393C / 103B4698` passes the bank packet to the
`42193009` path. Callback `102B48D6 / 102B4C8A` receives the original
image object and posts bit 1 for the list worker. The bank clears. No
completion message, length, work result, writer outcome or upper mask is supplied.

The original waits request **3000 ticks per pass**. The host advances the
kernel counter at `C18AADF8 / C18AD878` (quantum 1) and dispatches actual
deadline processing. At 3202 the first TCB deadline is 6203. The independent
device clock advances to each timer's due time (+1000 virtual µs); interrupt
delivery and task scheduling are harness choices, **not** a measured rate
or a conversion from ticks to seconds. The ordered trace uses hex numbers;
times here are decimal.

| Schedule | IIP list callback ticks | At slot free request | Views / work+28 / upper (hex) |
| --- | --- | --- | --- |
| `no_irq` and `dram_no_irq` | none; timeout 6203 | active, still references A | all zero / 0 / 20 → 80 |
| `pinned`, low A | 3205, 3208, 3211, 3214 | inactive, no A pixels read | all zero / 0 / 20 → 80 |
| `dram_late` | 6205, after timeout 6203 | inactive, only `2D` changed | all zero / 0 / 20 → 80 |
| `dram_early`, IIP only | 3205, 3208, 3211, 3214 | inactive, both resources changed | all zero / 0 / 20 → 80 |
| `dram_output`, IIP + JPEG | 3205, 3208, 3211, 3214 | inactive, views from modeled passes | see below / 1 / 20 → 40 → 80 |
| `dram_jpeg_only`, JPEG only | none; timeout 6203 | active; JPEG reads unchanged markers | other JPEGs / 1 / 20 → 40 → 80 |

In the late case the host holds the timer until **after** the original
expiry. The same bytes reach `2D` and the bank clears, but the callback
does not undo the wait result `FFCE0000`. No second IIP pass starts.
The caller at `102B59DE / 102B5D92` continues even after transform result 0.
With no JPEG peripheral, the [earlier receiver timeout](#movie-worker-pixels)
still produces status 2. Thus IIP completion alone is neither necessary nor
sufficient for the upper `40` in this fixture.

### The four lengths are JPEG view lengths, not IIP or AVC byte counts

The next stock request `42191801` programs a **different device**. The first
rising GO on `24072404` (bit 14) with `24072004` bit 0 set is at
`103C0206 / 103C0FA2`. We connected the same pin's
[`jpegco_write`, `jpegco_run` and `jpegco_done`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_jpeg.c)
and [`jpeg_model_encode`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/jpeg_model.c).
The model reads one C row per two Y rows, uses the guest quantization tables
and libjpeg-turbo, and emits baseline **4:2:2 JPEG**. The source layout and
encoded sampling are not the same. The four-view storage belongs to the
separate modeled `0F` resource, not to the two scratch resources.

| View | Input descriptor | Destination / capacity | Length field | Final bytes, both devices | JPEG only |
| --- | --- | --- | --- | ---: | ---: |
| 0, 3840 × 2160 | `2D+18` | `56000000 / 292200` | `200A2168` | 2,406,068 | 162,614 |
| 1, 640 × 360 | `0C+14` | `56292200 / 12600` | `200A217C` | 59,199 | 5,114 |
| 2, 1920 × 1080 | `0C+30` | `562A4800 / A4A00` | `200A2190` | 441,918 | 41,114 |
| 3, 160 × 120 | `0C+4C` | `56349200 / 3600` | `200A21A4` | 986 (black) | 989 |

* The dispatch table at `102B58BA / 102B5C6E` maps codes 1, 2, 3, 5 to
  views **1, 2, 3, 0**. Codes 0 and 4 or missing entries can be skipped.
  Report order is **3, 0, 1, 2**. The length belongs at `view+C`; a stale
  tail beyond that count is not another image.
* The device writes first. Its timer publishes `+020` = bytes written,
  `+02C` bit 31 and `+480=08001000`. The host dispatches IRQ `69` to
  the stock binding `103BF97A / 103C0716`. The ISR acknowledges the
  interrupt and reads `24072020` twice on this path. Both stores to
  configuration `+90` (`103BF8E6 / 103C0682` and `103BFAF0 / 103C088C`)
  carry the model's actual byte count, including on clipped attempts.
  On `41051401`, `103C7E52 / 103C8C82` translates configuration `+98`
  (observed 3) to status 0 at output-job `+40` and copies `+90` into
  `+48`. These are **not** the scheduler job or the original image object.
* A device IRQ is not a final view. The receiver reprograms the device
  and waits again. With both devices the four sends take **7, 5, 5, 6**
  starts (23 total). Nine intermediate JPEGs hit the programmed cap
  (`+458 × 512`) and lack EOI, despite the normal unit status. For
  instance, 135,677 bytes become 75,264 on view 1's third attempt.
  The final four are uncut. The adapter checks each transfer and parses
  complete JPEGs; the worker's final length and RAM hash must agree with
  the last model write, not a prior attempt.
* The receiver posts `10` to the sender. The original sender stores
  lengths at `102B41B0 / 102B4564`. The gate at
  `102B593E–44 / 102B5CF2–F8` tests submit success and local result[0]
  (derived from job status), **not the numeric length**. All four happen
  to be nonzero here. In the JPEG-only control 16 starts produce four
  other valid streams from the original markers; the work result is still
  1. No test requires a nonzero length to decide whether to resume.

### Release, result and STOP

At tick 3237 with both devices, typed objects return to the managers'
`+2F2C` lists. Stock insertion at `102CE018 / 102CE3CC` returns slot
`20006400` to pool list `+10`: the node actually points to A and counts
change `(0,0,1) → (1,0,1)`. Cleanup then clears the pool. The model heap
declines free requests for `20006470`, `20006400` and receipt `200A1088`.
No occupied object was handed out again. Without IIP completion the very
same pool return occurs with an active job; it does not prove last use.

Only then does `103CE32A / 103CF15A` deliver `041B0060` to
`1031D5B0 / 1031DF24`. The test at `10326686 / 10326FFA` selects on
`work+28`: 1 adds upper `40` (movie `2 → 4 → 8 → 4 → 10`), 0 skips
it (movie `2 → 4 → 10`). Both reach stage 7 and upper `80` for one
teardown. Writer close returns 1 with the error latch set. A's lane-1
descriptor is discarded, ring[29] cleared unread and B reset in lane 0.
**No AVC sample, successful MOV close, physical DMA or last use is proven.**

### Reproduction and acceptance

[Replay](../../scripts/check_movie_iip_deadline.py) each master separately.
Use the [previous fixture](#movie-worker-pixels) with the original task
activation loop, synthetic stacks and empty packet allocations, explicit
scheduling at kernel waits, IRQ entry rather than a full GIC, and the
peripheral slices above. No second STOP, manual movie events, injected
lengths or success flags. `--trace` emits the retained fields; `order` is
the event ordinal in that continuous run, `now` the guest clock when
sampled, `due_us` the separate virtual device deadline.

**Model patch notices.** The [Y phase](../../patches/iip-663416a2-phase-y.patch)
and [chroma layout](../../patches/iip-663416a2-chroma.patch) changes
(Z6ModKit, 13 December 2026) are for the host model only. Based on
[abaeyens/qemu-expeed, qemu/ at 663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu),
copyright (c) 2026 Arne Baeyens. Both patches retain
[GPL-2.0-or-later](../../patches/COPYING). They are applied to temporary
copies after checking the upstream files; the trace pins the patch bytes.

Place the exact upstream `qemu/` files listed in `movie_iip_model.HASHES`
in `work/vendor/frontend-model-663416a2/` (local only). Build requires
`cc` and libjpeg headers/library (`-ljpeg`). On this arm64 Mac the optional
local `libjpeg.62.4.0.dylib` in the same folder is an existing libjpeg-turbo
3.1.1 binary. The [LP64 declarations](../../scripts/movie_jpeg62.h) apply
**only** to its checked SHA-256. No download, installation or binary is
part of the replay or commit. Codec versions can change bitstream hashes.

```sh
work/.venv/bin/python -B scripts/check_movie_iip_deadline.py C1.62 'Библиотека старых прошивок/Z6_2_0162.bin' --check-trace
work/.venv/bin/python -B scripts/check_movie_iip_deadline.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --check-trace
```

Astra 6.3/xhigh independently replayed both builds. A separate integer reference
matched every modeled plane; inverting only A's active bytes changed
passes 1–3, not 4. In a separate synthetic wrong-channel control, raw 1
did not wake either task; raw 2 and the subsequent idle transition did.
Before slot insertion, all eight final JPEGs from the full runs matched
the last writes. Both Pillow and FFmpeg decoded them; view 3 is uniformly
black. The eight JPEG-only controls also decode, but are solid fills.
The `inverted_active` digest pairs show that complementing only the active
bytes of A changes JPEGs 0–2 (lengths 2,414,358 / 59,901 / 458,692),
not view 3, and changes **none** of the JPEG-only controls. These checks
do not turn an IRQ or a JPEG into a recorded frame.

Regression results: both `--check-trace` runs PASS, including the two
inversions per build. The shared [worker](../../scripts/check_movie_worker_pixels.py)
and [list](../../scripts/movie_mode2_work.py) hooks preserve the previous
worker and mode-2 references on both builds. STOP, group, teardown and MIPU
(16/16 each) PASS. Dependency, tracked-file, graph and CLI checks PASS;
45 unit tests PASS with both local converters. No firmware or modeled
pixel data is committed.

**[Follow-up below](#movie-iip-phase):** identify the numeric field before
changing the pass-4 decoder. The pinned controls above remain reproducible.

<a id="movie-iip-phase"></a>
## Why does pass 4 read no rows at 0x7FC48000?

**C1.62 PASS; C1.70 PASS** (`static`, `emulated`). **Supported:** the
stock Y field is signed bits 30:0 with 16 fractional bits. **Refuted:**
the entire 32-bit word is the coordinate. If the high bit belongs to the
number, toggling it must change the stock reader's result. It does not.
An opt-in Y-only correction restores the rows predicted from the fitted
rectangle. **Open:** physical filter, chroma conversion and hardware
meaning (if any) of preserved bits. The [trace](movie-iip-deadline.json)
adds `vertical_phase` per build; the two original timelines are unchanged.

### Derivation before the model change

[Stock replay](../../scripts/movie_iip_phase_stock.py), same masters,
load base `10020000`. PCs below are runtime hex, C1.62 / C1.70; the trace
also gives file offsets. During one `dram_early` STOP the scaler builder
`102B8350 / 102B8704` receives this geometry. The source, storage and
origin are the descriptors [above](#movie-iip-deadline). Only pass 1
has a nonzero origin (128, 0). The post stage reduces the canvas to the
requested output; the observed width quotient / factor is 1/1, 2/1, 3/2, 4/2.

| Pass | Active input → output | Canvas → fit | Top margin | Step X,Y (hex) | Packed X / Y (hex) | Native Y, rows |
| --- | --- | --- | ---: | --- | --- | ---: |
| 1 | 3840×2160 → 3840×2160 | 3840×2160, no fit | 0 | 10000 | 00800000 / 00000000 | 0 |
| 2 | 3840×2160 → 1920×1080 | 1920×1080, no fit | 0 | 20000 | 00008000 / 00008000 | +0.5 |
| 3 | 1920×1080 → 640×360 | 1280×720, no fit | 0 | 18000 | 00004000 / 00004000 | +0.25 |
| 4 | 640×360 → 160×120 | 320×240 → 320×180 | 30 | 20000 | 00008000 / 7FC48000 | −59.5 |

For the tested downscales and unity, fit off uses the canvas. Fit on
tries `floor(srcH × canvasW / srcW)`; if not below canvasH, it instead
fits width to height. Per axis let S be active source size, O the crop
origin, N the canvas and D the fitted size. For these positive operands:

```text
U = 65536;  margin = floor((N − D)/2);  step = floor(S × U / D)
half = floor((D − 1) × step / 2)         // signed long product, then divide
P = O × U + (S − 1) × U / 2 − half − margin × step
word = (old & 0x80000000) | (P & 0x7fffffff)
Y = ((word & 0x3fffffff) − (word & 0x40000000)) / U
```

The phase is not rounded to whole rows. On pass 4 the measured X/Y half
products are `013F0000 / 00B30000`. Y is `179.5 − 179 − 30×2 = −59.5`;
LR is `FFC48000` **before** `BFI r3,lr,#0,#31` at
`102B8468 / 102B881C`. The old bit 31 is zero: scatter record `10034020`
initializes both words from file offset `2445B40 / 24611A8`, then each
pass sees the previous one's words. X at +0 also uses BFI width 31.
Steps +8/+14 use low 24 bits, +C/+10 clear low 24, and +18 uses two
14-bit sizes at shifts 0 and 16. The untouched bits are not coordinates.

`STRD` at `102B8482 / 102B8836` writes two **32-bit words**: Y at
`C2BC0604 / C2BC07AC` and X step. No direct store of Y to an MMIO port:
`102B9262 / 102B9616` stores the scaler pointer at list+58;
`103BF870 / 103C060C` sends list address `C2BC0620 / C2BC07C8` to
`20100C90` before `20100960=1`. Header `111C0000` maps list+58 to
unit register +54 in `iip_unit_regs_load`; `iip_scale_from_desc` reads
32 bytes there via the pointer. Neither the store width nor the eventual
JPEG determines signedness.

**Independent stock consumer.** A separate caller at `102BD5B2 / 102BD966`
passes the same descriptor (`C2BBFDA8 / C2BBFF50`) to this builder and
then to `102B944A / 102B97FE`. Replaying that slice, skipping only cache
maintenance, gives `7FFFE000 → −8192` in fixed units for 640×180 →
320×240, fit off. The reader loads +4 and executes `SBFX #0,#31` at
`102B9454 / 102B9808`, subtracts from `limit << 16`, and extracts +14
with `SBFX #0,#24`. It uses signed division of `limit×U − P + step − 1`
by step, then aligns up to two or four rows by flag. Replaying pass 4
with limit 360 and flag 0 gives 210. This is **not** the requested height:
that helper is never called on this STOP.

* Separate builder invocations with 640×360 give 0 at unity, +0.5 at
  320×180, −1.5 at 320×182 and −179.5 at 320×360 (last three with fit).
  The last word `7F4C8000` would give **+76.5** as signed 24, although
  signed 24 also explains the original −59.5. Starting only the old phase
  high bits clear/set gives `7FC48000 / FFC48000`, identical native Y.
* 640×360 → 426×240 fits height 239, truncating a one-line gap to top
  margin 0. For 640×352 → 336×240, D=184, step=125373 and
  `183 × 125373 / 2` truncates to 11471629, not 11471630. P=−3480505.
  These are arithmetic probes, not extra movie modes.
* Geometry alone does not distinguish every nearby field width. In
  addition to the instruction and common caller, isolated **word probes**
  compare the native extract to both compiled parsers. `3FC48000` is
  positive (not −59.5 as signed 30); `40000000` and `C0000000` both yield
  −1073741824 in fixed units. No extreme coordinate is submitted as a job.

### Row prediction, bus and JPEG

On a temporary hash-checked copy of qemu-expeed main
[`663416a2`, scaler and box filter](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/iip_model.c#L105-L215),
the [patch](../../patches/iip-663416a2-phase-y.patch) changes **only** the
Y decode. The default bridge still builds the original. X, steps, phase
words, windows, filter, event delivery and JPEG code are unchanged.
The stock reader, patched parser and modulo-based NumPy check agree
on corrected Y; the pinned signed-32 parser starts at +32708.5. Every
center then fails `scaled_span` before the row read. With zero samples
`scaled_plane` emits Y=0, C=128. This is the source of the constant fill.

Independently of either decoder, 640×360 at a width ratio of 4 fits
**160×90**, centered in 160×120. Pixel centers map to
`(j − 15 + 0.5) × 4 − 0.5` in source Y. Test the center against [0,360)
**before** clipping the box: floor the left endpoint and ceil the right,
radius 2. Thus j=15,16,104 read [0,4), [3,8), [355,360); j=14 and 105
read nothing. The model rounds the positive box mean via `(sum+n/2)/n`
(integer division). These are the model's sampling rules, not a sensor claim.

* A separate A pattern codes each group of six lines with left/right Y
  levels and interleaved C levels. The pass-3 control (ratio 3, no bars)
  reads 1,439 Y and 719 C rows with repeats; its 360 Y and 180 C rows are
  individually distinct. Pass 4 goes from **0/0** to **449/223** reads,
  covering Y 0–359 and C 1–179. Every address, output byte and flat-strip
  prediction was checked. On the model's half-height C grid the center
  is `4j − 28.25`; j=7 fails, j=8 reads [1,6), j=52 [177,180).
* FFmpeg decoded the actual JPEG bytes at free request. The labelled
  160×120 JPEG changes from 986 bytes (uniform black) to 7,906 bytes.
  Its active Y rows are **15–104**. Measured left/right levels at rows
  15, 16, 104 are 28/48, 28/82, 218/182. Maximum median errors Y/C
  versus pre-JPEG strips: 1/2 for view 1, 0/1 for view 3 (limit <4.5).
  Different content changes retry count (16 → 15) and free tick (3230 →
  3229), not the four IIP callbacks.
* With the original pattern, passes 1–3 and JPEGs 0–2 are byte-identical
  to the pinned reference. View 3 changes **986 → 7,220 bytes**; inverting
  active A changes all four JPEGs (view 3: 7,241). Astra 6.3/xhigh
  independently verified both builds with an integer area-sum oracle.
  Inverting only Y or only C changes just the corresponding decoded plane.

### Which C rows are active?

Allocation size alone is insufficient. Separate stock Y/C origin helpers
`103A493C,103A4960 / 103A5668,103A568C` on cloned descriptors address
C as `base + x + pitchC × y` for tag 1, versus `floor(y/2)` for tag 2.
The span slice `1026A0A0 / 1026A1DC` uses `(C−Y) + pitchY × storedH`
(tag 2 halves the product). Pitches coincide here. The window builder
`102B8294 / 102B8648` maps tag 1/2 to byte +21 = 0/2, matching controls
`09000001 / 09000201`; data-format byte is 0. These are **descriptor**
contracts: full-height interleaved pairs (4:2:2-like) versus half-height
(4:2:0-like), not proof of hardware filtering or pair order.

| Surface | Active C pairs × rows / pitch bytes | Stored rows | Modeled C write and JPEG read [start,end), hex |
| --- | --- | ---: | --- |
| A | 1920×1080 / 3984 | 1088 | input only; IIP reads 3968 bytes at each pitch, including left guard |
| 1 | 1920×2160 / 3840 | 2160 | A73F6800–A77EB000 |
| 2 | 960×1080 / 1920 | 1088 | CEC6E800–CED6BA00 |
| 3 | 320×360 / 640 | 360 | CEA38400–CEA54600 |
| 4 | 80×120 / 160 | 120 | CEE71300–CEE73880 |

The pinned IIP halves **both** C heights even for tag 1; JPEG reads each
of these rows twice and emits 4:2:2, not evidence for the source layout.
For pass 4 the next 9,600 bytes [CEE73880,CEE75E00) remain unchanged.
Replacing just the lower active halves by `AB` before each modeled pass
changes neither reads nor output hashes, JPEGs or schedule. The missing
half is a **model omission relative to tag 1**, not the eight extra storage
rows of pass 2, nor tag-2 subsampling of A. No writes were widened.

### Timing, checks and limit

Same [scheduler and fixture](#movie-iip-deadline): profile 3, initial
pool base `90000000`, one STOP per case. On the original pattern 23 JPEG
starts, IIP callbacks 3205/3208/3211/3214 before 6203/6206/6209/6212,
A back in the pool before free request at 3237, `041B0060` result 1 and
`20 → 40 → 80`. Late control: expiry 6203, callback 6205, no pass 2,
result 0, `20 → 80`. Kernel wait remains 3000 ticks plus one quantum.
Writer close still returns 1 with the latch set. **No AVC sample,
successful MOV close, physical DMA or hardware last-use claim.**

Use the same local dependencies plus Git for the temporary patch and
FFmpeg (tested 6.0). [Phase replay](../../scripts/check_movie_iip_phase.py)
uses `--trace` to emit one build's `vertical_phase` entry. Addresses and
offsets in `stock` are integers; Q16 values there are signed integer units.

```sh
work/.venv/bin/python -B scripts/check_movie_iip_phase.py C1.62 'Библиотека старых прошивок/Z6_2_0162.bin' --check-trace
work/.venv/bin/python -B scripts/check_movie_iip_phase.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --check-trace
```

Acceptance: both builds PASS in the lead and independent Astra replays,
including all 17 native/parser probes. Per-build regressions PASS for
`check_movie_iip_deadline.py`, `check_movie_worker_pixels.py` and
`check_movie_mode2.py` (same arguments with `--check-trace`), and
`replay_mipu_surface.py` (16/16 each). Dependency, repository, graph
and both CLI checks PASS; 45 unit tests PASS with both local converters.

**[Follow-up below](#movie-iip-chroma):** determine the C row selectors on
both sides of the IIP → JPEG handoff. The Y-only comparison above is retained.

<a id="movie-iip-chroma"></a>
## Which C rows do the movie IIP windows and JPEG request?

**C1.62 PASS; C1.70 PASS** (`static`, `emulated`). **Supported** for this
two-plane, data-format-0 path: one interleaved C row per Y row on the four
outputs, versus one per two Y rows on A. **Refuted:** the unwritten half
is padding or can be fixed by changing the producer alone. Within this
experiment both models use the [same corrected Y phase](#movie-iip-phase).
The [trace](movie-iip-deadline.json) adds only `vertical_chroma`; original
timelines and phase references are preserved.

### Stock code and paired field tests

[Native replay](../../scripts/movie_chroma_stock.py), same two checked masters,
load base `10020000`. Runtime PCs below are C1.62 / C1.70 hex; trace
`stock.addresses` and `stock.offsets` distinguish PCs from file offsets.

* `102BF006 / 102BF3BA` calls `102B8294 / 102B8648` for **each** memory
  window. With a C pointer the descriptor tag selects window byte +21.
  The packer `103BF3AE / 103C014A` inserts its low nibble at **[11:8]**
  in `20100400 + 40×window`; stores at `103BF528 / 103C02C4`.
  Input 5 is `20100540`, output 6 `20100580`. Relative to each port,
  +10/+14 hold byte pitches, +20 the extent, +24/+28 the plane bases.
  Neither pitch nor the direction word is a subsampling denominator.
* `102B4B7C / 102B4F30` builds the JPEG job from the **output** descriptor.
  Its tag determines job byte 0, copied to config +18 by
  `103C819E / 103C8FCE`. `103BFCF4 / 103C0A90` packs
  **`24072000[2:0]`**, stored at `103BFD10 / 103C0AAC`.
  Job +C/+10 → JPEG +410/+414 (pitches), +14/+18 → +430/+434 (bases);
  +418/+41C are input W/H. All four JPEG sources have zero crop.
  These assignments were checked on every GO, not inferred from SOF.

| Same 160×120 descriptor, pitch 160 | IIP +21 / control | JPEG job[0] / config[18] / control | C row for Y y | C rows |
| --- | --- | --- | --- | ---: |
| tag 1, format 0 | 0 / 09000001 | 1 / 1 / 31 | y | 120 |
| tag 2, format 0 | 2 / 09000201 | 2 / 2 / 32 | floor(y/2) | 60 |

Changing only the tag in isolated native builders changes only those
fields. Changing data format 0 → 2 or 5 instead changes IIP byte +22
and bits [18:16] to 1 or 2, not the C code. A missing C pointer selects
6, not the tag-1 case. These are register probes, not submitted jobs.
Changing JPEG shift 0 → 1 halves the output dimensions (+1C/+18) and
changes +400[5:4], not +000. On the STOP retries the initial job byte 1
is zero but current config +56 selects shift 2 or 0. Config +54 supplies
+400[3:2] separately. JPEG sampling factors are an **output** property.

One C row here means W/2 **two-byte pairs**, not W samples of each
component. In stored coordinates for pixel (x,y), the pair starts at
`C + floor(y/v) × pitchC + 2 × floor(x/2)` and Y at
`Y + y × pitchY + x`. Apply crop offsets before indexing. The origin
helpers `103A4960 / 103A568C` give the C addresses for even x and
both even and odd y; the latter are arithmetic probes only. v=1 for
IIP code 0 / JPEG code 1, v=2 for IIP code 2 / JPEG code 2. This
mapping is **not** a universal definition of a tag.

Independent component check: in a separate CPU path the wrapper at
`102C32E4 / 102C3698` with third argument 1 calls `102B49EA / 102B4D9E`.
For tag 1, the luma weights are (77,150,29); the even/odd chroma bytes
use (−43,−85,128) and (128,−107,−20), arithmetic shift 8, bias 128,
then the rounded pair mean. Red/red, blue/blue, green/green and red/blue
give `55 FF / FF 6C / 2B 15 / AA B6` on two successive rows. Thus
**Cb then Cr** in this tag-1 ABI. Tag 2 returns 0 with both planes
untouched. This test stops before cache maintenance, not in the movie
worker. Even Cb / odd Cr on tag-2 A is a **model input assumption**.

### Input, output and consumer footprints

Each pass consumes the previous row of the table. Y and C are separate
8-bit planes with equal byte pitches here. Addresses are hex; dimensions,
counts and pitch are decimal. The last column is the corrected model's
number of **distinct** source C rows at the next consumer.

| Surface | Y / C base | Active Y | Active C pairs × rows | Pitch | IIP input → output v | JPEG view / C rows |
| --- | --- | --- | --- | ---: | --- | --- |
| A | 90C6CC00 / 914B5300 | 3840×2160 at x=128 | 1920×1080 | 3984 | 2 (4:2:0-like input) | no JPEG; pass 1 reads 1080 |
| 1 | A6C0D800 / A73F6800 | 3840×2160 | 1920×2160 | 3840 | 2 → 1 | 0 / 2160 |
| 2 | CEA70800 / CEC6E800 | 1920×1080 | 960×1080 | 1920 | 1 → 1 | 2 / 1080 |
| 3 | CEA00000 / CEA38400 | 640×360 | 320×360 | 640 | 1 → 1 | 1 / 360 |
| 4 | CEE6C800 / CEE71300 | 160×120 | 80×120 | 160 | 1 → 1 | 3 / 120 |

A's window reads 3968 bytes at each pitch, including the 128-byte left
guard; horizontal phase supplies the crop. All outputs have 4:2:2-like
storage. Pass 2 stores 1088 rows but writes only 1080: the last 15,360
bytes of C are alignment. Pass 4 writes **[CEE71300,CEE75E00)**, not
just [CEE71300,CEE73880). Exact write lists, the entire active area and
padding plus 32 bytes beyond it were checked before the consumer ran.

### Why change both model components?

The [opt-in patch](../../patches/iip-663416a2-chroma.patch) is applied
only to temporary hash-checked sources from abaeyens/qemu-expeed main
`663416a2eebf9ea67c6e4fd3bfe5e05606525975`:

1. [`ev_window`, `ev_image` and the resamplers](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/iip_model.c)
   previously discarded the format and halved both C heights. For these
   one-shot modes, propagate the input grid through the scaler, keep
   horizontal pairs, then use the destination window's grid in the final
   resample. Pass 1 repeats each scaled C row twice. This placement of
   conversion uses the existing model filter; it is **not** a discovery
   of hardware interpolation. The model routes through unit 4A but does
   not apply its color arithmetic. The first six words at unit +20 differ
   on pass 1 versus passes 2–4 and are retained, not used as row selectors.
2. [`jpegco_run`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_jpeg.c#L59-L88)
   used the format only for a diagnostic. [`jpeg_model_encode`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/jpeg_model.c#L78-L114)
   read `sy/2` unconditionally. Pass the selector into the source
   lookup **before** JPEG downscaling. The emitted SOF remains 21/11/11.

### Discriminating replays

One fresh STOP per run, same profile-3 and DRAM fixture as
[before](#movie-iip-deadline). Set Y=96; label each input C row r by
`(24 + 5×(r mod 20), 138 + 2×floor(r/20))`. The two non-overlapping
ranges distinguish all 1080 rows and swapped lanes. Compare the bus with
integer boxes derived from active rectangles, all pre-JPEG bytes with
independent reference sums, then JPEG reads and FFmpeg decoded pairs.

* **Old → corrected**, Y fix in both: C writes in rows go from
  1080/540/180/60 to 2160/1080/360/120. C read transactions including
  repeated filter taps go from 2159/1619/719/223 to 2159/3239/1439/449.
  All four Y hashes match. At pass 4 the 160×90 image occupies rows
  15–104. Rows 14 and 105 are neutral (128,128); 15,16,17 and 104 use
  [0,4), [3,8), [7,12), [355,360) and give (47,138), (80,138), (62,140),
  (78,244). The old model instead pairs 14/15 and 104/105. Corrected
  decoded center-column errors are at most one code per component across
  all views, zero on view 3.
* **Change only the first output descriptor tag to 2** before the stock
  window builder (fixture, not a claimed camera mode). No register,
  payload, completion or result override. Window 6 on pass 1 and window
  5 on pass 2 both switch to `09000201`. The first output now writes
  1080 C rows. Pass 2 and JPEG view 0 both read 1080 distinct rows;
  JPEG selects `32`. Later outputs remain full height. View 0 encodes
  **identically** despite different bus addresses, because the two ways
  of repeating the same samples agree.
* **Same full-height surface, same final view-3 registers**, isolated
  model replay in private RAM after STOP. For Y row 1 the old reader
  fetches `CEE71300`, the corrected reader `CEE713A0`. Distinct C rows
  are 60 vs 120. Mean absolute error against the full-height pairs is
  27.238 vs 0 at the sampled column. The corrected JPEG matches the
  continuous run byte-for-byte. Changing only the lower 60 C rows to
  neutral 128 leaves the old JPEG unchanged but changes the corrected
  one. This isolates the consumer error.
* **Timing:** IIP callbacks 3205/3208/3211/3214, deadlines
  6203/6206/6209/6212, unchanged 3000-tick waits plus quantum. The labelled
  cases take 16 JPEG starts; the earlier textured pattern takes 21 instead
  of 23 (free request tick 3235 instead of 3237). On late expiry at 6203
  the callback at 6205 does not start pass 2. Early/late work results
  1/0 give `20 → 40 → 80` / `20 → 80`. Writer close still returns 1
  with the latch set. Neither an AVC sample nor MOV finalization follows.

[Replay](../../scripts/check_movie_chroma.py) with the same local build
dependencies and FFmpeg. Use `--trace` instead to emit one build's
`vertical_chroma` record. `labelled_y_only` preserves the old discrepancy.

```sh
work/.venv/bin/python -B scripts/check_movie_chroma.py C1.62 'Библиотека старых прошивок/Z6_2_0162.bin' --check-trace
work/.venv/bin/python -B scripts/check_movie_chroma.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --check-trace
```

Acceptance PASS on both builds: the lead and Astra 6.3/xhigh independently
replayed the native controls, tag switch, C reads/writes and consumer
counterexample. Five earlier Y-corrected deadline/phase cases per build
(pattern, inversion, labelled, lower-half marker, late) match their saved
records. Worker and mode-2 references and MIPU 16/16 per build PASS.
Project checks: dependencies, repository, graph, both CLI help checks and
45 unit tests with both local converters PASS.

**Remaining color limitation:** the tag-2 component order still needs a
native producer or CPU reader independent of the tag-1 converter. The
physical vertical filter and actual JPEG hardware sampling remain open.

<a id="movie-jpeg-consumer"></a>
## STOP JPEGs: four still views inside Nikon movie metadata

**C1.62 PASS; C1.70 PASS** (13 December 2026, offline). **Supported**
(`static`, `emulated`): the four results feed the private `NCDT` box for
movie `udta`. They are not four file writes or four AVC samples.
**Refuted** in this replay: admission by the FS task, a close callback,
or upper `0x80` establishes a saved movie. **BLOCKED** for a real file,
sample and successful close. No file backend was supplied.

Prediction: if these are distinct views, changing just one valid JPEG
should move exactly that change into one delimited child and the stock
reader should select the corresponding span. If they are video samples,
the report alone is insufficient: require an encoded AVC payload and
a matching sample entry. The two paths have different queues and events.

### What follows the report

[Trace](movie-iip-deadline.json), key `jpeg_consumer`, one fresh session
per case. Step numbers are indices in the original event sequence, **not**
ticks. Addresses below are runtime hex, C1.62 / C1.70, master base
`10020000` (subtract for a file offset). Both masters were hash-checked
individually; the graph below records their digests.

1. With [the corrected model](#movie-iip-chroma), the list worker emits
   `041B0060=1` once. The dispatcher takes the nonzero arm and builds
   `[0,(address,length) × 4]` in **3,0,1,2** order at `20089FB8`.
   Native copies at `1045AAD0 / 1045B9A4` and `1045B4A0 / 1045C374`
   move **36 bytes**, via `C2971F7C / C2974C3C`, to `20086788` on
   upper `40`. These are references, not JPEG data.
2. Before packing, movie `04` requests writer 2; FS `08` runs and
   replies. For index 0 the report consumer calls `1045B6C0 / 1045C594`.
   Slot 5 supplies a separate destination. Pair offsets in the pack
   arguments are `+18,+28,+38,+48`. The stock composer writes an outer
   `NCDT`, `NCHD` with Nikon ID, `NCTG` tags, the four children below,
   and an empty `NCDB` in this fixture.
3. The four large-copy calls reach `103A51F0 / 103A5F1C`. The original
   driver writes count−1, source and destination at `04251070/74/78`,
   starts `11109003` at `+18` and waits on mask 4. **The host bus model**
   reads the indicated byte range and writes the destination. After
   byte comparison it supplies device status 8; the stock channel ISR
   `10295D76 / 10295FA2` acknowledges, calls back and wakes that same
   task. No CPU JPEG loads in this interval. This is not a measurement
   of physical DMA. A host verification read is not a guest access.

| JPEG | Source | Bytes | Copy BL, C1.62 / C1.70 | Payload offset in NCDT | Read request → selector | Observed use |
|---|---|---:|---|---|---|---|
| 3 | `56349200` | 8,197 | `104AEDDE / 104B25DA` | `736` | 2 → 0 | `NCTH`, basic thumbnail, 160×120 |
| 0 | `56000000` | 2,406,068 | `104AED80 / 104B257C` | `2743` | 1 → 1 | `NCVW`, main still preview, 3840×2160 |
| 1 | `56292200` | 62,232 | `104AED22 / 104B251E` | `24DDFF` | 4 → 2 | `NCM1`, large thumbnail, 640×360 |
| 2 | `562A4800` | 453,591 | `104AECAE / 104B24AA` | `25D11F` | 5 → 3 | `NCM2`, Full HD still preview, 1920×1080 |

The offsets are relative to the **RAM box**, not the start of a file.
The resulting 2,931,966 bytes at `84000000` match between builds (SHA-256
`7a42c309e1212a2d55e7fa72b3f60064839d8f4333b640039651adbf8c0e141e`).
An independent box walk verified lengths, order and all four bodies before
publication. FFmpeg decoded all four.

### Independent consumption and provenance

The stock **read side** is a separate RAM replay, not an in-camera
playback event or a file reopened by STOP. Feed the exact box to
`1051FD84 / 105236E0` with a separate non-null context. Absent capacity
returns 1; sufficient capacity returns 0, stores the pointer at `+410`,
and produces `002CBD06 75647461` (big-endian total and `udta`) at `+408`.
Only the reader fixture joins those eight bytes and the box. No I/O
response is supplied. Stock parser `104AD896 / 104B1092`, tag decoder
`104AD80E / 104B100A` and selector `104AD61C / 104B0E18` recover all
four offsets, lengths and dimensions. No SOF-derived dimension is fed
to that reader. A second small-span test executes requests through
`104ADE24 / 104B1620` and actual CPU copies of distinct **non-JPEG**
markers. Renaming NCVW breaks parsing. Static ROM registrations and
call sites independently link operations `90C4` and `920F` to requests
4 and 5. No camera operation ran. This establishes view roles, not which
camera screen displays them.

- **marked:** after verifying all model output, the host changes only
  JPEG2 byte 7 (first 8-bit luma DQT entry 33 → 34). Scan, size,
  descriptors and callback stay untouched. Both decode; 1,465,942
  decoded Y values differ. Exactly **one** packet byte differs:
  `NCM2[7]` at `25D126`, destination `8425D126`. Its new digest is
  recovered through the separate reader. Neither FS outcome changes.
- **format1:** change only the OPEN metadata format byte from 2 to 1,
  not the encoder or JPEGs. At `104F4532 / 104F7E8E` the guest reads
  this byte; the NCM1 and NCM2 writers require nonzero pairs at
  `+B6/B8` and `+BA/BC` of the tag context. The latter becomes 0×0.
  NCM2 is header-only; **no** JPEG2 transfer. Selector 3 instead returns
  NCVW, tagged 1920×1080 even though its actual SOF is still 3840×2160.
  This deliberately mismatched control distinguishes metadata selection
  from image parsing; it is not an observed recording mode.

### File boundary and ownership

**The first break is at OPEN, before STOP.** The fixture supplies
`A:/DCIM/TEST.MOV` at `200087A0`; the same path reaches the original
open adapter as a copy at `C1F2B2B4 / C1F2DD34`. The backend field `C1F2AB18 / C1F2D598` is null, so
the branch at `10534650 / 1053810C` yields −1 at the caller
`10535EA2 / 1053995E`. The wrapper returns 0 at
`104DE692 / 104E1F82` and bypasses container creation. The native
`43060001(1,0)` reply still names logical handle 1. Its FS slot
`C1F2B250 / C1F2DCD0` has **null +2C container**, not an open file.
The ten backing descriptors remain −1 at the checked boundaries.

| Main run, both builds | Observed consequence |
|---|---|
| Steps 517–526, FS 8 | Submission 0. Descriptor 0 lookup misses at `10536290 / 10539D4C`; `43060004(1,0)` wakes writer `20000`. Writer ACK 2 with latch **0**. No evidence of a flush. |
| Before the JPEG copies | Container query with null argument returns 3 at `104DEEBA / 104E27AA`; first error **1** is stored in slot +20 at `104DDC3A / 104E152A`. This is not yet the writer latch. |
| Steps 558–570 | `10491BFE / 10492ACE` publishes `(0,C5AB4D50,84000000,2CBCFE)`. Movie 8 copies the four words via `C1F567B8 / C1F59238`, writer 4 via `C1F56EC8 / C1F59948`. `104DEF7E / 104E286E` submits handle 1 and the same pair; returns **0**. FS receives `20`, not a sample request. The auxiliary word is not a file offset. |
| Steps 571–588 | FS worker `104DDDA4 / 104E1694` calls the udta helper and finalizer `10538A00 / 1053C4BC` with null context. Both return **3**. Transient status 2 then 4 is replaced by the earlier slot error 1 at `104DDEC0 / 104E17B0`. `43060006(1,1)` is observed **before** slot clearing. No CPU read of packed bytes, file write, file offset, confirmed flush or successful close. |
| Writer and teardown | Writer wakes on `80000`, reads 1, latches error at `104A7D22 / 104A8BF2`, yet ACKs 4. The dispatcher reaches upper `80`; movie `10` receives the latch. This is teardown, not success. |

The FS record copies **a pointer and length**, not ownership of four
individual allocations. After movie `10`, stock release at
`10476496 / 1047736A` returns the **type 31** scratch object `200F0040`
via node `200F1000` to `C1DFCFC8 / C1DFFA48`; slot 5 is cleared.
The four JPEGs share **type 0F** backing. Its node `200A2100` is still
linked at manager +20, not the free head +14, through upper repark;
no CPU writes to those links. The modeled count at +28 is zero even
while linked. No later return or exclusive ownership inferred. This
is distinct from the earlier return of A's `20006400` descriptor.

**Controls and remaining model inputs.** `original` retains the earlier
already-recording checkpoint. Slot 5 is absent at `104764F4 / 104773C8`;
same JPEGs, no copies, published pair (0,0). In `unbound` the **same
NCDT as main** is produced, but the omitted OPEN size query leaves the FS
bound 0. Handle 1 fails the signed comparison at `104DF038 / 104E2928`;
both submissions return 1, no FS 8/20, two writer latch stores. All
cases keep `041B0060=1` and upper `20→40→80`. This is a submission
control, not an injected write failure. No run reached a file write to
fault.

The extended bench executes bounded original OPEN copies on a blank
metadata argument, registers tag tables and runs the final allocation
window on one modeled free type-31 node (size `599008`, slot 5 capacity
`500000`). It does **not** replay all of OPEN. Native descriptor-list
initialization and the sizing query `(3,0,0,2)` at `10491938 / 10492808`
set up a ten-slot limit before the writer opener `104A78E6 / 104A87B6`.
DRAM pool `90000000`, profile 3, input pattern, metadata byte 2, memory,
cache boundaries and scheduling remain fixtures.
Each run has one uninterrupted STOP, including real waits, dispatch and
FS replies. No successful I/O, JPEG lengths, writer replies or file were supplied.
Input tag-2 lane order remains a color limitation; the finding uses exact
byte identity, not color.

**[Follow-up below](#avc-output-lane0).** In the JPEG replay only lifecycle notices
`420C0001/2` ran. The [AVC output receiver](#stop-checkpoints) at
`10487C0A / 10488ADA` takes a different path for `420C0003`.
Static only: successful lane-0 enqueue at `10487C78 / 10488B48`
posts **another task's** bit 40, not the upper report event. In states
1/2 the handler tests it at `10487A5C / 1048892C`, enters
`10486DE0 / 10487CB0`, peeks the same queue `C1F563A8 / C1F58E28`
at `10486E0E / 10487CDE` and copies a 3F0-byte bundle. Can one real
completed AVC output be identified there, then distinguished from a
discard and matched to a writer sample? The bundle is not itself proof
of encoded bytes or a container sample.

### Reproduce

[Continuous runner](../../scripts/check_movie_jpeg_consumer.py) ·
[Stock reader and controls](../../scripts/movie_jpeg_consumer.py).
Same local dependencies as the chroma replay. No images or firmware
included in the trace.

```sh
work/.venv/bin/python -B scripts/check_movie_jpeg_consumer.py C1.62 'Библиотека старых прошивок/Z6_2_0162.bin' --check-trace
work/.venv/bin/python -B scripts/check_movie_jpeg_consumer.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --check-trace
```

Astra 6.3/xhigh independently replayed main, marked, unbound and
the original checkpoint on both builds, parsed the boxes, decoded the
four bodies with CoreGraphics and checked callbacks before slot clearing.
Both builds PASS. Chroma, worker-pixels, mode-2 and MIPU (16/16 each)
references PASS. Dependencies, repository, graph, 45 unit tests with
both local converters and both CLI help checks PASS.

<a id="avc-output-lane0"></a>
## AVC output: one group through lane 0 to the movie writer

**C1.62 PASS; C1.70 PASS** (`static`, `emulated`). Does `0x420C0003`
identify just a wake, one picture, or a group? A group should survive a
lane change as one queue entry with the same spans, then yield multiple
sample descriptors. **Supported**: 15 supplied completions produced one
notice, one writer packet and a request for 15 samples. At 14 there was
no notice. **Refuted**: writer acceptance proves storage. FS tried only
sample 0 and returned an error. **BLOCKED on both**: an observed encoder
completion for a known Y/C input, sample storage and successful MOV close.

[Per-build events, pointers, lengths and hashes](avc-output-trace.json) ·
[Source and publication](../../scripts/avc_output_source.py) ·
[Continuous replay and byte checks](../../scripts/check_avc_output.py).
Addresses and masks below are hexadecimal; address pairs are C1.62 /
C1.70. Thumb PCs are runtime addresses (subtract `10020000` for offsets
in the matching EG master, **not** for RAM). The trace and graph pin both
master hashes. The starting checkpoint is `7c1c0d2`.

### Where the model stops and stock code starts

- The existing offline service, movie caller and partial writer OPEN
  supply a 4K/29.97 preset, work areas 0 and 3, RAM, scheduler choices,
  IRQ delivery and lock/cache boundaries. Area 4 is one modeled page at
  `93000000` passed
  to the stock setter. OPEN splits it into two `400`-byte buffers.
  Session `+48` is a 64-bit byte limit supplied **before** OPEN (64 MiB
  in main), not a successful free-space query. The original zero limit
  is a separate control. No JPEG worker is run.
- Include the pre-OPEN initializer at `104A7850 / 104A8720` while the
  writer error is already zero. It calls `104A71A8 / 104A8078` and
  seeds writer `+38` with 1 at `104A71DE / 104A80AE`. As in the
  [metadata replay](#movie-jpeg-consumer), the FS sizing call sets a
  bound of 10. OPEN of `A:/DCIM/TEST.MOV` finds the backend function
  `C1F2AB18 / C1F2D598` null at `10534650 / 1053810C`. Raw result
  **−1**, wrapper 0, `43060001(1,0)`. Logical handle 1 exists; no
  container was created. No error was cleared or operation result supplied.
- One movie STOP and 200 periodic IRQs reach outer 2, inner 5 with the
  [one-shot](#stop-alarm) armed (kernel tick 100, deadline 3101).
  At that point the fixture supplies the **type-4 event, NAL records and
  bytes** to the registered callback at `104A3D74 / 104A4C44`. This is
  the first missing upstream transition, not evidence of hardware output.
  The original workers run from their waits. Neither the output receiver
  nor the writer's packet handler is invoked manually. Observation ends before
  alarm expiry, not at a second STOP or a file close.

### What the codec worker publishes

`vectors()` generates 15 distinct Annex B IDR access units, neutral
3840×2160 pictures with `idr_pic_id` 0…14. These are provenance markers
in a decodable synthetic stream, not Nikon frame numbers or timestamps.
The raw ranges start at `80001000 + i × 8000` in the registered
`80000000` stream area (128 MiB). Each stock allocation at
`104BB61C / 104BF0D8` yields a `C4`-byte descriptor: count followed by
12-byte {type, length, pointer} records. The first has AUD/SPS/PPS/IDR
(types 9/7/8/5, lengths 6/14/8/32,408 bytes), subsequent ones AUD/IDR.
No PTS, DTS or mapping to a bank was established.

The callback copies the descriptor to the result ring, releases the
source at `104BB634 / 104BF0F0` and wakes the inner worker (bit `40`).
The pool flag goes 1 → 0 before each reuse of `C1D4BAFC / C1D4E57C`.
This is **not** a release of the stream bytes. The worker at
`104A39D8 / 104A48A8` emits `420C0002` and stages each record unchanged.
All 15 attempts to pop **input** lane 1 miss. The result ring at
`C1D3F4D0 / C1D41F50` goes from cursors (0,0) to (15,15); staging is
at `C1D47EA8 / C1D4A928`.

The halfword at `C1D3F1D0 / C1D41C50` is 15 in this configuration.
On reaching it, `104A369A / 104A456A` formats the group. At
`104A3800 / 104A46D0`, 486,232 raw bytes fit the 67,500,000-byte
stream limit. The formatter adds `114` (276 decimal) for accounting.
`104A358E / 104A445E` charges 486,508 **before** publication.
The inner worker's `BLX R2` at `104A3AB0 / 104A4980` calls the registered
AVC receiver `10487C0A / 10488ADA` once with `R0=420C0003` and
`R1=C1D4AC9C / C1D4D71C`. It passes a pointer to a group descriptor,
not inline samples. The receiver queues a **copy** of the `3F0` bytes:

| Offset | Observed value or use |
| --- | --- |
| `+0 / +4` | Status 1 / charge 486,508. Neither is the sample length. |
| `+8` | Space for 60 × 16-byte {pointer, size, second pointer, second size}; 15 used, only single spans exercised. |
| `+3C8` | **Member count** 15. This corrects the earlier “zero payload” wording at [the checkpoints](#stop-checkpoints); the receiver tests count, not byte length. |
| `+3CC / +3D0 / +3E0` | Parameter-set flag 1 and separate SPS/PPS span records including start codes (`80001006`, 14 and `80001014`, 8). |

### Three queues and one trace

| Queue object | C1.62 | C1.70 | Lanes; shared capacity × entry bytes |
| --- | --- | --- | --- |
| Y/C inlet | `C1F56384` | `C1F58E04` | 2; 60 × 32 |
| AVC output | `C1F563A8` | `C1F58E28` | 2; 20 × `0x3F0` |
| Movie writer | `C1F56E00` | `C1F59880` | 3; 20 × `0x3F8` |

1. Status 1 at `10487C68 / 10488B38` and nonzero count at
   `10487C6E / 10488B3E` lead to **output lane 0** enqueue
   `10487C78 / 10488B48` → 1, outer bit `40` (not upper STOP `40`).
   Outer dispatch sees `100` then `140` with the lifecycle bit.
   Peek `10486E0E / 10487CDE` → 1; move `10486E5A / 10487D2A`
   changes lane 0 → 1 with slot 0 still busy. The next peek misses.
2. The unsigned check at `10486FB8 / 10487E88` compares the session
   limit with 52,428,800 reserved + 486,508 charged = **52,915,308**.
   `104871A0 / 10488070` calls `104A79C6 / 104A8896`. The writer
   packet starts (0, 0, 486508), with `packet[8:3F4] = bundle[4:3F0]`.
   `+3F4` receives sequence 1; the counter advances by two on admission.
   Writer enqueue `104A79D8 / 104A88A8` and caller return both give 1.
   All source spans still match. Writer bit `10` only wakes it; the
   cyclic IRQ at tick 151 dispatches `100`. `104A6EC2 / 104A7D92`
   moves the packet from writer lane 0 to 2 before the discard test.
3. CPU hooks see **16 bytes read** (two AUD bytes and SPS/PPS bodies)
   and **122 byte stores** in the stream area. Stock code extracts the
   parameter sets to `93000000` (10) and `93000400` (4), repositions
   the first AUD and writes big-endian NAL lengths 2 and 32,404 in
   place. Sample 0 changes from `80001000` / 32,436 to `80001016` /
   32,414. Other starts are unchanged. All 15 now total **486,210**
   bytes. These are referenced, not copied wholesale by the writer.
4. `104A7060 / 104A7F30` submits handle 1, parameter sets and 15
   24-byte descriptors at `C1F567F4 / C1F59274`. FS admission returns
   **0** and writer selection returns **1**. Host readback checks every
   length and NAL, restores Annex B byte-for-byte, and decodes all 15
   pictures before and after the conversion with FFmpeg. These host reads
   are not guest I/O. The trace records each input hash, the packed hash,
   the table and the guest access counts.
5. FS dispatch `2` reaches `104DE434 / 104E1D24` with the same request.
   Slot `+2C` is still null. Parameter setup returns **3**. Only the
   **first** sample descriptor reaches `104DE528 / 104E1E18`:
   (`80001016`, 32414, 1, 0, 0, 0). The zero-context branch at
   `105201B8 / 10523B14` goes to `10520214 / 10523B70` → **3**,
   before a payload read. FS maps the failure to **2**, stores (2,2)
   at slot `+20/+24` and replies `43060002` (handle 1, error 2, 0).
   The missing backend blocks **storage**, not packet admission. No
   sample write, file offset, flush or successful close was observed.
6. Writer `200` pops lane 2. The low bit of `+3F4` at
   `104A676E / 104A763E` selects the registered release callback
   `10487BE4 / 10488AB4` (reason 1). It pops output lane 1. Both
   queue slots are cleared and no longer busy. Inner `20` returns
   the stream credit at `104A3B0A / 104A49DA` (486,508 → 0).
   Writer `1000` then latches error 1 at `104A76DC / 104A85AC`,
   still in state 1. The packed bytes hash identically after release;
   this proves neither exclusive ownership nor physical reuse.

### Discriminating controls on both masters

| Change from main | First difference and outcome |
| --- | --- |
| `empty`: no completions | Identical OPEN and STOP window. No publication or debit. The cyclic writer peek misses; no sample request. |
| `below`: only 14 | All 14 staged, original descriptors released, no formatter, notice or debit yet. Not a claim about a later tail flush. |
| `reject`: first reported VCL type 5 → 0, valid bytes unchanged | The first four-NAL path expects type 1 or 5; `104A3710 / 104A45E0` takes the failure branch. One **all-zero** bundle still travels via `420C0003`. Status 0 skips the count test, sets the receiver latch at `10487C8A / 10488B5A` and posts `1000`. All 15 source descriptors returned; no debit or queue entry. Status 1 with count 0 is static only. |
| `equal`: limit 52,915,308 | Same request, rejection and credit as main. |
| `short`: limit one byte lower; `zero_budget`: original zero | Outer `800` and packet word 0 = 1. Both enqueues still return 1, but `104A6F34 / 104A7E04` discards: selection 0, no payload access or FS request, credit returned. |
| `unseeded`: omit pre-OPEN initializer | Same FS failure. Sequence 0 skips the release callback: writer slot free, output lane 1 still occupied, 486,508 outstanding. A partial checkpoint can look like a leak. |

### Reproduce and next question

With the pinned analysis environment (Python 3.9.6 here) and local
`ffmpeg` (6.0 here), from the project root:

```sh
work/.venv/bin/python -B scripts/check_avc_output.py C1.62 'Библиотека старых прошивок/Z6_2_0162.bin' --check-trace
work/.venv/bin/python -B scripts/check_avc_output.py C1.70 work/analysis/Z6_2_0170/eg1850_mas_01700.bin --check-trace
```

Use `--trace` instead for one build's JSON. Astra 6.3/xhigh independently
replayed all eight cases per build and swapped IDs 2 and 9: the same
permutation reached the sample request. Both builds passed
`check_avc_stop_pending.py`, `check_avc_stop_group.py`,
`check_movie_teardown.py`, `check_movie_mode2.py --check-trace` and
`replay_mipu_surface.py` (16/16 each). Dependency, repository, graph,
45 unit tests with both local converters and both CLI help checks passed.

**Next milestone at this checkpoint** (now [tested below](#movie-file-backend)): let the original writer save the same AVC fixture
through a minimal local backend. Require a live descriptor from OPEN,
stock container creation into slot `+2C`, observable writes, flush and
close results, and independent verification of the MOV sample tables
and media bytes. Keep the missing-backend case. A forced success code
or a movie assembled by a host muxer would not test this path.

**Separate upstream question:** can a specific Y/C bank and generation
be matched to the producer of the type-4 NAL records and stream bytes
without the codec fixture?

<a id="movie-file-backend"></a>
## A verified MOV from the same 15 AVC results

**13 December 2026 · C1.62 PASS · C1.70 PASS · `static`, `emulated`.**
[Trace for both masters](movie-file-trace.json). **Supported:** the original
writer can create and finalize a verifiable MOV from the previous test
stream with a small local file service. **Refuted:** a zero STOP result
and successful close suffice. We got both with a damaged file when only
the segment switch was missing.

### Inputs and scope

Same masters and [hash checks](mipu-avc-frame-identity.md#inputs-and-method)
as above, loaded at `0x10020000`. Code addresses below are runtime addresses.
File positions are **bytes from offset zero**, not guest addresses.
This extends [the no-backend run](#avc-output-lane0); that result remains
valid for its own configuration.

- Unchanged `check_avc_output.vectors()`: 15 synthetic Annex B IDRs,
  486,232 bytes, SHA-256
  `32a2ac93e60a750a35c2766d5476c7c82b0bdf9396f6048c4df426bcdb2554a7`.
  Same 64 MiB limit, 52,428,800-byte reservation and 486,508-byte charge.
  The harness supplies codec records and completions, **not** a hardware
  encoder. A separate input descriptor follows the ordinary first-record
  subscription into mode 2 so that STOP exercises the normal finalizer.
  One input retirement hits and 14 miss. No pixel read is attributed to
  the AVC data. The view resources are absent in this case: the guest
  returns `0x041B0060=1` with four zero lengths. No JPEG is injected.
- The harness supplies RAM, task/IRQ scheduling, list storage, a session
  preset and a local test filename. It models large memory fills/copies
  over the requested ranges, not the physical DMA engine. Workspace 4
  (queried `0xADF800` bytes) starts at `0x93000000`. Its first two 1 KiB
  areas receive parameter sets; the container starts at `0x93000800`.
  Workspace 5 at `0xA0000000` has eleven 8 MiB buffers. A guest buffer
  worker runs on its own saved context when the drain wait requires it.
- The modeled medium supplies **128 KiB alignment**, not header bytes.
  The active media slot provides the limit at `+0x10` and alignment at
  `+0x18` (slot stride `0x20`, selector `+0x48`). The latter is copied into
  OPEN `+0x50` at `10491A3E / 1049290E`, through writer `104A72DE / 104A81AE`,
  FS slot `+0x50` and constructor parameter `+0x38` into context `+0x4D4`.
  At `10537138 / 1053ABF4` the guest computes padding from the actual
  header length, leaving at least 12 bytes for `free`. The earlier blank
  alignment is not usable: for 694 bytes it wraps to `0xFFFFFD4A` on
  this path. The file adapter bounds the test at 64 MiB.

### Which file service is being modeled?

| Original guest boundary | C1.62 | C1.70 |
| --- | --- | --- |
| Initialize six adapters; bind platform callbacks from OPEN `+4` | `105A6D78`; `104A7270` | `105B0950`; `104A8140` |
| Lower OPEN; return to client | `1053463E`; `10535EA2` | `105380FA`; `1053995E` |
| Container creation call; logical slot 1 | `104DE7E0`; `C1F2B250` | `104E20D0`; `C1F2DCD0` |
| Buffered file worker handler | `10760934` | `1076349C` |
| Switch call; sixth adapter | `104DDE3E`; `105346F6` | `104E172E`; `105381B2` |
| Finalizer; return from descriptor close | `10538A00`; `104DDE9E` | `1053C4BC`; `104E178E` |

The original writer copies a six-pointer table. The test implements only
OPEN (`+0`, name and mode 1 → live handle or −1), CLOSE (`+4`), WRITE
(`+0x0C`, handle, pointer, count, actual-count pointer), SEEK (`+0x10`,
handle, 64-bit offset in R2:R3, origin on stack) and SWITCH (`+0x14`).
CLOSE/WRITE/SEEK use 0 for success, −1 on error; the descriptor-close
wrapper converts success to 1. The unused entry at `+8` is null. A host
file descriptor is private, not the guest handle `0x31` or logical slot 1.
The initial workspace is blank: the original creation call returns 0
and installs the context in slot `+0x2C`. The OPEN reply `(1,0)` alone
also occurs in the disabled control.

**Why two extents?** Static registration `10476AF0 / 104779C4` selects
`10476720 / 104775F4` for the sixth operation. It returns the **same**
movie handle on success, while the lower service changes the backing
descriptor. The FS stores the result in slot `+4` and binds it to
context `+0x0C`. A missing operation falls back to the original descriptor.

To check the ordering independently, `movie_extent_probe.py` runs the
stock switch (`104690DC / 10469FB0`) and close (`104682FA / 104691CE`)
on synthetic descriptors, volume geometry and a FAT cache page, with no
I/O hooks. **Separate from STOP**, this probe stops immediately after
the join, before any directory commit. FD 1 becomes `0x81`; FD 2 is
`0x101`, refers to 1 and starts empty. Closing old FD 1 returns
`0x80002002`. Closing 2 links its tail to old head 51 and sets size to
`ceil(new_size / cluster) × cluster + old_size`. At a 131,072-byte cluster
and 177,777 old bytes, prefixes of 131,072 and 131,073 bytes give
308,849 and 439,921. Invalid tail 1 returns `0x88000108` without a FAT
or size update. The join calls are `10467A9E / 10468972`.

In the movie replay the **model** uses real local files for the two
extents. On SWITCH it opens a fresh extent at position zero; on CLOSE
it copies the old extent after the new, already aligned one, closes both
and replaces the private test path. It neither parses atoms nor supplies
header or sample data. The two host `fsync` calls (media before switch,
joined file before close) are logged separately. The guest requested
buffer drains; these extra host checks are not camera flush observations.

### One execution per case, from OPEN through STOP

1. After OPEN, one upper STOP arms the existing delayed path. In that
   window the original callback groups 15 modeled results. `0x420C0003` →
   output lane 0 → writer → FS `0x43060002`. All 15 container submissions
   return 0. The FS reports count 15. The writer and output entries are
   retired and credit returned **before** any host write.
2. On the mode-2 result the upper handler takes `0x40`. Movie `0x04`
   requests writer 2. FS bit 8 drains a provisional `mdat` and the
   486,210 sample bytes. The buffer worker seeks to 0 and writes
   **486,218/486,218** bytes from `0xA0000000`. FS `0x43060004` replies
   `(1,0)` before writer ACK 2.
3. Movie `0x08` requests writer 4. FS bit `0x20` rewinds media and
   patches **8/8** bytes from `0xA0800000`. The sixth operation switches
   backing. The stock finalizer writes **131,072/131,072** bytes from
   `0xA1000000` at position 0 of the new extent. The original code
   constructs `ftyp`, `moov`, AVC configuration, sample tables and `free`.
   Finalizer result 0, actual host close 0 and FS `0x43060006` reply
   `(1,0)` precede writer ACK 4. The upper task handles `0x80`, movie
   `0x04` (no second writer stop) and `0x10`, and returns to idle.
   Phase-10 output is 0. No second manual teardown or injected I/O reply.

### File readback and counterexamples

Both MOVs are **617,290 bytes**, SHA-256
`799f4fe5e8b7a02389fecec51e896fa52770e2ab4cb40fdd34fd3d2d4ebfc37d`.
The independent parser reads the closed file, not the guest tables:

| Box | Position | Size |
| --- | ---: | ---: |
| `ftyp` (QuickTime) | 0 | 24 |
| `moov` | 24 | 670 |
| `free` | 694 | 130,378 |
| `mdat` | 131,072 | 486,218 |

One `avc1` track, Baseline level 5.1, 3840×2160. The `avcC` SPS and
PPS match the fixture (10 and 4 bytes). `stsc`, `stco` and `stsz` give
one chunk of 15 samples: `offset(i) = 131080 + 32414 × i`, zero-based.
`stts` gives DTS = PTS = `1001 × i` at 30,000 ticks/s, duration
15,015 ticks. Track, movie and media durations agree. The only edit starts
at 0 at rate 1; `udta` is empty. `stss` lists only sample 1, even though all test pictures
contain IDRs. Reversing length prefixes and reinserting parameter sets
reproduces each Annex B unit and the IDs 0–14. `ffprobe` agrees on every
offset, size and timestamp; `ffmpeg -xerror` decodes all 15.

| Paired case | Sample / drain / final FS status | Writer error / phase 10 | File |
| --- | --- | --- | --- |
| Main | 0 / 0 / 0 | 0 / 0 | Verified |
| No backend | 2 / 2 / 1 | 1 / 1 | OPEN −1; no file, first sample returns 3 |
| First write through a read-only descriptor of the same file | 0 / 4 / 1 | 1 / 1 | Real `EBADF`, 0 of 486,218; only the 131,072-byte prefix survives |
| Only SWITCH absent | 0 / 0 / 0 | 0 / 0 | 486,218 bytes; the prefix overwrites `mdat`. Parser rejects it. |

On write failure the latch changes at `104A6964 / 104A7834`, and the media
size update returns 5. The later finalizer and local close still return
0. In all four cases the upper handler reaches `0x80`. Neither ACK nor
the normal teardown route establishes file validity.

### Reproduce

From the repository root with the [local master paths](../../README.md#replay-the-movie-path)
and pinned Python environment, `ffmpeg` and `ffprobe` on PATH (6.0 and
4.4 here):

```sh
"$py" scripts/check_movie_file.py C1.62 "$master162" --check-trace --output work/C1.62.MOV
"$py" scripts/check_movie_file.py C1.70 "$master170" --check-trace --output work/C1.70.MOV
"$py" scripts/verify_movie_file.py work/C1.62.MOV
"$py" scripts/verify_movie_file.py work/C1.70.MOV
```

Use `--trace` instead of `--check-trace` for JSON. Only verified outputs
are retained; no private input or MOV is needed by public CI. The public
test recomputes the expected sample hashes from the synthetic input.

Independent Astra acceptance on both builds checked packet and extradata
hashes, every decoded YUV byte (all 128), and a separate swap of inputs
2 and 9. The same swap reached the file and failed original-order
verification despite unchanged decoded pictures. Both builds also passed
the previous eight-case output replay, STOP pending/group, teardown,
mode 2, worker pixels, IIP deadline/phase/chroma, JPEG consumer and MIPU
surface regressions.

**At this checkpoint** the source of the AVC was still open. See the
[separate pixel replay](#avc-pixel-movie) below. This test is not a full filesystem, a recorded camera
clip, a combined JPEG/AVC test or evidence of internal 10-bit N-Log.


<a id="avc-pixel-movie"></a>
## Marked Full HD pixels to a movie, without a supplied AVC stream

**C1.62 PASS · C1.70 PASS — supported in the command-paced model.**
Two independent sessions per build produced **A** and **B**, each a
3,281,917-byte MOV. Changing only active Y in the first submitted
generation changed precisely the expected 220,800 decoded Y bytes.
All other pixels, all 59 subsequent P-skip samples and the packet times
were unchanged. This tests one IDR per session, not 60 fresh images.
[Trace and file hashes](avc-pixel-trace.json) ·
[Runner](../../scripts/check_avc_pixels.py) ·
[Plane and slice checks](../../scripts/avc_pixel_planes.py)

**Prediction.** If the first IDR uses the address programmed at indices
0/1, the central mark in that pair alone must survive the NAL ring,
type-4 callback, framing change and file readback. A different slot, the
model's fallback fill or the previous AVC fixture cannot satisfy the
pixel comparison. Neither successful STOP nor a changed hash suffices.

### Original code and host inputs

Runtime addresses in the EG masters, load base `0x10020000`. Both
[master hashes and input paths](../../README.md#replay-the-movie-path)
are checked separately. No instruction patches, second receiver launch,
direct flag post, supplied NAL descriptors, ready-made AVC, container or
successful file return are used in this path.

| Stock operation | C1.62 | C1.70 |
| --- | --- | --- |
| Preset row copy / ROM source | `105204C6 / 1091AC94` | `10523E22 / 1091D814` |
| Common MMIO store / branch for `+454=2` | `1051B900 / 104BA458` | `1051F25C / 104BDF14` |
| First pause call / picture `+C00=8000` store call | `105A184C / 105A190C` | `105AB424 / 105AB4E4` |
| IRQ 110 entry / H264EV1 task handler | `1051B90C / 1051B8A0` | `1051F268 / 1051F1FC` |
| Status callback / pause after result | `105A1414 / 105A1024` | `105AAFEC / 105AABFC` |
| Type-4 dispatch call / result receiver | `105A1042 / 104A3D74` | `105AAC1A / 104A4C44` |
| Group sender / outer receiver | `104A3AB0 / 10487C0A` | `104A4980 / 10488ADA` |
| Sample request | `104A7060` | `104A7F30` |

The bench selects `(1,5,0)` at session configuration `+66..68` and
provides RAM, scheduler turns, timer expirations, the earlier OPEN and
pool prerequisites and local two-extent storage. Nikon copies preset row
20: 1920×1080 at 120000/1001, ordering field 1, group 60, also seen in
the live codec configuration. The service timer reload is 417082.
This is a compatible **layout and ordering**, not proof of throughput.
In a C1.70 selection probe, `(1,2,0)` instead gave ordering 3 and
presentation positions 2,0,1 per trio, unlike this model's increasing
POC. The shorter `(1,7,0)` case had a 15-result group but its stored
configuration did not decode correctly. Neither probe counts as a pass
for those modes. We did not change SPS bytes to force compatibility.

The [request replay](../../scripts/avc_pixel_request.py) supplies a
28-byte descriptor to the original submitter, not to the MMIO page.
Input `i` (1–60) has a distinct allocation at
`Y = 0x60000000 + (i−1) × 0x400000`, `C = Y + 1920 × 1088`.
Generation 1 uses the existing first-slot object `0x20006400` (pool
lookup key `+0x0C`, descriptor `+0x18`). Subsequent descriptors reuse
a staging address, not the underlying pixel allocations. Crop is zero.
The pitch is 1920 bytes for both planes. The model reads 1080 Y rows and
540 interleaved C rows, not the padded 1088/544. Neutral C=128 does not
identify camera chroma order. A and B have an asymmetric border, row
marks and a ramp; the only edit is inside `[640,1280) × [360,720)`.
This starts **after** pixel production. There is no inferred identity
with the [earlier 4K card series](mipu-avc-frame-identity.md#ev-avc-device).

The first five inputs do not launch the codec. The sixth completes both
groups of three. Guest writes to `0x24070000 + 438/43C` select and
populate pairs `00/01,04/05,08/09,20/21,24/25,28/29` in input order.
`+480=40000780` agrees with pitch `0x780`; `+E10=3C` selects GOP 60.
We check all 120 indexed stores including refills, every dequeue and
the modeled data accesses separately. The original task constructor
and IRQ registration execute against host task/interrupt services.

### Why the pinned model alone stops

The [host adapter](../../scripts/avc_pixel_model.py) SHA-checks Arne
Baeyens' [qemu-expeed H.264 source at 663416a2eebf9ea67c6e4fd3bfe5e05606525975](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_h264.c)
(`2bc03759342dda93cb8a76b722826ebbc44c2b14f91f6176d3c760420db0d4d1`).
It compiles the original core, including `expeed6_h264_write/read`,
`expeed6_h264_sync` and `expeed6_h264_encode_frame`, in a temporary
directory. The [GPL shim](../../scripts/avc_pixel_probe.c) substitutes
host RAM access, timer, IRQ line and C allocation helpers for the QEMU
environment. It is not a full-machine QEMU run.

- **Pin alone: BLOCKED on both.** `+440=3000` lacks bit 0; `+454=2`
  deletes the timer. The worker waits on bit 1 of the group at `C1806FA8`.
  No device timer, IRQ, DMA, frame or media write follows. This refutes
  treating `+454=2` as a picture start.
- **Sync without command gating: rejected on both.** A single modeled
  sync wakes the blocked worker. Nikon writes `+C00=1000` and `+454=1`,
  then waits again. The upstream callback would already emit the IDR
  (`1080` status) before Nikon issues `+C00=8000`. Even its correct
  bytes would not establish the requested command order.
- **Bounded scheduling extension.** Only for the tested `+440=3000`
  sequence, schedule a one-shot at pause, keep encoding off during
  readiness and allow it after the guest picture command. During END
  the following pause would cancel the ending timer; preserve the
  ending one-shot instead. The original core computes every status,
  NAL and transfer. No guest status or result is written by the test.
  The two 1 ms model sync intervals and 8,341,667 ns frame period are
  explicit simulation inputs, not camera measurements or MOV timestamps.

Each of 60 jobs follows `+454=2 → IRQ 80 → +C00=1000 → +454=1 →
IRQ 80 → +C00=8000 → data IRQ`. The IRQ reads `+C28`, acknowledges
`+C30` and wakes the original H264EV1 worker. The data status is
`1080`, with alternating `10000/20000` bits every third AU. A new
periodic service turn, not a direct command write, drives the next
job. The two readiness callbacks transfer no data.

### Byte provenance, STOP and independent checks

1. The core selects `32 × ((k // 3) & 1) + 4 × (k % 3)` and its neighbor
   **only on an IDR**. Here `k=0` reads 2,073,600 bytes at `60000000`
   and 1,036,800 at `601FE000`. The host checks both actual read hashes.
   The 8,160 I_PCM blocks reconstruct the full Y plane; rows 1080–1087
   replicate row 1079 and are cropped in the SPS. All chroma is neutral.
   The other 59 AUs each encode a full-picture skip run with no plane read.
2. The guest programs bank 0 at `80000000` via `+490` (128 MiB at `+494`);
   group limit 67,500,000 bytes. It programs `+498=88000000` and `+49C`
   for another 64 MiB, but the model takes bank 1 from `+474`, which is
   zero. **No second bank or wrap is needed or validated.** Only the first
   4 MiB are mapped for payload; 3,150,861 bytes are written. The first
   AU has AUD/SPS/PPS/IDR lengths 6/16/8/3,149,769 including start codes.
   Subsequent AUs are 18 bytes each. The 16 KiB NAL ring at `908F7000`
   receives 122 eight-byte records, 976 bytes in total. Addresses, sizes,
   type bits, bytes, access bounds and untouched tails are checked.
3. Guest code reads all 976 ring bytes, builds the type-4 objects and
   releases each after copying. Their type is a byte, not the padding in
   the next three bytes. The 60 input retire notices are not individual
   samples. One `0x420C0003` goes through output lane 0 and the writer.
   The first sample begins 24 bytes into the first AU's storage after
   SPS/PPS removal. The writer accounts for 3,151,137 bytes; that is
   neither the AVC payload size nor the MOV length.
4. After the sample reply and credit return, upper STOP requires 135
   periodic turns in this session. A readiness IRQ lets Nikon issue
   `+C00=2000`. END `8080` publishes the bank offset via `+4AC` and
   cancels the alarm before its deadline. This is **not** the older
   alarm-expiry path. The file worker writes 3,150,845 bytes, patches
   the eight-byte `mdat` header and writes the 131,072-byte prefix.
   The host joins the extents and performs its own syncs and real close.
   The [file model limits](#movie-file-backend) still apply.
5. The [reader](../../scripts/verify_movie_file.py) checks QuickTime
   atoms, `avcC` against SPS/PPS, sync and sample tables, then rebuilds
   every Annex B AU from the stored NALs. `ffprobe` confirms offsets,
   lengths and DTS=PTS=1001·k at 120,000 ticks/s (0.5005 s total).
   First sample: offset 131080, length 3149775. All 59 others are 18
   bytes with increasing POC. Strict FFmpeg decoding compares the actual
   Y/U/V bytes for **every** picture. No host encoder or muxer is used.

| Local MOV, identical across builds | SHA-256 |
| --- | --- |
| A | `976f20126d7944590a552cf743d081457f94d7c5f3dc7afc76fb7018245fa9ab` |
| B | `a89d68737119101c19625c68bc44c314740370b4e7ed0b82f6734ae6aa42476c` |

**Reproduce:** use [both commands and dependencies](../../README.md#replay-the-movie-path)
with `--check-trace`. `--trace` prints one build. Keep the two original
15-sample `check_movie_file.py` files as controls: both still match
`799f4fe5e8b7a02389fecec51e896fa52770e2ab4cb40fdd34fd3d2d4ebfc37d`.
The public tests exercise range rejection, slice order, marker isolation
and trace consistency, not either private master. Independent Astra
replay reproduced all four files byte-for-byte; a separate parser
checked the coded blocks, P-skip syntax and 240/240 decoded images.

**Limits and next question.** The SPS still advertises High level 4.0;
the nominal track rate exceeds that level's macroblock rate. These
files test decoded content and container transport, not level compliance,
real-time hardware, bitrate control, actual sensor data or physical
10-bit N-Log. The next experiment tests the second IDR in the same session.

<a id="avc-next-idr"></a>
## Two successive marked IDRs in one open MOV

**C1.62 PASS · C1.70 PASS — supported, `static` and `emulated`.**
Prediction: if the refilled pair is actually read, sample 61 must switch
from A to B. If we leave A there, the file should still decode but fail
the same pixel check at that sample. Both predictions held.
[Per-build trace](avc-next-idr-trace.json) ·
[Replay commands and input hashes](../../README.md#replay-the-movie-path)

### What changed from the single-GOP replay

Run [check_avc_pixels.py](../../scripts/check_avc_pixels.py) with
`--two-gops --check-trace` for each master. The original single-GOP
command, startup controls and [15-sample fixture](#movie-file-backend)
remain independent regressions. Use the same hash-checked
[H.264 core and synchronization adapter](#avc-pixel-movie). No change to
either, the firmware, preset `(1,5,0)`, pitch 1920, timebase, GOP, media
alignment or 64 MiB budget. Supply 120 inputs rather than 60. The one
additional OPEN input is a duration of 2,000 ms, explained below.

Each successful run instantiates the device, AVC service, writer and file
context once. Only the packet observer starts a new window for the second
group. The device counter advances from 0 to 120; no `+440` write sets
bit 0 (the pin's counter reset), and there is no intervening END. The 362
observed IRQs are two readiness signals and one data signal per job plus
two for the sole final END. The model clock is not the track clock.

Runtime PCs in the EG masters at `0x10020000`, not file offsets:

| Observation | C1.62 | C1.70 |
| --- | --- | --- |
| Input submit / queue take | `10486644 / 104A385E` | `10487514 / 104A472E` |
| Indexed MMIO store | `1051B900` | `1051F25C` |
| Type-4 caller / callback | `105A1042 / 104A3D74` | `105AAC1A / 104A4C44` |
| Duration read / compare / discard store | `10486DCA / 10486EB6 / 10486EBC` | `10487C9A / 10487D86 / 10487D8C` |
| Writer gate / sample request | `104A6F34 / 104A7060` | `104A7E04 / 104A7F30` |

### From submit to the second sample group

1. The test allocates 120 disjoint Y/C pairs, 4 MiB apart, below
   `80000000`. No occupied surface is overwritten. The first descriptor
   is at `20006418`; the staging descriptor at `200A7010` is not the
   pixel buffer. Generations 1 and 61 both pass through input ring slot
   29, on different turns. The guest consumes the copied 20-byte records
   during requests 3 and 63 respectively. Other input images are distinct
   flat decoys. All C is 128.
2. The first six submissions populate the indexed pairs. After 55 completed
   AUs the bench submits generation 61. At zero-based job 57 Nikon writes
   its two addresses through `+438/+43C` to indices 0 and 1. Five later
   inputs are still in inlet lane 1 when group one is offered. At job 60
   the concurrent refill is for generations 64–66 in the **other** trio:
   `au.refill` lists those stores, not what the device reads.
3. In `expeed6_h264_encode_frame` the low 12 bits of `+E10` are 60
   (fallback 30 only if zero). A fresh IDR requires `frames % GOP == 0`.
   The pair starts at `32*((frames/3)&1) + 4*(frames%3)` using integer
   division. At frames 0 and 60 the indices are 0/1. Before each fire the
   observer checks the live pair; the actual read callback transfers
   2,073,600 Y and 1,036,800 C bytes. Their hashes, not just the indices,
   must match the submitted content. P-skip reads neither plane.

| Zero-based job | Generation | Y / C read | AVC bank / NAL ring | MOV sample / offset | PTS = DTS |
| --- | --- | --- | --- | --- | --- |
| 0 | 1 (A) | `60000000 / 601FE000` | `80000000 / 908F7000` | 1 / 131080 | 0 |
| 60 | 61 (B) | `6F000000 / 6F1FE000` | `8030140D / 908F73D0` | 61 / 3281917 | 60060 |

4. The two 3,149,799-byte IDR AUs include AUD, SPS, PPS and I_PCM.
   `idr_pic_id` is 0 then 1; POC restarts at 0 and advances by 2 to 118
   in each GOP. We check all 8,160 coded blocks per IDR, including cropped
   rows, and all 118 full-picture skips. The first bank is 128 MiB at
   `80000000`, confirmed against the guest on each build before mapping
   8 MiB instead of 4. The device writes 6,301,722 bytes there and 244
   records (1,952 bytes) in the 16 KiB NAL ring. No second bank, wrap or
   write into either guarded tail. The guest reads all 1,952 bytes and
   releases 120 callback objects. These releases are not sample writes.
5. After 60 and 120 retire notices the original code publishes
   `0x420C0003`, once per group. Output and writer lane 0 use slots 0
   then 1. Both return credit (sequences 1 and 3). The writer strips
   24 bytes of in-band SPS/PPS at **both** IDRs. Only the first request
   supplies parameters. In the second FS mailbox the four old words
   remain but their valid bit is zero. There is one parameter call and
   two successful 60-sample requests for the same container. After the
   second reply a single upper STOP reaches the driver on the first
   periodic turn, then `+C00=2000` and `8080` cancel the alarm. One
   finalization, extent join and real local close follow.

### Duration control and negative image test

**Zero duration retained from #23: second group rejected.** With
`config+58` (hex) selecting mode 0, the outer task reads the word at
`+5C` and compares that value plus 1,000 to elapsed milliseconds.
The cumulative sample counts 60 and 120 give 500 and 1,001 ms at the
selected rate. At zero, the first passes but `1001 >= 1000` sets the
discard word at state `+6C`. The second offer still fits the byte budget
(58,731,074 of 67,108,864) and reaches the writer. Its flag is 1,
selection returns 0, and there is no second sample request. The inner
task has already issued END before that outer comparison; we do **not**
attribute the earlier END to the later store. This control stops at
credit return, not a claimed closed file. The same 120 AU hashes are
present. Setting only the input duration to 2,000 before OPEN makes the
observed threshold 3,000 ms; both flags are zero. No gate, error, STOP
timer or return value is patched.

**A→A:** keep the same new buffer and addresses but put A in generation
61. Both IDRs and all timings remain valid. Of the 120 submitted images,
encoded AUs and stored samples only index 60 differs between runs. On
decode the change propagates through all 59 repeats. The A→A file passes
its own 120-picture readback and closes successfully. Reopening it against
the A→B expectation raises `PixelMismatch(60)`. For A→B, 220,800 active
Y values change inside the mark and none outside.

Each delivered MOV is 6,432,754 bytes; SHA-256
`8af6c7beeed3ff3c05f25683e177d4ccea1cd26f71062e4403cea1f8cfe2c247`.
The [reader](../../scripts/verify_movie_file.py) checks one `avcC`,
two chunks, `stss=[1,61]`, `stts=[(120,1001)]`, all offsets and sizes,
and reconstructs all Annex B units. PTS and DTS are `1001*i` on a
120,000 Hz track (1.001 s). Independent Astra replay on both masters
matched the files byte for byte. A separate parser joined the actual
DMA reads, NAL records and MOV; FFmpeg matched 480/480 pictures across
the two A→B and two A→A runs. Public tests use only the sanitized
trace and synthetic comparisons; firmware replays are local.

**Limit:** these are supplied memory generations, not exposures. The
single-GOP limits on chroma order, SPS level, real-time encoding and
physical N-Log still apply. Next: can an upstream Full HD producer fill
and hand off these planes with their content and lifetime verified?


<a id="avc-producer"></a>

### Full HD: live IIP writes the planes consumed by AVC

13 December 2026 · **C1.62 PASS · C1.70 PASS** · static + emulated.
[Per-build trace, controls and hashes](avc-producer-trace.json) ·
[Configuration](../../scripts/avc_producer_config.py) ·
[Pool and device](../../scripts/avc_producer_stream.py) ·
[Replay](../../scripts/check_avc_producer.py)

**Question.** Can we move the marked input upstream of the
[two-GOP recording](#avc-next-idr), without copying it into AVC buffers?
Prediction: the last producer must write the same two ranges the encoder
reads. A change at its input must survive both IDRs. Repeating an event
without the writes must fail the freshness test even if the guest accepts
the descriptor.

**Supported in the model.** The immediate producer is the live IIP card
output, not a direct MIPU write into AVC memory. The test starts at an
input in DRAM. It does **not** show who populated that input on a camera.
One guest session on each build produced a 6,432,754-byte MOV, identical
to the earlier supplied-plane A→B file. That equality checks the result,
not the route: the route is verified by the bus and queue observations.

#### Which Full HD configuration?

The [earlier card experiment](mipu-avc-frame-identity.md#ev-card-submit)
used mode `0x12`, a different graph and a one-shot request. We did not
reuse its gate, addresses or geometry. All PCs below are EG master runtime
addresses, load base `0x10020000`. [Master and package hashes](../../work/analysis/version_comparison.json).

| Landmark | C1.62 | C1.70 |
| --- | --- | --- |
| Snapshot filter / AVC property mapper | `10354C54 / 10458F5A` | `10355B90 / 10459E2E` |
| Mode 6 pool branch / card backing lookup | `102669A8 / 102669E4` | `10266AE4 / 10266B20` |
| Card pool / selected graph (RAM) | `C235BFD0 / C2BAF628` | `C235EC10 / C2BAF7D4` |
| Stream initialization / start | `10265BCC / 10265D86` | `10265D08 / 10265EC2` |
| AUX worker / IIP ring store | `103B64C6 / 103BEB38` | `103B7222 / 103BF8D4` |
| Four-row refill gate test / publish | `1026A31A / 102BECBC` | `1026A456 / 102BF070` |
| Card call / AVC submit | `1026B0F6 / 10486644` | `1026B232 / 10487514` |

A raw rate value is **not** an encoder rate index. With dimension
`0x161E=1` and rate `0x1620=0` the original AVC mapper and normalizers
select `(1,5,0)`, 120000/1001, 60 pictures. Raw 1 selects 100 fps.
Raw 5 selects 25 fps, **not** 119.88. On the producer side the family-1
snapshot filter clears bit 2 of `CFG+AC` for raw 0. The mode and job
selectors return **6 and 9**. Bypassing the filter would select 7 and 9.
An exploratory mode-7 file also decoded correctly, but used a different
input (pitch 3024); it is not the accepted configuration.

The mapper is a separate control on the same master. The harness supplies
property snapshots (including AVC quality switch 1 and valid byte),
`CFG+4D4..6 = 0,1,0`, height 1080 and the matched preset at OPEN. It
does not run a menu event through OPEN. Other fixtures include RAM bases,
frame numbers/eligibility, display and tile metadata, initial task state
and services for allocation, locks, mailbox delivery and scheduling.

#### Native descriptors, live rows and actual byte ranges

| | IIP input, W8 | IIP output, W1 → AVC |
| --- | --- | --- |
| Object | `frame+94` → `20000100` | `frame+A8` → card slot; submit points to slot`+18` |
| Tag / format bytes | 2 / 0 | 2 / 0 |
| Stored; active; crop fields | 2012×1130; 2012×1130; (4,4) | 1920×1088; 1920×1080; (0,0) |
| Y/C pitch; C offset from Y | 2016; `22C2C0` | 1920; `1FFE00`, not the former fixture's `1FE000` |
| Y/C bases | `97000000 / 9722C2C0` | selected by the native pool, examples below |
| Observed access per tick | 1080 Y + 540 C reads | 1080 Y + 540 C writes |

The fixture supplies resource `0x2C` backing at `CE000000`. The original
constructor computes `339800` bytes per slot, capacity 240, initially
30 descriptors. The replay maps the first 120 slots; the largest used
index is 79. Both windows commit control `09000201`, offsets 0/0 and
the extents above. Each live ring row starts at IIP
`20102200 + 40*(zero_based_tick % 8)` (hex); `+04` holds W1 Y, `+20`
holds W8 Y. C uses the window's relative address register, not a second
base in the row. The descriptor crop fields are not an observed byte
offset. The pinned evaluator's `fit_view` takes the top-left 1920×1080
here. This is a model observation, not a claim about physical filtering.

For each plane, row `j` reads exactly 1920 bytes at `input + 2016*j`,
then writes 1920 bytes at `output + 1920*j`, starting at row 0. Active
outputs are half-open `[Y,Y+1FA400)` and `[C,C+FD200)`. In this model C
is a byte-interleaved half-height plane; neutral C cannot resolve component
order. Marked A/B and 118 distinct decoys are supplied **only** at W8.
Input padding is `F1`. Each new destination begins entirely `ED`, once.
On reuse we check the prior digest instead of repainting it. Every
transfer, payload, gap and tail is checked. No `Planes.supply`, second
submit, host pixel copy, direct AVC register fill or host muxer.

#### Observed order and ownership

1. Original acquisition rotates `pool+10` and stores a slot at `frame+A8`.
   The separate `+70` list accumulates four pointers; `+50` is empty at
   the measured batch boundaries. The native initializer takes the four
   via `input_job+738` and sends `42193081`. Its receiver activates AUX
   command 4; the worker posts bit 2. A second native caller sends
   `42193083`, command 1; the caller wakes on `20`. The guest programs
   `IIP+2000=121` and `+2608=3`. We deliver emitted packets at the OS
   boundary (queue handle 0 in this checkpoint), not via a booted kernel.
2. The harness selects live task windows, including the guarded tail of
   node 62 and construction of node 77 (lane 5, entry 2). The native
   worker parks **before** the live tick on mask `82000000`, mode 1,
   timeout 1000 ticks. The pending startup IRQ `(1,0,0)` does not wake
   it. The model executes `w1<35<48<2d<(10000000)w8` and finishes the
   writes before raising status `(0,0,7BC)`, or `7FC` every fourth tick.
   The original IRQ path sets `02000000`; the worker resumes and submits
   the actual descriptor. Every fourth IRQ arms the refill field
   (`C18643D4 / C186484C`); the native tail consumes it and alternates
   banks 29 times. No host write to the gate. The host chooses runnable
   slices and tick cadence, not a sensor clock. This is not a universal
   producer/queue ordering rule.
3. Enqueue returns 1 for all 120. The original cyclic service and driver
   load six indexed pairs and refill them. Both IDRs enter ring slot 29,
   dequeue during requests 3/63 and reach register pair 0/1 before
   pictures 1/61. B is already submitted after 55 completed pictures,
   **before** the writer receives group one.

| Generation | Slot / submitted descriptor | W1 Y / C = AVC reads | MOV sample / PTS |
| --- | --- | --- | --- |
| A, 1 | `20032D18 / 20032D30` | `CE000000 / CE1FFE00` | 1 / 0 |
| B, 61 | `200340C8 / 200340E0` | `D711B800 / D731B600` | 61 / 60060 |

4. The pinned AVC core reads 2,073,600 Y and 1,036,800 C bytes for each
   IDR. All four hashes match the produced planes. P-skip does not read
   a new image. The guest dispatches device completions and two
   `420C0003` groups. With the unchanged 2,000 ms OPEN input and 64 MiB
   budget the writer creates and closes one MOV. The reader reconstructs
   all 120 AUs and verifies sample tables and times (DTS=PTS=1001·i,
   timescale 120000). FFmpeg matches all pixels: 60 A, 60 B.
5. The first-record subscriber reserves A via `43040200` on `pool+30`.
   B stays in rotation. Neither IDR backing is overwritten in this run.
   The other 40 reuses on 80 distinct slots occur at least 23 completed
   pictures after the prior job. That is observed separation, not a
   firmware exclusion guarantee. STOP returns the reservation
   `(179,1,0) → (180,0,0)` for lists `+10/+30/+70`, then drains them.
   Of 180 slot-free requests, A and B are numbers 1 and 41. The heap
   registry does not own these test addresses; a request is not an
   observed physical free. AVC callback objects are separate.

#### Counterexamples and scoped model change

| Control (both builds) | Native decision | Freshness result |
| --- | --- | --- |
| Low backing `50000000` outside the model's DRAM test | Same wake and accepted submit 1 | No image I/O; generation 1 is still poison |
| Repeat observed status 30 at 31, no device tick | Same wake and accepted submit 1 | No writes; slot 1 still contains generation 2 |
| Original live cache, same phase/C fixes | Same wake and accepted submit 1 | First reuse, 31: traced but not rendered; same stale generation 2 |

The last two match the positive run through 30. At 31 the source bytes,
target, status and submit agree; the positive run writes 1,620 rows and
the controls write none. The controls end after queue acceptance, not
at a claimed movie close. **Refuted:** a wake and accepted descriptor
establish freshness.

In [abaeyens/qemu-expeed `663416a2`, `iip_lv_outputs`](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_iip.c),
without developed MIPU data the generation key stays zero. A reused
address and geometry can suppress a real new DRAM row. A cache miss
during the extra scan of encoder slots can also repaint a noncurrent
row. The [opt-in patch](../../patches/iip-663416a2-live-row.patch)
evaluates the scheduled memory row once and skips speculative rows
only in this no-stream, no-developed-frame case. Stream logic and the
guest are unchanged. The patch (Z6ModKit, 13 December 2026) is based on
Arne Baeyens' 2026 code, [GPL-2.0-or-later](../../patches/COPYING).
All three IIP patches apply to hash-checked temporary copies.

#### Reproduce

Use the [local masters and tools](../../README.md#replay-the-movie-path).
In `work/vendor/frontend-model-663416a2/` provide the
[IIP/JPEG sources and dependencies](#movie-iip-deadline) plus
`expeed6_h264.c` from the same pin. No download is performed.

```sh
"$py" scripts/check_avc_producer.py C1.62 "$master162" --check-trace --output work/avc-upstream-producer
"$py" scripts/check_avc_producer.py C1.70 "$master170" --check-trace --output work/avc-upstream-producer
```

`--trace` prints one build. The local `C1.62-producer.MOV` and
`C1.70-producer.MOV` both hash to
`8af6c7beeed3ff3c05f25683e177d4ccea1cd26f71062e4403cea1f8cfe2c247`.
Independent Astra replay disabled synthetic submit and supply, observed
194,400 input and 194,400 output rows per build, reconstructed 244 NAL
records per file and decoded 240/240 pictures across both. The new
public tests check sanitized traces and the byte/transfer oracle, not
Nikon firmware. The #22–24 MOV controls, mode-2 worker, IIP deadline,
phase, chroma and JPEG consumer traces also replayed on both masters.

**Follow-up:** [Mode-6 W8 source and crop](#avc-w8-source).

<a id="avc-w8-source"></a>

### Mode 6: MIPU writes the W8 input to the live IIP

14 December 2026 · **C1.62 PASS · C1.70 PASS** · static + emulated.
[Per-build evidence](avc-w8-source.json) ·
[Owner](../../scripts/avc_w8_owner.py) ·
[MIPU](../../scripts/avc_w8_mipu.py) ·
[Bus adapter](../../scripts/avc_w8_probe.c) ·
[Crop isolation](../../scripts/avc_w8_crop.py) ·
[Replay](../../scripts/check_avc_w8.py)

**Supported in this replay.** Instead of supplying the W8 object and
pixels as in [the previous control](#avc-producer), start with empty
lists, an unset handle and a null `frame+0x94`. Predict that MIPU will
write the actual W8 ranges and that changing just one origin field in
its request will move the corresponding image axis without changing IIP
offsets. Both predictions held. **Refuted:** a new FRAME_DONE and an
accepted submission imply new pixels.

#### Nikon: allocate, publish, configure

Both EG masters are checked against the hashes below; addresses are
runtime hex (subtract `10020000` for module file offsets, not for RAM or
MMIO). These are executed task windows, not a boot or a menu replay.

| Site | C1.62 | C1.70 |
| --- | --- | --- |
| Profile 2 resource 1A record / pool | 1197AC84 / C235BE00 | 119935CC / C235EA40 |
| Mode-6 reserve / build pool | 102669A8 / 10266BC4 | 10266AE4 / 10266D00 |
| Descriptor callback / indexed backing lookup | 10308344 / 10299F4E | 10308B7C / 1029A17A |
| Surface constructor / origin table | 10307E58 / 11979F60 | 10308690 / 119928A8 |
| Stores to object +26/+28 | 103080C0 / 103080C4 | 103088F8 / 103088FC |
| STR.W r0,[r4,#0x94] / static alternative | 10264412 / 102643FA | 1026454E / 10264536 |
| MIPU / IIP copy paths | 10265066 / 10264BC0 | 102651A2 / 10264CFC |
| MIPU X / Y register stores | 1036C49C / 1036C48C | 1036CC98 / 1036CC88 |
| Channel 0 START / refill predicate | 1036B90C / 10269E98 | 1036C108 / 10269FD4 |

- With movie fields (0,1,0), mode 6, job 9 and **profile 2 supplied**,
  the original selector, registration and reservation produce handle
  `001A0000` and two `01339800`-byte spans. Profile 3 changes the backing.
  Omitting registration leaves reserve=0, no handle or object, and the
  static path yields null. No replacement pointer is installed.
- The guest takes the head of pool+10 and replenishes it. The 120 stores
  publish 120 distinct 0x68-byte objects (+4 allocation record, +8 index,
  +18 descriptor, +2C/+30 plane bases), **not** 120 allocations of pixels.
  Indices 0/1 alternate. Y/C pairs `FD861800/FDA8DAC0` and
  `FEB9B000/FEDC72C0` recur even in the initial four, before DMA.
  Tag 2, format 0 here: 2012×1130, byte pitches 2016, C at Y+22C2C0,
  565 interleaved rows of 2012 active bytes. Neutral C cannot identify
  component order.
- Independent queues: pool+70 → MIPU request+1AC+i×68; pool+90 → IIP
  input+18+i×68 (hex offsets). Compare every copied object. Consuming
  one list does not consume the other or establish release of the pixels.
  `42190802` runs the native config worker with peer `42190810` and its
  SET/WAIT reply. After AUX, `42190803` leads to one START:
  `20380010←1`, `20380008←1`. The host does not issue START.

#### Crop and actual data transfers

Guest stores relative to `20380000`: +A0=3, +300=2, +48 packs
2020×1138, +30C=3040, +310..31C point at four packed RAW12 inputs
(`94000000`, step 4 MiB). +488/+498 hold the Y/C vectors, +4C8=2016.
Request +1D2/+1D4 become +40C=(width<<16)|x=`07DC0004` and
+400=(y<<16)|height=`0004046A`. These are **RAW columns and rows**,
not byte offsets to add to W8. The model fetches whole rows 4..1133
from RAW_ADDR0 (`94000000`, the first of four slots), then selects columns
4..2015. The coordinate target has independent row/column marks,
constant within each 2×2 Bayer cell. Compare packed RAW, both active
planes and row padding against an independent calculation.

`zero_x` and `zero_y` change only one halfword of the first **MIPU
request copy** before serialization. Each moves the expected axis,
already visible at submission 1. In a separate supplied-W8 diagnostic
(not the MOV path), changing just the descriptor origin leaves the
182 IIP stores, 282 command reads and both plane origins unchanged;
moving the image marks is detectable. Standalone guest address helpers
would add `1F84` to Y and `0FC4` to C; these are not the measured reads.
No second crop or IIP coordinate patch. The fixture has a 1×1 grid;
the model does not read the tile. Physical interpolation is not tested.

| Model callback | Observed transactions before the next IIP read |
| --- | --- |
| Job | FE fills four RAW slots. MIPU develops pair 0 (1130 Y + 565 C rows); pair 1 remains poison. A separate RAW read develops the retained live view. |
| Stream 1 | Writes both pairs from retained A, 3390 rows. |
| 2–60 | No new upstream transfers. IIP reads A. |
| 61 | New scene B **and** simulated gain 1→0.5 change the FE key. Four RAW writes, 1130 RAW row reads, both pairs written from generation 2 after read 60 and before read 61. |
| 62–120 | No new upstream transfers. IIP reads B. |

The pinned `mipu_stream_tick` posts `1000` and asserts its line **before**
redevelop/output. The bench delivers the guest IRQ when the callback
returns. First writes see status 0, 1000, 1000 for job, tick 1 and tick
61. This ordering is not a hardware fence. The IIP peer borrows the
actual `expeed6_mipu_lv_develop` view (1080 successful queries), but the
selected input is DRAM: each tick reads 1080 Y + 540 C rows, 1920
bytes at base + 2016×row, and writes W1 at pitch 1920. No intervening
host copy, supply of active W8 bytes or fabricated AVC.

**Freshness control.** With scene B but gain held at 1, scene bytes
alone do not invalidate the FE key. Tick 61 increments the native
counter to 61 with zero new upstream I/O. Generation stays 1. IIP
writes 1620 rows of A; submit returns 1. The content check rejects it
there, not as a claimed second encoded image.

**Cache counterexample.** The previous patch covered no available MIPU
develop. With a real peer, the first unchanged hit at 31 skips the
transfer; allow 15 such hits only in this diagnostic. On generation 2
at 61, the encoder scan attempts 6480 extra writes to W1 inputs 57–60
while only 55 jobs have finished. The guard blocks the first at
`D6435800` (scheduled `D711B800`) and all others; no corruption claimed.
[The incremental patch](../../patches/iip-663416a2-w8-row.patch)
restricts the developed, non-stream W8→W1 case to the scheduled ring
row, leaving other developed paths alone. The Python device factory
also forwards `live_row`; a separate test checks both settings.

#### File, ownership and limits

Both IDRs use W8 pair 0, objects `201F0360` and `201F2380`, different
develop generations. The encoder reads W1 slots 0 and 45 (`CE000000`
and `D711B800`). Scheduled W1 reuse follows completion of the previous
job. One OPEN (2000 ms input, **not** file duration), two groups of 60,
one STOP and close. Check the original writer's offsets, sizes, AVC
bytes, order, PTS/DTS (1001/120000 s step; sync samples 1 and 61 at
0 and 60060), and all 120 decoded pictures against A×60 then B×60.
The 118 P-skip pictures are repeats. Each MOV lasts 1.001 s and is
6,432,754 bytes, SHA-256
`3811fa1dfd28569be88e4630ba0a9fb47d6fcdc3a049f82d6c9dad50b2e24753`.
Independent Astra replay on each build checked the guest stores,
START, crop and negative cases, NALs, timestamps and decoded frame
hashes against the grid and observed surfaces.

**First remaining ownership gap.** Only four MIPU descriptors were
taken. The IRQ sees `0x1000`, not bit 10 (`0x400`). The guest tests
`r6 << 21` at `102647EE/1026492A` and skips the store of 1 at
`102647F4/10264930`; handler context+8C stays zero. Sampling the
guest refill predicate at each fourth tick
returns zero 30/30 times. At STOP, +70 has 116 pending, +90 none.
The two W8 spans were reused without crossing a pending IIP read in
this schedule; this is **not** retirement of the pending descriptors.
See [MIPU refill and release](#avc-w8-refill) for the full worker and conditional bank tests.

**Reproduction.** Use the [previous setup](#avc-producer), plus the
FE, sensor and MIPU files in `MODEL_HASHES` in
[the frontend check](../../scripts/check_frontend_model_writer.py)
(except `expeed6_sif.c`), in the same local model directory.
[Arne Baeyens, qemu-expeed, pin 663416a2](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
(GPL-2.0-or-later): the adapter compiles the original FE, MIPU job,
stream and memory operations locally. The IIP changes apply to temporary
sources only. No firmware or external source bundle in this repository.

```sh
"$py" scripts/check_avc_w8.py C1.62 "$master162" --check-trace --output work/avc-w8-source
"$py" scripts/check_avc_w8.py C1.70 "$master170" --check-trace --output work/avc-w8-source
```

`--trace` prints one build. The outputs are `C1.62-w8.MOV` and
`C1.70-w8.MOV`. The earlier file, one- and two-GOP, supplied-W8 and
preview replays passed separately on both masters, as did the 16-case
MIPU surface replay per build. Public checks cover the saved trace,
coordinate and address controls and factory forwarding; they do not
execute Nikon code. The bench supplies heap and
uncontended locks, powered state, scene, FE settings and RAW descriptors,
frame+64, auxiliary 1F backing, zero calibration page, unit site gains,
identity primaries, Y=R, neutral C, linear tone state and task/device
scheduling. Only the relevant channel timers are stepped. This is not
native sensor setup, physical exposure, realtime capture or N-Log.

<a id="avc-w8-refill"></a>

### Mode 6: what requests the next W8 bank?

14 December 2026 · **C1.62 PASS · C1.70 PASS** for the replays.
**Device trigger OPEN** · [Trace and controls](avc-w8-refill.json) ·
[IRQ matrix](../../scripts/avc_w8_status.py) ·
[Guest dispatch](../../scripts/avc_w8_refill.py) ·
[Conditional device](../../scripts/avc_w8_bank.c) ·
[Ownership](../../scripts/avc_w8_retire.py) ·
[Replay](../../scripts/check_w8_refill.py)

**First break.** The pinned device has no transition from progress
through a vector of addresses to bit 10 in `20380024`. With the actual
START sender resumed and the full node 2 worker running, 120 stream
callbacks still give 120 × `1000`, **zero** refills and 116 pending
MIPU references. Nevertheless the MOV is byte-identical to
[the previous control](#avc-w8-source). A decodable movie does not
demonstrate descriptor turnover.

**Prediction.** If the firmware derives the bit from frame count, a
counter rollover, or a wake alone, it should appear without a new
device status. It does not. If the device signals at the last entry
rather than with one left, the first status containing bit 10 should
occur on transfer 4 rather than 3. Both conditional devices below
permit the *same* 29 guest refills. Only their early event and failed
request histories distinguish them in this schedule.

#### Original code and activation

Runtime hex, EG load base `10020000` (subtract for module offsets only).
Both masters are independently hash-checked. RAM and MMIO are not file
offsets.

| Site | C1.62 | C1.70 |
| --- | --- | --- |
| Channel 0 ISR / read / acknowledge | 1036B2F0 / 1036E3BC / 1036B300 | 1036BAEC / 1036EBB8 / 1036BAFC |
| Image handler / bit test / set latch | 10264590 / 102647EE / 102647F4 | 102646CC / 1026492A / 10264930 |
| START sender active store / RAM word | 102C1440 / C23768DC | 102C17F4 / C237955C |
| Node 2 operation / gate test / builder return | 10269D1C / 10269E98 / 10269EA6 | 10269E58 / 10269FD4 / 10269FE2 |
| Bank publisher / selector store / RAW vector store | 102C1576 / 1036BD88 / 1036C2F6 | 102C192A / 1036C584 / 1036CAF2 |
| Y and C stores / commit | 1036C68E / 1036BDEE | 1036CE8A / 1036C5EA |
| Frame disposal window / clear frame+94 | 10326250 / 10266DA4 | 10326BC4 / 10266EE0 |

1. The ISR reads and writes back the same status (W1C). In the active
   class-0 route an intersection with `1402` admits the **whole** word
   to `42190805`. Bit 12 normally increments context+A4 and posts
   **software** `400000` to context+1C and 8 to a different object at
   +48. The bit-10 test is separate and later. `0400` alone sets +8C
   without either wake; `1400` does both. A nonzero countdown can
   suppress the counter and companion wake without suppressing +8C.
   The 14 supplied-status diagnostics per build also cover peer
   isolation, masking and class 2 (where `0400` alone is filtered but
   `0402` passes). These are consumer tests, **not** device interrupts
   generated by address progress.
2. Do not confuse these with crop Y/height at **offset** `+400`
   (`0004046A`), or the literal **value** `400` serialized at
   `102C132E/102C16E2` into a halfword at +6 and written to register
   +98 at `1036BC1A/1036C416`. Changing only +98 to zero in the model
   leaves four pinned callbacks at `1000`. The guest mirror is unchanged.
   This four-tick window tests model dependence, not hardware meaning.
3. In #26 the `42190803` sender stopped at the OS mailbox. Resume it
   after the modeled send, **before** dispatching the same packet.
   The original sender sets request_base+4. Without this continuation,
   even a successful builder takes objects 5–8 and clears +8C, yet the
   publisher skips the bank writes. The conditional device then has no
   bank for transfer 5. Queue depth alone would miss this failure.
4. Instead of sampling two instructions, build lane 0 node 2 from
   each selected graph and run its worker to the completion callback
   boundary. The guest waits for and clears the companion event,
   consumes the counter, tests the latch and requests four inputs.
   RAW metadata at frame+12C is a separate fixture: its +90/+B0 lists
   are populated via guest list operations. Its +130 alternate input
   path is empty. With only three RAW entries the request fails, +8C
   stays 1 and **all four** W8 entries stay on +70. With four, the
   builder copies objects from W8 +70 into request+1AC+i×68. IIP
   independently takes +90 into input+18+i×68. The bank update reads
   Y/C from +2C/+30 of each MIPU copy; it does not allocate pixels.

| Following transfer | Objects | +FC | RAW offsets | W8 Y / C offsets |
| --- | --- | --- | --- | --- |
| START | 1–4 | 0 | 310..31C | 488..494 / 498..4A4 |
| 4 | 5–8 | 1 | 320..32C | 4A8..4B4 / 4B8..4C4 |
| 8 | 9–12 | 0 | 310..31C | 488..494 / 498..4A4 |

The guest toggles context byte +2, clears +8C and commits `+10←1`.
The trace includes the first two full store sequences, every subsequent
commit and an ordinal join of all frame pointers, objects, allocation
records, RAW addresses, W8 pair indices and card slots. +70/+90 are
**two references**, not copies until the corresponding callbacks run.

#### What the models supply

[Arne Baeyens, qemu-expeed, pin 663416a2](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_mipu.c)
(GPL-2.0-or-later). All status producers in the pinned source are at
lines 229, 291, 383, 387 and 446 (drain, job, halt, frame, stop).
None sets bit 10; line 436 only clears bits. `mipu_stream_tick` posts
`1000` **before** redevelopment and cached scatter. It does not consume
a second bank. The local adapter keeps this path for `pinned`.

The opt-in **hypotheses**, not a fix to the pin, replace that stream
callback only. They accept a complete RAW/Y/C vector on the observed
selector and commit writes, ignore settings-only commits and refuse
partial or still-active banks. Each armed tick selects one entry and
uses the pinned `mipu_model_develop` on that RAW input and those output
addresses. Only successful transfers advance the cursor. The adapter
posts the combined status **after** output on the fourth (`drain`) or
third (`early`) transfer. Neither threshold, the coalescing, nor this
timing is a hardware finding. The host does not set the latch or remove
W8 entries. With no committed input the adapter stops rather than
reusing a bank or manufacturing a completion.

Profile 2, the scenes, FE settings, RAW admissions and metadata, RAM,
OS mailbox transport, task windows and timing remain bench inputs.
The scheduler runs worker n after IIP read n when the next frame is
available; the final worker runs without a new batch. This lets the
worker for 4 see 5–8. In `early`, service 3 sees no RAW input; the
latched request survives for service 4. In `delay`, status `1400` is
held across the IIP read and the next quartet's publication. Before
delivery, +70 grows 0→4 with wake=0 and latch=0. Delivery sets both;
refills 1 and 2 then succeed. This is separate from withholding RAW
entry 4 (`short`).

#### Pixel and ownership checks through STOP

The conditional input changes **scene content at fixed gain 1**.
A changed scene fingerprint invalidates the FE cache; the #26 control
still uses the old 1→0.5 exposure cue. Verify packed RAW, every ordered
row transfer and both W8 pairs including padding and the untouched
other generation. Each scheduled overwrite follows the preceding
confirmed IIP read of that pair. The last reads are 119/120. The
first B transfer writes only pair 0; pair 1 remains A until 62.
These checks cover this serial schedule, not asynchronous hardware DMA.

`redelivery` replays the *observed* status from 60 instead of a device
transfer at 61. No new upstream I/O; no duplicate pop or copy among
the 64 published objects. The gate remains set with no RAW credit.
IIP still writes 1620 old A rows and submit returns 1. The byte oracle
rejects this before encoding. A separate public test deliberately
duplicates an object to check the FIFO detector.

| At movie STOP (each build) | Pinned | Either conditional model |
| --- | ---: | ---: |
| MIPU / IIP copies | 4 / 120 | 120 / 120 |
| Peak pending +70 / +90 | 116 / 4 | 4 / 4 |
| Final pending +70 / +90 | 116 / 0 | 0 / 0 |
| Final +8C / replacement-ready +10 | 0 / 2 | 1 / 2 |
| Live frame+94 objects / allocation records | 120 / 120 | 120 / 120 |

**No complete recycling claim.** With the pin, +70 grows by four per
new quartet. With either hypothesis, the tested queues stay within
one quartet, but the last request has no next inputs, so +8C stays 1.
The 120 frames still own their 0x68-byte objects and 8-byte backing
records; the pool holds two replacements and resource 1A still owns
the two pixel spans. The same balances hold before STOP and after
file close. Live metadata grows with publication in this replay.
Neither a general bound nor capture teardown follows from movie STOP.

In **separate** disposal windows, the original cleanup discards the
116 pending aliases, freeing 108 dynamic list nodes (eight are inline),
not the objects. The frame caller frees record then object and clears
frame+94. A second disposal requests no second free. Old request copies
retain numeric +4 values, but neither queue exposes a released object
and the read monitor finds no dereference of freed metadata through
pool reset and unreserve. Those last two windows retire the replacements
and release the resource separately. The bench chooses this order;
it is not a trace from movie STOP to capture disposal.

**Verification.** Both hypotheses give identical 6,432,754-byte MOVs,
SHA-256 `ddbb7180c0f4f5fbad0eb45251d7084626c52d52b3607198bdbb73b13a4304d6`.
The unchanged 2000 ms OPEN input yields 120 samples at 1001/120000 s,
not a two-second file. Independent Astra checks covered both builds,
all 29 updates, timing and 720 decoded pictures across six MOVs. IDRs
1 and 61 carry A and B; P-skip repeats them. The file, pixel, two-GOP,
supplied-W8 and #26 replays and 16 MIPU surface cases per build passed.

**Reproduce** with the [#26 inputs and pinned sources](#avc-w8-source):

```sh
"$py" scripts/check_w8_refill.py C1.62 "$master162" --check-trace --output work/avc-w8-refill
"$py" scripts/check_w8_refill.py C1.70 "$master170" --check-trace --output work/avc-w8-refill
```

`--trace` prints one build. Only the verified `C1.62-conditional.MOV`
and `C1.70-conditional.MOV` are kept locally.

**Next discriminator.** An independent device specification or existing
trace needs the channel, actual transfer/line cursor, active bank,
+FC/+10 writes and +24 **before** W1C at entries 3, 4 and the next
entry. Hold a bank commit or vary the row threshold independently of
the vector length to separate a low-watermark, drain, switch or line
event. Separately identify who schedules the capture cleanup and frame
disposal after the final consumer. No sensor exposure or N-Log finding.

<a id="avc-w8-lifetime"></a>
### W8 lifetime: movie STOP is not capture graph return

15 December 2026 · [static, emulated] · C1.62 **PASS**, C1.70 **PASS**
for the [boundary replay and controls](avc-w8-lifetime.json).
**Refuted in this schedule:** consuming both W8 queues and closing the
file returns the descriptors. **BLOCKED:** natural capture retirement
and a second complete clip. **OPEN:** physical bit 10 and steady-state
memory use. The first unfinished graph explains why STOP cannot answer
the pool question here; this is not a leak finding about a camera.

**Prediction.** If the notice after AVC submit is the capture return,
the guest should remove the corresponding graph and enter the mask
handler. Instead, 120 submits reach a different callback. If retirement
requires the last owner, clearing mask 2 with initial byte 3 should
retain the same object that initial byte 2 releases. Test that second
prediction separately, never by calling cleanup inside the movie.

Runtime hex, EG load base `10020000`. Subtract the base for code offsets
only. Per-build module names and hashes are in the trace and graph.

| Site | C1.62 | C1.70 |
| --- | --- | --- |
| Capture list append / list header in RAM | 103D27EC / C2377BF4 | 103D361C / C237A874 |
| Post-submit BLX / forwarded receiver | 1026B106 / 10323FAC | 1026B242 / 10324920 |
| Lane-state BNE / retry BL | 10245332 / 10245340 | 1024546E / 1024547C |
| All-done BX / installed terminal | 1024536E / 103D24BE | 102454AA / 103D32EE |
| Terminal notice BLX / capture decoder | 103D2622 / 1031D5B0 | 103D3452 / 1031DF24 |
| Clear owner / dispose frame / clear W8 pointer | 10326262 / 10326250 / 10266DA4 | 10326BD6 / 10326BC4 / 10266EE0 |
| Upper START / snapshot byte in RAM | 10665B64 / C296B994 | 10662E50 / C296E654 |
| Missing-byte CBZ / target | 10458F8A / 10458FB0 | 10459E5E / 10459E84 |
| Property receiver / byte store | 10459FBE / 1045A358 | 1045AE92 / 1045B22C |

#### One resident guest through file close

Keep the [refill conditions](#avc-w8-refill), including profile 2,
mode 6, two marked input scenes and the 2000 ms OPEN input. The bench
still provides partial frame headers, RAW admissions, serialized task
windows and entry into **node 2** of lanes 0 and 5, not a complete
capture START. Run the stock callback installers, list initializer,
selected-graph append and lane scan. The bench supplies heap storage
and omits the enclosing admission locks. `arg+6C=1` records list
membership; **not** the capture owner byte at `frame+0C` (zero here).
The adjacent byte at +0D is mode 6.

Continue the original workers beyond the old cut points. Each
`041B0080` follows the same frame and W8 pointer through the gateway
and receiver. Actual completion flags wake the scheduler, which posts
the next node to native mailboxes. Lane 5 completes node 3 for all
120 graphs. For the first graph, lane 0 reaches the loop requiring
**all eleven** bytes at `graph+8C+8*i` to equal 3. At BNE the observed
(index, byte) pairs are (0,3), (1,0). **Graph**+94 is lane 1, not
**frame**+94. Lanes 1–4 have not run. Preserve this CPU at the call
to sleep(10), before executing the BL. Do not fast-forward or restart
the receiver. The all-done tail would branch through `graph+2C8`
with R0=`43080001`, R1=graph. It has **zero** live visits.

| Resource | At the end of submissions, after STOP and after refused START |
| --- | --- |
| Capture graph list | 120 ordered pointers (5 inline nodes + 115 heap nodes); all arg+6C still 1 |
| Lane 0 | First graph on scheduler +1B8; 119 subsequent node-3 packets, checked by walking each link |
| Lane 5 mailbox | Empty |
| W8 +70 / +90 | 0 / 0 pending; each subscriber copied each object once |
| Frame references | 120 distinct live 0x68-byte objects and 120 live 8-byte records; zero frees or clears |
| W8 +10 / resource 1A | Two ready replacements / two alternating pixel spans, not 120 images |

**Earlier-entry control.** Without graph credits the scheduler requeues
the first graph (pending 1). Running the first native credit initializer
at `102E8C88/102E8F94` permits dispatch of column 0 to lanes 0–3.
Run receivers 0 and 1 to their actual waits: independent groups at
handler_context+40/+44, mask 2 for frame 1, mode 0, timeout 1000 ticks.
Do not expire the waits or run lanes 2/3 in this control. In the movie
window neither group receives SET. This locates missing inputs, not an
impossibility proof for another schedule.

#### Separate last-owner test, not a continuation of STOP

With four objects issued and both subscriber lists consumed, enter
the selected terminal for the first enrolled graph with its tail
arguments. This entry, the initial owner byte and backlog 2 are test
inputs. Nikon removes the graph, clears arg+6C and itself sends
`041B0040`. With mode 6 and frame+38 zero, the capture decoder clears
mask 2. On **2→0**, CFG+2F88 falls 2→1; the frame routine frees the
8-byte record then the 0x68-byte object and clears frame+94. Stop
before outer frame release. On **3→1**, the graph is still removed
but there is no decrement, free or pointer clear. This identifies
the conditional initiator, not who supplies live admission or the
remaining owner.

#### Repeat START, without resetting the guest

After actual close, offer the mode-2 START veneer the resident caller
arguments. Leave the prior dispatch queued in one run; in the other,
run it first through `0416001C` (original SVC rejects handle zero).
Both STARTs post `10`. Nikon copies its 0x190-byte snapshot and finds
byte +18C zero, returning `80000000`. The upper task processes its own
`4000` and changes phase to 2. Neither lower OPEN runs; no second STOP
is reached. The first clip used the lower OPEN with supplied settings,
not the missing upper settings publication.

In **fresh, isolated** receiver tests only key `1B0C` stores the
marker byte 55 at +18C; `187D`, `1B0B` and `1B0D` do not. This does
not identify a valid camera setting. No marker is written to the
movie guest. A separate acquisition test after refusal offers four
blank frame workspaces on the same pool. Nikon takes the two ready
objects and their replacements. Old references survive: **124**
distinct issued objects, two ready, +70/+90 now 4/4, still only two
pixel spans. No extra DMA or clip. Growth under these acquisitions
does not establish growth across two successful START/STOP cycles.

#### Pre-ACK discriminator and verification

`avc_w8_bank.c` adds only a read-only model cursor getter (the two
source hashes in the #27 trace change, no observation changes).
`irq` rows record active bank and zero-based entry before transfer,
next bank and entry, device status before ACK and actual guest read
at +24. Verify the matching W1C and zero after it. For bank 0:

| Transfer | Cursor before → after | Early status | Drain status |
| --- | --- | --- | --- |
| 3 | 0:2 → 0:3 | 1400 | 1000 |
| 4 | 0:3 → 1:0 | 1000 | 1400 |

The distinction repeats every quartet. Both conditional adapters give
29 guest refills and identical MOV bytes. Neither the pinned model nor
these assumptions supply an independent hardware trace or line cursor.
Delaying the IRQ holds `1400` with no wake or gate. At transfer 61 the
**negative control only** replays `1400` to the ISR with device status
zero, unchanged cursor 1:0 and no producer I/O. Submit accepts it;
the content check rejects stale A instead of B after 1,620 IIP writes.

**Reproduce** using the [same private inputs and pinned sources](#avc-w8-source):

```sh
"$py" scripts/check_w8_lifetime.py C1.62 "$master162" --check-trace --output work/avc-w8-lifetime
"$py" scripts/check_w8_lifetime.py C1.70 "$master170" --check-trace --output work/avc-w8-lifetime
```

`--trace` prints one build. The optional output keeps only the verified
drain MOV. The checker compares the original sample tables, NALs,
timestamps and decoded pictures to the #27 controls. Independent Astra
replay verified 720/720 pictures across six files: 60 A, 60 B, sync
1/61, 1001/120000 s per picture, identical [#27 SHA](#avc-w8-refill).
Public tests check the saved traces and reject swapped, missing or
cyclic mailbox entries; they do not execute the private masters.

`avc_w8_graph.py` extends the existing producer and worker cut points;
`avc_w8_lifetime.py` observes the capture callbacks. `avc_w8_restart.py`
runs before the current movie context is discarded, via the optional
post-STOP hook in `check_avc_pixels.py`. Both master replays matched
the new trace. The six prior movie regressions (#22–27) and 16 MIPU
surface cases passed per build. Local suite: 73 passed with optional
dependencies, 66 passed and 7 skipped without them.

**Follow-up:** the [first graph replay](#avc-w8-admission) traces
capture admission, both column-0 event setters and the separate
`1B0C` publisher. It does not change this movie's ownership balance.

<a id="avc-w8-admission"></a>
### First capture graph: a real wake and return, but no W8 assignment

15 December 2026 · [static, emulated] · C1.62 **PASS**, C1.70 **PASS**
for [admission, paired wake, terminal and property controls](avc-w8-admission.json).
**Supported:** the original supplier can wake both receivers for the
same factory frame. **Refuted here:** reaching the terminal implies a
video submit or a last-owner return. **BLOCKED:** the productive path
and two full clips. This is a new first-graph replay, **not** a terminal
spliced onto the [120-picture STOP run](#avc-w8-lifetime).

**Prediction.** Stop immediately before the first event-helper call.
Even with the frame selected, work consumed by participant `10` and the
dispatcher entered, both receivers should remain parked. Continuing
that instruction on the same stack should wake both and let the scheduler
post the next column. Compare an independent run ending at the pause.
Never write an owner byte, post a readiness bit, call the graph terminal
or edit a lane state from the host.

Runtime hex on EG masters loaded at `10020000`. For code file offsets
subtract this base. The graph and trace identify both private masters.

| Observation | C1.62 | C1.70 |
| --- | --- | --- |
| Capture state STRB / factory entry | 1031ED0E / 10320C48 | 1031F682 / 103215BC |
| Admission decision / owner OR store | 10320E04 / 10326C00 | 10321778 / 10327574 |
| Factory graph call / controller post | 10321372 / 103D29BC | 10321CE6 / 103D37EC |
| Controller worker / callback | 1035B9EC / 103CE250 | 1035C940 / 103CF080 |
| Supplier / BLX 041A0009 / dispatcher | 10234D1A / 10234E92 / 10323452 | 10234DDA / 10234F52 / 10323DC6 |
| Sender / pause before first BL | 103D29F2 / 103D2ADE | 103D3822 / 103D390E |
| Event helpers +40 / +44 | 1026700C / 1026701E | 10267148 / 1026715A |
| Wait returns lane 0 / 1 | 1026763C / 10267670 | 10267778 / 102677AC |
| Index-1 test / zero branch / arg+4 store | 102E0F70 / 10267A44 / 10267A74 | 102E127C / 10267B80 / 10267BB0 |
| Worker bypass CBNZ / taken target | 1029A50A / 1029A572 | 1029A736 / 1029A79E |
| Terminal / 041B0040 BLX / owner clear | 103D24BE / 103D2622 / 10326262 | 103D32EE / 103D3452 / 10326BD6 |

#### What enters the graph

`avc_w8_admit.py` runs the ROM table builder through entry 34 hex.
It now supplies a real resource-29 pointer (`C815C500`, size `BAF8`)
to `1021325C / 102132A4`, not the earlier null lookup. The **contents**
are zero-backed test RAM, including rows 27 and 50. Stock registration
uses the common and profile-2 tables for the listed pools; the bench
provides card memory at `CE000000`, the metadata heap, scheduler link,
serialized task turns, and a mode-6 configuration. No prebuilt frame,
card or W8 descriptor is passed to the factory.

Two selected caller windows load literals 0 and 3. The guest state table
writes capture state `0→1→8` at `C18685F1 / C1868A71`. The windows stop
after the store, not after a full camera startup. Withhold the second
BL (same adjacent byte +7=3): the decision returns 1, the factory sets
owner masks 1 and 4, queues a pending frame, returns `12` and constructs
no graph. With the BL, the decision returns 0. The factory itself makes
all three owner requests, allocates and admits the graph (call returns
1), and returns `10`. These are observed returns, not file results.

- Same frame `30000000`, ID 1, mode 6. `frame+0C` is a byte:
  `0→1→3→7`. Bit 0 (mask 1) accompanies the pending supplier frame;
  mask 2 is the graph interest. Mask 4 accompanies a saved pointer at
  `C186867C / C1868AFC` with `CFG+2F88=4`. The observed references do
  not by themselves establish every condition for clearing these bits.
- Graph `30000800` points to argument `30001000`, which points back
  to the frame at +0C. Its separate +6C **word** changes `0→1→0→4`
  as the graph moves from the admission list to the active list.
  The original controller sets its own first-source flag and posts
  `1000`. Its task takes `21000`, including the OPEN bit. Stop after
  the launch part of the callback; the scheduler receives mask 1.
- The guest pool has two W8 objects (handle `1A0000`) and 30 card
  entries. Neither a frame assignment nor a pixel write follows from
  those counts. The factory's bounded clear is checked before arming
  additional surface watches. Enabling these watches **during** the
  Thumb clear perturbed Unicorn (observed end +2CF instead of +2C0
  on C1.70); that execution is rejected, not a Nikon buffer finding.
- As in the previous replay the bench supplies locks, task storage
  and credit bootstrap boundaries. Factory SET attempts on handle zero
  (2 and 10 hex) are not the two readiness groups. The extended service
  wrapper `1034AEBC / 1034BDE0` (3,2) is not modeled. Execution returns
  to `10266BE4 / 10266D20` without setting R0; the caller immediately
  replaces R0 from R6. No service side effects or full boot are claimed.

#### What still needs a capture input

Before supplying work, `source` tries one concrete upstream route on
a fresh, admitted graph. `10398DA4 / 10399AB8` reads zero at
`C7FCA0F0` in the modeled resource 50. It calls `04200001` through
`1022F0BA / 1022F17A`. That produces **`041A0001`**, not `041A0009`.
At `103234FE / 10323E72` the dispatcher takes BNE to
`103235E2 / 10323F56` with context byte +7 equal to 3. The frame
stays pending: ready, selected and work empty, no participant and
neither readiness post. A separate feeder check sees an empty tail.
This is a negative control for that capture path, not a proof that
no other path can supply the frame.

#### Work, the pause and the next boundary

`avc_w8_wake.py` runs the pending-list test, pop and ready append on
the actual pending frame. A second original window publishes supplied
work `31106000` with +2B4=1, +4F4 pointing at config `31108000` and
config +2844/+2848 both 1. **The bench chooses these two windows.**
What generates the work and reaches those windows on a live capture
remains open. The earlier capture decision and this work are different
inputs. The supplier itself selects participant `10` (mask `1F→0F`),
moves that frame from ready to selected, and calls `041A0009`. No host
delivery of that message or of either SET.

| Same inputs | End at first BL | Resume from that BL |
| --- | --- | --- |
| Frame selected / receiver groups | Yes / both parked, bits 0 | Yes / both woken, bits 2 |
| First six lanes | 1,1,1,1,0,0 | 1,3,1,1,0,0 after redispatch; eventually all 3 |
| Owner byte / active membership | 7 / 4 | 5 / 0 |
| Graph notice / AVC submit notice | none / none | 041B0040 once / none |

For mode 6 the sender calls both helpers. Each computes
`1 << (u8(frame[0]) & 31)` = 2. The handle cells are `C1864384/88`
or `C18647FC/4800` respectively (second cell is `C1864800`). Both
original waits return 1, with output pattern 2. At the second BL,
the first group already has bits 2 and its task state is 1, while
the second still has bits 0 and task state 2 (`between_posts`). The parked task's
timeout placeholder was not an elapsed timeout. The next lane-0 packet
is actually in mailbox `01000005`, not merely offered to a zero handle.

**First failed processing check.** While resuming lane 0, index 1
selects `C26AA830 / C26AD4F0`. The original predicate requires nonzero
+4 and +14. With no boot calls (`cold`), +4 is zero and +14 is not
read. In the matched delay/resume runs, boot has allocated backing at
`200D0008`, but the actual load of +14 returns zero. The caller never
requests index 2 in either case. The resulting `arg+4=1`
persists. The other seven tasks plus lane 0 column 1 all take the
wrapper bypass instead of invoking their operations, including the
column-2 video work. `task_routes` records PC, tag, R0, R1;
`subsequent` records lane, column, task, queue, packet, tag, graph,
states. All ten mailbox completions refer to the **same graph**.
Completing a packet is not completing its image operation.

The all-lane check now invokes `43080001` on this graph without a
second entry. Membership `4→0`; the installed terminal sends
`041B0040` with the factory frame. The capture decoder clears only
mask 2, reads back 5 and skips disposal. The selected frame and saved
reference remain. Neither +94 nor +A8 acquires an object and the W8
pool still contains both original entries. No `041B0080`, AVC sample,
MOV or last-owner release in **this** run. The older 120-object
balance is unchanged, not a prediction of two-clip growth.

#### Can the image path get past index 1?

Yes, with a separate metadata callback window on the same guest.
In `avc_w8_metadata.py` the two startup BLs at `10435EB0 / 10436D98`
and `10430E70 / 10431D58` initialize eight and seven double buffers.
Nikon chooses their sizes. The bench provides two heap spans and
skips mutex creation inside those constructors as in the
[earlier controller probe](mipu-avc-frame-identity.md#recording-constructor).
This is mode 6 with non-null descriptors, not that probe's mode 12 hex.
For `frame+6C/70/74`, the bench maps zero inputs at the actual
descriptor→record bases/lengths `88E37000:A000`, `88E73000:12000`,
`88EDF000:36000`. They are **not** populated sensor surfaces.

Two independent runs select different lengths of the same original
callback tail, **after** its list check. R5 is the factory frame. The
bench has not established the incoming `041A000A` or membership at
`ready+40`; it does not post the event or force a successful check.
The supplier and its two posts are then identical. Both runs execute
the remaining initial packets (lanes 2 and 3) before lane 0 column 1.
The trace watches the two records tested by lane 0, not every metadata
write. The longer window executes other operations too; this is not a
single-variable test of the effects of adding a post.

| Case | Nikon action before the supplier turn | Result on lane 0 column 1 |
| --- | --- | --- |
| `published` | Last call only at `1022F304 / 1022F3C4`. The pair is ready, not group +24. | Dequeues `01000005`; a real kernel wait on +24 parks with mask 2, mode 0, timeout argument 1000. |
| `bundle` | Four calls from `1022F2F2 / 1022F3B2`. Posts +24 before publishing the same pair. | Same packet, same wait returns 1 and CLEAR removes mask 2. Stops before the first delay for more input. |

- In both, `1022ECEC / 1022EDAC` reaches publication at
  `102743A2 / 102744DE` and pair writer `10273EAE / 10273FEA`.
  `102E0FEA / 102E12F6` writes +14=1 to records 1 and 2 (lengths
  10 and 11). Both original predicates return 1. No `arg+4` bypass.
- In the longer window, the factory's `frame+270=1` is read by the
  predicate. `1022EFDA / 1022F09A` sends `041A0006` with a pointer
  to the frame pointer. The dispatcher unwraps it and
  `10266F56 / 10267092` posts mask 2 to `C1864368 / C18647E0`.
  This earlier post is **not** the supplier's `041A0009`.
- Before waiting at `10267F3E / 1026807A`, both runs send
  `041B0042` for that frame at `10268C88 / 10268DC4` via the +54
  callback. This is not a terminal or a submit. The trace also
  retains failed service `80470400` on handle zero (ROM rejection)
  and two zero-handle lock attempts; these are not success shims.
- The factory had appended one descriptor, then stored `frame+12C`
  at `1023BA52 / 1023BB12`. Unlike the MOV fixture, this is the
  guest's own list at `C269CE24 / C269FAE4`. At
  `10268D1E / 10268E5A` the count at list+98 is **1, not ≥4**.
  The alternative zero-time poll for `80000000` at handler+1C
  returns 0. Stop at `10268D34 / 10268E70`, BL with R0=1. The loop
  has a finite retry bound; no elapsed time or permanent deadlock
  is inferred. Who supplies the other entries in this schedule?
- Both runs still have owner 7, membership 4, lanes 1–3 complete,
  lane 0 incomplete, no +94/+A8 assignment and no graph return.
  These are **not** the owner-5 path above. Neither case establishes
  that an uninterrupted live graph would have matching inputs.

**Bench isolation.** The short selector scratch `20001000` is unsafe
for this full configuration: on the longer path guest stores at
config+1580 overlap a kernel event slot at `20002580`. The new replay
passes `31600000` to the same selector and factory; it never moves a
live guest object. The selector's default is unchanged. Independent
watches saw `10268532 / 1026866E` write `31601580`. The old producer
setup still writes 1 at `200026BC` outside the 48 event slots; the
guest read neither that word nor `316016BC` in these scenarios.
The bench provisions ten mailboxes, separate stacks for concurrent
waits and common resource 4A. The boot table, count, event handle and queue contents
are checked, not inferred from allocation size.

#### Separate property experiment

`avc_w8_property.py` executes the original callers' literal loads,
not a `55` marker or a direct setter. The bench chooses the report
windows and order, not a natural recording timeline. Selectors
`1,8,2,4` reach `1034BF3A / 1034CE5E`; the live mask progresses
`1,3,7,F`. The poll starts at `103EA600 / 103E8EB4`, passes both original
property checks (keys 0 and 4, each 0=0), and samples the mask at
`103EA640 / 103E8EF4`. Under the lock, `1026CF92 / 1026D0CE` checks nonzero equality
with the live mask, reports `1B28` and, for `F`, calls `10100640`
with `1B0C=1` at `1026CFC2 / 1026D0FE`. The reset had reported 0.

The current value changes at `10101A8E`, not the snapshot. The task
at `1010028C` drains the very same queued key pointer (append
`10101158`, unpack `1010102C`). Two actual waits, mask `1733`
mode 1, take command bits `2→1→0`. Only the second dispatches
`043F0000` to the registered receiver. Only then does
`1045A358 / 1045B22C` write 1 to snapshot+18C. Without the fourth
report, mask 7 still produces a notification and upper pending bit
`20000` but no positive 1B0C, no snapshot write and readiness 0
instead of 1. This is an isolated mode-2 check, not a valid second
START or an explanation for the graph bypass.

**Reproduce** with the [existing inputs](#avc-w8-source):

```sh
"$py" scripts/check_w8_admission.py C1.62 "$master162" --check-trace
"$py" scripts/check_w8_admission.py C1.70 "$master170" --check-trace
```

`--trace` prints one build. The new checker uses ten native mailboxes;
the earlier `avc_w8_graph.py` default is unchanged. Public tests read
the evidence, not the masters. Both builds also passed the file fixture,
pixel, two-GOP, live IIP and W8 replays and the earlier lifetime
`uninitialized/column0/delay/redelivery/drain` cases. The separate
mask-2 and mask-3 controls still match the old trace. Drain decodes
120/120 pictures per file and the replayed stale input fails at 61.
Independent Astra replay on each master covered the seven graph cases
and both property controls with additional PC, register and memory
observations. Local suite: 79 passed with the optional tools; 72 passed
and 7 skipped with public inputs.
No new comparison of conditional bit-10 thresholds. Hardware bit 10,
physical exposure and internal N-Log remain **OPEN**.

**Follow-up:** [Source selection and RAW admission](#avc-w8-raw)
replaces the two work windows and the callback tail. It also follows
the state-3 branch beyond the earlier stopping point.

<a id="avc-w8-raw"></a>
### From capture source to RAW admission without supplied work

15 December 2026 · [Per-build traces](avc-w8-raw.json) · `static`, `emulated`.
Continuation of [first-graph admission](#avc-w8-admission) at `a041059`.
**Correction:** state 3 rejects one direct branch, not the capture tick.
With a ready frame the tick has **already** sent `041A0009` by then.
The old `source` result with only a pending frame still stands.

| EG master | Run | Same first frame through metadata and RAW | First request not built | Productive graph / second clip |
| --- | --- | --- | --- | --- |
| C1.62 | PASS | Published, count 3→3→4; shift 3 at depth 7 | `10264F0E`, pool `C235BC30` | BLOCKED / BLOCKED |
| C1.70 | PASS | Published, count 3→3→4; shift 3 at depth 7 | `1026504A`, pool `C235E870` | BLOCKED / BLOCKED |

**Predictions and controls.** If the supplied work object was essential,
the same parked pair could not wake while its queue was empty. Compare
one factory call to two, then pause the actual source before its send.
If wake alone publishes metadata, changing only the command literal
will not remove the metadata callback. Pause again inside that callback
to separate the event from the two stores. If each frame has a private
RAW list, another factory call cannot change the waiting frame's count.
Delay F4 for one retry, then admit it; separately withhold it through
the stock loop bound. Finally vary only when the controller first runs:
does four suffice, does a repeated pointer suffice, or is order decisive?
The holder experiment below tests a distinct source candidate.

#### What ran and what the bench supplied

Runtime hex throughout, **C1.62 / C1.70**. For EG code offsets subtract
`10020000`. Private original EG masters and SHA-256 are checked against
`BUILDS` and recorded separately in the JSON and graph. Use the same
[model files and private inputs](../../README.md#replay-the-movie-path)
as the preceding replay:

```sh
"$py" scripts/check_w8_admission.py C1.62 "$master162" --check-trace
"$py" scripts/check_w8_admission.py C1.70 "$master170" --check-trace
"$py" scripts/check_w8_raw.py C1.62 "$master162" --check-trace
"$py" scripts/check_w8_raw.py C1.70 "$master170" --check-trace
```

`--trace` prints one fresh build instead. `check_w8_raw.py` extends the
same Full HD profile-2, mode-6 guest. One session per schedule, no
splicing. `main` runs through seven factory calls. `controls` are fresh
guests: `empty` (no F2), `off` (command 0), `detour` (run the other
recipient), and controller turns after 3, 4 and 6. `through` shares that
many verified identical issues, gates and stores; `shared_events` is the
number of identical initial events from main. For 3, insert `repeated`
× `iterations` before its event suffix; all delay records match `first`
with clock endpoints advancing by two per iteration except the final
fallthrough (`last`). The runner checks each record **before** folding it.

- The bench supplies heap addresses, zero-backed resources (including
  29 and 50), profile, command prefix, a single capture tick, factory
  entries `(CFG,0)` and task order. It retains the admission replay's
  startup windows, service/lock omissions and zero inputs for F1+6C/70/74.
  `source_probe` maps only missing pages inside the master's declared
  zero-initialized span, not the null page or RAW spans.
  `metadata_input(..., 'delay')` maps storage only. No metadata tail,
  supplier object, RAW count, owner, lane state, event or successful
  guest return is supplied to cross the checks.
- `avc_w8_raw.py` runs the registration, list and task constructors,
  restores a 16-byte initialized row at `C1869348 / C18697C8` and
  executes the selector prefix `102F0B82 / 102F0E8E` and +130 mirror
  setup. Eleven mailboxes, 52 event slots and 32 mutexes accommodate
  additional tasks. The shared movie runner exposes its alarm to this
  producer; previous capacity defaults are unchanged.
- The bench chooses stock caller literals 0 (`1031ED94 / 1031F708`)
  or 1 (`1031F008 / 1031F97C`), retains the preset pointer
  `R7=31600000` and runs the command construction and copy, not all of
  START. Two initial waits (10/20 hex, handle 0) fail; R8=1. The
  unconditional copy of request+5 to context+2 at `10232C98 / 10232D58`
  runs anyway. The later task waits use real bound handles. This is
  **not** evidence that camera startup selects command 1 or this cadence.

#### Which publisher actually wakes F1?

1. Factory `10320C48 / 103215BC` creates F1 `30000000` (ID 1).
   Graph `30000800` → argument `30001000` → F1 at argument+0C.
   F1+0C (byte) reaches 7. Argument+6C (membership word) reaches 4.
   While lanes 0 and 1 are parked on +40/+44, F2's factory call runs
   `10233406 / 102334C6`: F1 moves pending → ready and F2 becomes
   pending. Without F2 the same source tick schedules a task (bit 1)
   but leaves F1 pending, no `041A0009` and both waiters in state 2.
2. `10398DA4 / 10399AB8` samples zero-backed resource 50 and invokes
   `04200001` at `1022F0BA / 1022F17A`. The helper at
   `1022DF76 / 1022E03E` moves F1 to selected. Stop at
   `1022E092 / 1022E156`: `R0=041A0009, R1=F1`, both tasks still
   waiting. Resume that BLX: two mask-2 posts in order, both states
   2→1. Only then does `041A0001` take the state-3 BNE. The four
   lists in `source` are pending, ready, selected and ready+40.
3. **Supplied work required: refuted here.** No visits to publisher
   `10234A64 / 10234B24` or supplier `10234D1A / 10234DDA`. Work
   `C25D8594 / C25DB254` and participant mask stay empty/zero.
   Two static BL sites (`10316568 / 10316EDC` and `103199D8 / 1031A34C`)
   remain leads for the separate supplier route; this is not proof of
   its upstream input. Here the actual work is the selected F1 handed
   between two original tasks, not the old synthetic `31106000`.
4. **Do not discard the state-3 side effect.** The BNE at
   `103234FE / 10323E72` leads to `103158D8 / 1031624C`, one 5C-byte
   entry in a 60-entry ring at `C23D7274 / C23D9F14`. Main defers this
   distinct task. In `detour`, register the additional resource 15 hex
   and dispatch row, then run its real receiver. Callback
   `10321EC5 / 10322839` changes state 3→4 and creates a **different**
   frame `3000A000` (mode 2B, config `31700000`). F1 remains selected,
   but the shared RAW list now holds only `31431958`, not F1's
   descriptor. This competing order cannot be joined to main.

#### Membership, notification and metadata are three different observations

The first task inserts F1 at ready+40. Command read
`1023127E / 1023133E`: with command 0 and CFG+2794=0 the same two
tasks wake, but no metadata slot, no `041A000A`, argument+4 becomes 1.
With 1, ID 1 meets threshold 1. The two timing comparisons pass
(see `source.timing` for the raw pairs at CFG+2D3C/44 and +2E50/58).
Context+58 becomes 1 at `1023134C / 1023140C`. The store at
`10237AB0 / 10237B70` publishes F1 at callbacks+1F4 and the second
task receives bit 1. F1+14C goes `40001→60001→60000`.

The second task calls `041A000A(F1)` from the beginning. The search
of `C25D8084 / C25DAD44` returns node `314316C0`; node+8 and R1 match
F1 at `1022F2E4 / 1022F3A4`. The null exit is not taken. Pausing one
actual instruction, not changing the size of a callback window, gives:

| Point in the same execution | Group +24 | Records 1, 2 (+14) | Slot |
| --- | --- | --- | --- |
| Before `1022EFDA / 1022F09A`, `041A0006(&F1)` | 0 | 0, 0 | F1 |
| Immediately after BLX | 2 | 0, 0 | F1 |
| Task returned | 2 | 1, 1 | empty |

Nikon stores both flags at `102E0FEA / 102E12F6`. F1+14C ends at
`40080`, not a last-use release. Argument+4 stays zero. Lane 0 takes
its column-1 packet and consumes +24 mask 2. The event precedes the
stores; the scheduler here resumes the readers **after** both stores.

#### What the RAW count measures

Each factory call runs the rotating descriptor allocation. The store to
frame+68 is at `1023B9C0 / 1023BA80`, that to +12C at
`1023BA52 / 1023BB12`. **All seven** point at list owner
`C269CE24 / C269FAE4`, not seven private lists. The +10 rotation
retains four descriptors. The +50 staging list is empty after issue;
+70 keeps references. Appends at `102CE070 / 102CE424` populate
+90 and +B0, counts +98/+B8. Recorded per issue: frame, graph,
argument, descriptor, allocation record, span, lists, and held frame.

- Descriptors A–D: `3141DC10 + 40*i`, each with a separate record
  via +4. Bases `82C00000, 8448DC00, 85D1B800, 875A9400`, length
  `188DC00` each. Seven appends **A B C D A B C**, four allocations.
  No RAW content was generated. Repeated addresses do not show seven
  exposures, legal pixel overwrites, or even a new generation.
- F4's factory turn clears the saved F1 reference and mask 4 at
  `1032627A / 10326BEE`: owner 7→3. F5 takes the saved slot.
  The active graph still has membership 4. In the control without F4
  the saved frame is F1 and owner remains 7.
- With argument+4 zero, route byte +74=1 and a non-null frame+64,
  the lane reaches `10268D1E / 10268E5A` with R5=F1. At count 3
  the +1C mask-`80000000` zero-time poll misses. The kernel parks
  the task on delay(1); dispatch at its own deadline. Without F4 it
  reads 3 again. Admit F4 during the next sleep and resume the **same**
  task: count 4, BGE. Clock 100→102→104, modeled ticks, not seconds.
- **An alternative is reachable.** Keep F4 back: 1,000 reads of 3,
  1,000 failed high-bit polls, 1,000 actual delays, clock 100→2100.
  At `10268D3C / 10268E78` R7=R9=1000, BLT falls through. No high
  bit supplied or observed. Both paths reach `10268D4A / 10268E86`
  and send `041B0080(argument)` through +54 to `103CE9E8 / 103CF818`.
  This is **not** the post-AVC `041B0080(frame)` through +58. Controller+54
  holds `30001000`; bit `40000` joins `1000`. The lane now waits
  separately on mask `10000000`.

#### Why four does not suffice

The first controller turn at each depth calls `102CE1C0 / 102CE574`
with (0, shared list, F1 descriptor A, 11, 4). The iterator starts at
the **tail**, not the head. It checks A recurrence, then alignment.
These are independent first turns, not a forced retry of a failed call.

| Depth | Tail first | Result at `10265996 / 10265AD2` |
| --- | --- | --- |
| 3 / 4 | C B A / D C B A | No second A; 4+11 exceeds depth. −1, lists retained. |
| 6 | B A D C B A | Repeat distance 4. Target D at reverse position 3; search from position 4 sees C B A then null. −1. |
| 7 | C B A D C B A | Target D at reverse position 4 matches. Shift 3. Both lists now D A B C; **+70 still has seven**. |

Here target position is depth − (11 mod 4), one-based. The first
three negative cases reach retry delay `103CDEF2 / 103CED22`, not
the job. At seven, Nikon sends type 8 at `10265B7C / 10265CB8`,
real mailbox `0100000B`, send result 0. Receiver
`102E438A / 102E4696` takes the same packet. Command 4 runs
`103B64C6 / 103B7222` with mapped table SRAM `24000000:10000`.
Holding the worker leaves both waiters parked. Its original callback
`102650E4 / 10265220` for `42193081` wakes the controller (mask 4)
only. **84 IIP register writes, zero modeled image transfers**.

#### First missing input: a second pool, not another RAW pointer

This is the historical control. The [constructor and subscriber
experiment](#avc-w8-companion) below separates this empty queue from
the independent per-frame bypass.

The resumed controller calls the builder at `10265BB0 / 10265CEC`
with F1 and 4. The +AC pool `C235BC30 / C235E870` has four available
objects at +10 and **zero pending** at +90. It is neither the RAW
owner, nor frame+130 (`C269D42C / C26A00EC`), nor W8. Empty test
returns 1; CBNZ `10264F0E / 1026504A` → `10264F58 / 10265094`,
return 0 before RAW copy. **The caller does not branch on this result.**
Request `C235C354 / C235EF94` still has zero at +8. Stop *before*
`102BFE90 / 102C0244`, a 20-byte metadata copy with source
`0+0x24`. No null backing or success shim. This is an incomplete
request, not proof of a permanent hang.

All seven checks at `103CDA4E / 103CE87E` read argument+74 **byte**
1. They bypass the BL at `103CDA5A / 103CE88A`. Statically its callee
`1026431A / 10264456` contains the +AC store `102643E8 / 10264524`
and the +94 W8 stores. Neither W8 path executes. The two W8 objects
are available, F1+94/+A8/+AC are zero, no submit or terminal, owner
3. The next mode-specific checks are controller+1 and a positive
controller+4C ≤ frame ID (`103D2976 / 103D37A6`, clear +74 at
`103D29AA / 103D37DA`). Threshold is zero at the six subsequent
admissions and 12 on the later controller turn. **Next:** which
original scheduling/state transition admits +74=0 frames and enough
+AC entries before this builder? Do not assume F1 itself must supply
them or that reaching ID 12 alone suffices.

#### External checks, not imported implementations

- xioi Z6 II [waveform predecessor](https://github.com/xioi/z6iifw_patch/commit/e252d7348a163bb15f6d1ed86f859b48223884b2)
  and v0.5.0 [notes](https://github.com/xioi/z6iifw_patch/blob/dedd1e33172e4f0da0005fc309df92c217247b7b/docs/research-notes.md#L1476-L1516)
  and [wave_sample / wave_stable](https://github.com/xioi/z6iifw_patch/blob/dedd1e33172e4f0da0005fc309df92c217247b7b/z62_extensions/plugins/waveform_monitor.c)
  (`static`; working video waveform `hardware-reported` by their C1.70
  user only). Sample +714 then +718, recheck eight words, holder
  pointer and callback. +71C is the older hold in the notes.
  `wave_generation` identifies UI sessions and `wave_lock` protects
  the waveform map. Neither protects or dates native pixels.
- **Independent Z6 II test** (`emulated`, separate `avc_w8_holder.py`
  guest). Route 0 root `C1D66D5C / C1D697DC`. Stock pack
  `1026A446 / 1026A582` → slot `root+F8+88*i`, +18 Y/C pair, +84
  callback written at `103E46DC / 103E550C`, queued at
  `103E46F8 / 103E5528`. Enabled display, eight positions, four marked
  720×404 surface descriptors, no pixels, clear/copy shims, locks and
  lower display omitted. After pop, BLX `103E3736 / 103E4566` calls
  `10264591 / 102646CD` with `430F0005`, history +64 advances **before**
  +714 publication `103E375C / 103E458C`. Fourth turn retires oldest
  with `430F0009`. Separate `103E3C28 / 103E4A58` clears +71C once.
  Empty before input: no action. Empty after retire: old +714 moves
  to +718 **without** a new callback. This is a display packet, not
  the capture frame. Statically `1026A6FE / 1026A83A` can pass a
  frame+9C surface toward pack; nearby `1026B012 / 1026B14E` reads
  +12C for later recycling, not the initial append. No demonstrated
  holder → ready, metadata, RAW refill or AVC identity.
- JKWTCN Z7 II [submit_frames / codec_released / release_repeats](https://github.com/JKWTCN/z7ii-extensions/blob/dac7884addd0dd583ef516d9a498b33d21980f5e/extensions/plugins/movie_slow_shutter/movie_slow_shutter_frames.h)
  and [z72_raw_copy_status_once](https://github.com/JKWTCN/z7ii-extensions/blob/dac7884addd0dd583ef516d9a498b33d21980f5e/extensions/sdk/movie/movie_raw_source.h)
  (`static`): distinguish wake, uses, repeated pointers, slot and
  retirement. Z6 II records these separately; fresh bytes, matching
  plane generations and last use remain unverified here.
- [Mitsugoshi Z7 II handoff](https://github.com/Mitsugoshi/z7ii-qemu/blob/4128705d02c0a875604f001c2edd9259d68080c5/HANDOFF.md)
  (`static`): three supplied AppC readiness bytes, no resumed capture
  workers or second EXPEED. Disclose boot inputs; do not borrow flags
  or infer full Z6 II START. [Z8 release_e](https://github.com/XinmiaoZhao/NikonFirmwarePatch/blob/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/patches/z8precapture/firmware.c)
  (`static`): retain record identity through secondary writes. No Z8
  constants used; Z6 II +70 references outlive the observed shift.
- [Pinned qemu-expeed](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975):
  source checks and local phase, chroma and row patches unchanged
  (digests in `model`). [Later chroma lookup change](https://github.com/abaeyens/qemu-expeed/commit/2a29e303ead1888c52a3b2e3fcb9c70c4cb2e209)
  (`static`, `qemu/mipu_model.c`) concerns pre-tone luma, not list
  readiness. Not applied; physical order and MIPU `0x400` remain OPEN.

**Acceptance.** Sol (`gpt-6.2-sol`, high) supplied the holder replay
and investigated supplier candidates; the lead implemented and reviewed
the capture run. Independent `gpt-6.3-astra` (xhigh) used clean indexed
snapshots, both hash-checked masters, additional instruction and memory
observations and the negative schedules. Same `--trace` JSON byte for
byte; the folded retry control was independently expanded and checked.
Local results: both admission references and both new RAW replays
PASS. Public suite: 79 passed, 7 optional skips; 86 passed with the
local analysis tools. Dependency, tracked-file, graph and CLI checks
passed. Public tests do not execute either master.

On each build the separate regressions passed: 16 MIPU surface cases,
output-lane controls, 15-sample writer, single- and two-GOP pixels,
IIP producer, W8, refill controls (short, inactive, zero98) and lifetime
(uninitialized, column0, delay, redelivery, drain). The latter still
detects stale picture 61 and validates the 120-picture MOV. No new
comparison of the two bit-10 models. Those movies and the `1B0C` guest
are **not** continuations of F1. No second clip, exposure or N-Log claim.

<a id="avc-w8-companion"></a>
### From four companion rows to the first assigned capture graph

15 December 2026 · `static`, `emulated` · Continuation of `8008032`.

**Result.** The empty subscriber list in the
[RAW run](#avc-w8-raw) was a boot omission, not a shortage of buffers.
**Publication precedes the first assignment.** The controller's type-8
job prepares the four rows even though the first seven frames all skip
assignment. The subscriber copies them to the MIPU request. For the
tested mode-6 inputs F12 is the first frame with both a companion at
+AC and a W8 descriptor at +94. The first assigned graph then waits
for a channel reply. [Per-build traces and hashes](avc-w8-companion.json).

| EG master | Run / W8 assignment | Fourth subscriber append BL | First +AC / W8 stores | Last command write | Image completion / AVC submit / second clip |
| --- | --- | --- | --- | --- | --- |
| C1.62 | PASS / PASS | `102CE070` | `102643E8 / 10264412` | `10387B5E` | BLOCKED / BLOCKED / BLOCKED |
| C1.70 | PASS / PASS | `102CE424` | `10264524 / 1026454E` | `10388872` | BLOCKED / BLOCKED / BLOCKED |

Runtime hex, **C1.62 / C1.70**, subtract `10020000` for EG file offsets.
Frame ordinals, queue lengths and counts below are decimal.

#### Reproduce and distinguish the inputs

Use the [same private masters, model files and environment](../../README.md#replay-the-movie-path).
Run the old command pair without `--companion` as the original negative
control, then:

```sh
"$py" scripts/check_w8_raw.py C1.62 "$master162" --companion --check-trace
"$py" scripts/check_w8_raw.py C1.70 "$master170" --companion --check-trace
```

`--trace` instead of `--check-trace` prints one fresh build. The runner
checks each master against `BUILDS`. The record includes both module
hashes, qemu-expeed `663416a2eebf9ea67c6e4fd3bfe5e05606525975`,
H.264 source and four unchanged patch digests. No color-model update.
As in the [pinned comparisons](#avc-w8-raw), the transferable JKWTCN
method is to count references, uses and retirement separately; no
foreign addresses or live-view holders enter this experiment.

- **Bench:** six fresh guests per build. One uninterrupted guest for
  `normal` from F1 through the channel wait. Retain the RAW run's
  startup windows, command-1 prefix, service omissions, chosen factory
  and capture-tick cadence, allocator, mapped zero storage and task
  scheduling. The enclosing writer harness already opens a temporary
  file; this does not demonstrate a sample, movie STOP or close.
  The bench dispatches receiver turns, supplies task stacks and runnable
  TCBs, not graph states, list contents, owner masks or event replies.
- **Boot differences:** `avc_w8_admit.py` executes the selected resource
  loops, now also for 1F, and an earlier pool entry. `avc_w8_prepared.py`
  adds job 9, both MIPU task contexts and bounded device setup. 13
  mailboxes, 55 event slots and 32 mutexes. Do not initialize the old
  selector scratch at `200026BC`: it overlaps event slot 54. The live
  configuration is `31600000`. Platform handles E8/156/152 have scratch
  storage; power status `0428700C` stays zero at setup. Port and
  device registration, lookup, callback stores, event
  creation and chip-start writes execute in slices, without guest OS
  boot, vector setup or loading a device program.
- **Model:** the channel registers are mapped memory, not a responding
  device. MIPU setup and GO are observed; no frame DMA is scheduled.
  The IIP observer records 84 writes at the first job and 264 by the
  end, zero modeled transfers. No RAW bytes, generated images or
  successful device replies are supplied. `seq` and F labels identify
  trace observations and factory issues, not pixel generations.

#### What was missing before the builder?

1. The old entry `10263EAE / 10263FEA` constructed W8 but skipped the
   preceding ten bytes at `10263EA4 / 10263FE0`. These call
   `102CC806 / 102CCBBA` with (pool `C235BC30 / C235E870`, **1**, 8).
   Pool+0 is the subscriber count. The 8 initializes list-node reserves,
   not eight image buffers. An initial empty teardown/release is **before**
   reservation, not the end of use. At `102669DE / 10266B1A` Nikon
   requests four records from common resource 19. Registration
   `102CD0CA / 102CD47E` installs the refresh and copy functions (+8/+C)
   and adds four descriptors to +10.
2. Each descriptor holds an allocation-record pointer at +4, index at
   +8, cached base at +C, transient field at +10 and metadata including
   the base at +1C. Four different allocation records cover
   `[8AF14400,8AF4A400)` in steps of `D800`. These are **not** RAW
   (+68), its +130 mirror, W8 (+94) or card (+A8). The `raw[].companion`
   pair inherited from the earlier trace names the **+130 mirror**,
   not this pool. `companion.events` here follows only the +AC pool.
3. After the same RAW 3→3→4 wait and shift of 3 at depth 7, type 8
   `1026527A / 102653B6` takes F1 and count 4. F1+AC is null.
   Four calls at `102653E0 / 1026551C` use `102CE0B6 / 102CE46A`:
   pop +70 if available, otherwise rotate (`102CE02A / 102CE3DE`).
   Here +70 starts empty. Pop +10, refresh via +8 with R0=0, append
   the same pointer to +10, stage it at +50, then append the original
   pointer to `pool+90+20*i` for each subscriber `i < pool[0]`.
   The +C callback copies eight words into `job_data+1C4+20*i`.
   The snapshots and actual destinations agree. These are descriptor
   bytes, **not** the contents of the backing spans.
4. Type 8 sends `42193081` to mailbox 11. Job 8 command 4 replies
   with mask 4. The builder called from `10265BB0 / 10265CEC` sees
   nonempty +90 and count 4. `102CE16E / 102CE522` removes the four
   references in order, copying the same rows to
   `request+18+20*i` (`C235C354 / C235EF94`). The RAW references at
   request+8 are D,A,B,C of the **RAW** ring. The four +AC rows stay
   staged at +50. A different W8 pool also has four rows at +50 and
   +90. Its subscriber copies them before the next controller wait.

**Correction to “four free, zero prepared.”** +10 is a rotation, not
an exclusive free list. With only the constructor omitted (`omit`,
even with profile 4) +10 **and** +50 contain A,B,C,D, subscriber count
is zero and +90 stays empty. `10264F0E / 1026504A` takes the empty
branch. Result 0, no RAW copy. The old reference remains unchanged.
The absence of a frame+AC assignment is not the reason for this failure.

**Causality.** `delay` stops inside the producer immediately before
the fourth subscriber append. +50 contains four, +90 three, the lane is
parked, no type-8 send yet. This is **not** a consumer observed waiting
on a three-item queue. Execute the same BL with the untouched fourth
pointer: only +90 and the observation count advance. Resume through
the ordinary send, worker and consumer. The runner requires equality
with the entire normal result before retaining just the pause. Separately
`early` stops a fresh guest at the identical PC and calls the builder
**in isolation** on another stack. With four RAW references and four
staged rows, nonempty +90 still fails `3 < 4` at `10264F18 / 10265054`.
Result 0, lists unchanged, no continuation. At four, the real path
returns 1. The original caller does not branch on that return alone.

#### Which setting allows the controller to finish?

The historical profile 2 and the current mode number 6 are different
inputs. In `profile2`, even with the constructor and resource iteration
1F, both common and selected table pointers for 1F are zero. The builder
succeeds but the two output-0 descriptor stores at `102669CE / 10266B0A`
both get zero. Request+370 enables the path, request+34C is null.
Stop **before** `LDRH r3,[r3,#1A]` at `102BF8EA / 102BFC9E`.

In `normal` the original caller `10314E8A / 103157FE` executes the
selector `10314E28 / 1031579C`. With CFG+2795=0, family byte 1 and
CFG+4D5=1 (not 2), it selects **4**. +4D6=0 is not consulted on this
branch. Run into the packer through `STRB` at `10314D86 / 103156FA`,
then pass its stack parameter to the bounded resource loops. Table
`1197AFAC / 119938F4` supplies 1F (`F0FCA800`, length `45A800`);
the two output-0 descriptors repeat in A,B,A,B order. Neither is
the 19 companion nor the 1A W8 surface. This selection is conditional
on the bench configuration, not a general rule for Full HD.

1. Job 9 command 4 (`42193081`) posts mask 2. MIPU `42190802`
   carries the same request pointer. The peer processes `42190810`,
   acknowledges the primary, and the primary callback posts mask 1.
   The controller resumes its mask-2 wait and takes mask 1 immediately.
   The helper returns 1 at `103CDDF2 / 103CEC22`; the lane waiting
   for `10000000` is runnable. These are task replies, not image completion.
2. **The threshold was calculated earlier**, during the first controller
   turn. `changes` records value changes, not identical stores. F1 also
   writes zero over zero. From `103CDD62 / 103CEB92`, F1 ID 1 + 4 + 1
   gives 6. The newest ID 7 exceeds 6, so store 8. The alignment test
   advances once to 9, then adds 4−1 to give **12**. After configuration
   F7 is still below 12 and is not reassigned.
3. In controller state 1, mode 6, `103D28EE / 103D371E` first writes
   byte 1 at argument+74. At `103D2976 / 103D37A6` test signed
   `threshold > 0 && id >= threshold`. F1–7 saw zero, F8–11 see 12
   but are too early. At `103CDA4E / 103CE87E` the nonzero byte skips
   the BL. F12 satisfies both comparisons, sends `4000`, resets +4C,
   and stores 0 to **the same argument** at `103D29AA / 103D37DA`.
   The gate now executes `1026431A / 10264456`. This is a per-frame
   route, not a pool-ready flag. No general meaning assigned to value 2.
4. The next controller turn sees `5000` including the factory's `1000`.
   Jobs 9 and 8 get `42193083` and return masks 20 and 40. Mask 40
   alone leaves the second waiter parked. `42190803 → 42190804`
   supplies 10, satisfying 50. Nikon writes 1 to `20380008` and enters
   state 2 (`103CDA38 / 103CE868`). F13–18 now write 0 directly at
   `103D28CA / 103D36FA`. The IIP start workers are suspended after
   their callbacks, not treated as finished image jobs.
5. **Counterexample (`defer`):** repeat through the identical F12 issue,
   schedule F13 *before* that controller turn. +4C=0, state 1,
   `5000` still pending. Same ID 13 and argument address, but +74=1,
   all three fields zero and +50 unchanged. Merely passing 12 does
   not open the route for subsequent frames.

#### Assignment, outstanding owners and first missing reply

In `assignments` the first four rows are F8–11. The remaining seven are
F12–18. First identity: frame `30037000` → graph `30037800` → argument
`30038000`, whose +C points back to the frame. The +AC acquisition
`102CE0F8 / 102CE4AC` pops +50, **not** +90. R0 and both the immediate
and later readback of the stores agree.

| Frames | +AC descriptors (both builds) | Other references |
| --- | --- | --- |
| 12–15 | A=`31430C60`, B=`31430C88`, C=`31430CB0`, D=`31430CD8` | +50 drains to zero; four different W8 descriptors. |
| 16–18 | A, B, C again | F12–14 still point to A, B, C. +10 ends D,A,B,C. +70 and +90 each hold A,B,C. |

When +50 is empty, the normal acquire path rotates +10, publishes
to +50/+90, appends the same pointer to +70, then takes +50. No
manual refill. +30 and +130 stay empty in this pool. The late accesses
to each A/B/C descriptor are reads of +4/+8/+10 and writes to
+8/+4/+C/+10 in refresh. Allocation, index, cached base and metadata
are unchanged. There are seven different W8 and card descriptors,
but W8 plane addresses alternate between Y `EDB82C00` and `EF5A6A00`,
C at Y+`22C2C0`. W8's +70/+90 also retain its last three descriptors.
No +AC backing access in the monitored post-builder window. This is
one complete **rotation**, not seven completed uses, safe pixel reuse
or a bound on live references.

- The scheduler restores the original F1 wait and processes the actual
  graph packets and source turns through F12, not an entry at node 2.
  F1 first lost mask 4 (`7→3`), still active. F1–11 finish with
  graph membership `4→0` and owner `3→1`, **not free**. Source list
  ready+40 still contains F1–12. F12–14 are active, F15–18 pending;
  F17 has mask 7, the other six have 3. No assigned +AC was cleared.
- F12 lane 1, column 0 takes packet `30037918`. The graph reaches
  table reads (252 distinct addresses, `15F1FDE0…15F1FF46`, mapped
  zeros) and device 14B, channel 154. At `10243832 / 1024396E`
  the command is (2, 0, `C237288C / C237550C`). At MMIO `24061100`
  the observed offset/value sequence is 00/1, 04/3, 10/4, 40/0,
  44/pointer, **08/1**. The kernel parks the actual task `31100300`
  on the group at `C1806EC0` (handle `01000036`, mask 1, mode 1,
  timeout `FFFFFFFF`, no bits). No reply in this harness. This does
  not establish how complete QEMU or physical hardware responds.
- **Next (static only):** channel callback `102435E2 / 1024371E`
  is installed at port+0C. Its low-byte-zero arm at
  `10243640 / 1024377C` services the port then sets mask 1 at
  `10243656 / 10243792`. What device action delivers that callback
  for this request? No injected SET or callback. The single-row path
  at `10269A18 / 10269B54`, last consumer, real return and AVC submit
  remain unobserved. Physical MIPU `0x400` is a separate OPEN question.
- **Isolated only:** after saving the delayed guest's final evidence,
  run the disposal prologue and just the +AC arm (`10266E06 / 10266F42`)
  for each assigned frame. Mode 6 branches around the release call at
  `10266E70 / 10266FAC`, clearing one field at a time, without changing
  the lists or the other aliases. A separate drain at
  `10266CDE / 10266E1A` removes the six +70/+90 references, not the
  four rotation records or their allocations. Never resume this guest.
  These slices establish local semantics, **not** a natural last use.

#### Verification

Sol (`gpt-6.2-sol`, high) supplied the read-only pool observer and
traced the selector. The lead integrated capture, tasks, controls and
validation. Independent `gpt-6.3-astra` (xhigh) replayed both masters
on a clean snapshot, inspected the instructions, read both assignments
back after the stores and independently ran the three-row builder and
delayed-controller counterexamples. These controls are included above.

On both builds the unchanged RAW schedules (including the thousand
retries with no F4 and the 3/4/6/7 alignment cases), all six new
schedules, pool origin, admission, 16 MIPU surface cases, live IIP
producer, W8, refill and lifetime replays passed. The separate MOV
checks still decode 120 pictures and reject stale picture 61. They do
not continue this graph. No second clip, physical exposure or N-Log
claim. Repository, dependency, graph and CLI checks passed. Of 92
public tests, 85 passed and 7 skipped without the optional xioi analyzer
(3), pinned arm64 converter (1) and patched converter (3). All 92
passed with those tools. Public CI does not run the private masters.

<a id="avc-w8-port"></a>
### F12: mailbox acknowledgement, reply and the next image barrier

15 December 2026 · `static`, `emulated` · From `a2ba387`.
[Per-build trace](avc-w8-port.json) · [silent control](#avc-w8-companion).

**Result.** One request, **two waits on different objects**. The first
IRQ acknowledges the send. The second delivers nine words. Nikon accepts
the first word as status, even when the signal belongs to the preceding
request. The pinned peer does not execute Core B's program. Lane 1
returns; lane 3 then times out and F12 follows the skip path, not the
single-row image path. Neither a zero status nor graph return proves
that anyone read a pixel.

| EG master | Request / ACK / reply / both waits | Status consumer | Lane 3 wait → skip | Operation / pixels / AVC | Last use |
| --- | --- | --- | --- | --- | --- |
| C1.62 | PASS (conditional transport) | `102B80E0` | `10269372 → 1026939A` | BLOCKED | OPEN |
| C1.70 | PASS (conditional transport) | `102B8494` | `102694AE → 102694D6` | BLOCKED | OPEN |

PCs, addresses, byte spans, offsets, masks and channel IDs below
are hex, **C1.62 / C1.70**. EG runtime base
`10020000`; subtract it for file offsets, **not** for MMIO or RAM.
F numbers, counts and timer intervals are decimal.

#### Replay and evidence boundary

Start with the [existing private masters and offline model inputs](../../README.md#replay-the-movie-path).
Also place Arne Baeyens' [expeed6_dsp.c](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_dsp.c)
in `work/vendor/frontend-model-663416a2/`. The [adapter](../../scripts/w8_ipcu_model.py)
requires SHA-256 `36b7a49636ca4e9c6cf5047bd4c25d19f6ac58c6823f0257764d962b054eb6bb`.
It compiles the original `ipcu_read/write/answer` with a temporary
[GPL host shim](../../scripts/w8_ipcu_probe.c). No change to the pin or
image patches. The model is **IPCU unit 1 inside the SoC**, not evidence
of another EXPEED or an LLI exchange.

```sh
"$py" scripts/check_w8_port.py C1.62 "$master162" --check-trace
"$py" scripts/check_w8_port.py C1.70 "$master170" --check-trace
```

`--trace` prints one new run instead. Each schedule starts fresh. Before
sharing observations the runner compares assignments, markers, accesses,
frame/queue state and the entire first parked graph with the old trace.
`operations` records (PC, R/W, device-relative offset, value); `steps.mmio`
counts completed bus operations. `edges` use half-open ranges in that
log. `effects` includes same-value stores. `frame` identifies the subject
of each step, changing at F13's `next_send`. `fields` follows F12;
`initial` plus `graph.changes` records the frame delta. The binding
control differs only in `other`; table controls retain only differing
table evidence. No variable addresses or timestamps are discarded.

- **Bench:** the previous mode-6 boot slices, native profile 4 selection,
  heap storage, MMIO mappings, capture ticks and FIFO task turns. No
  supplied frame contents, callback result, owner, event bit, or image
  IRQ. `arg+74` is per-frame routing. The threshold 12 is conditional
  on these inputs. F1–11 finish with owner 1; F12–14 are active and
  F15–18 pending at the first wait. The separate MOV guest is not joined.
- **Model:** SEND arms one timer. At 50,000 virtual ns it asserts ACK
  then reply, **not** two independent job timers. For `ack` only, stop
  this callback at its first IRQ assertion, before it creates mailbox 7.
  The isolated echo test sends `5A17`, checks eight following zeros and
  an untouched tenth sentinel. This is not a Nikon command.
- **Dispatch:** the bench supplies CPU peripheral-base reads per
  [expeed6.h](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6.h),
  the IRQ stack, exception entry and chosen asserted level in GICC IAR.
  Nikon constructs the GIC pointers, installs both vectors via
  `80430200` and enables CPU 0. [IRQ bridge](../../scripts/avc_w8_irq.py):
  run `10100018` through the original handler, bridge SVC 7 through
  the guest vector and check EOI. Restore the interrupted context, not a
  scheduler tail. As before, SVC 6 dispatches to original kernel services;
  saved blocked stacks resume only after the TCB becomes runnable.
  These are controlled deliveries, not a full machine boot or measured
  interrupt latency.

#### The first request, before any response

[Publisher observer](../../scripts/avc_w8_payload.py). F12 frame
`30037000` → graph `30037800` → argument `30038000`. Lane 1 column 0
receives `30037918`. At `10269A0C / 10269B48` the graph passes a
static record containing frame+68's RAW descriptor and **this frame**.
The full branch of `102B8084 / 102B8438` uses packer
`102B7E46 / 102B81FA`. The extra-pass field is zero.

| Object | C1.62 | C1.70 | Observed use |
| --- | --- | --- | --- |
| Envelope | `C2372880` | `C2375500` | `5E8`-byte cache range: leading 1→0, byte +4 = 0, pointer +8 |
| Pointed request | `C237288C` | `C237550C` | Remaining `5DC` bytes; 60 stores, last byte +581, **not** a fully populated schema |
| Row storage | `C2372E80` | `C2375B00` | Separate `1500`-byte range; 21 pointers at request+50C, spacing 28 hex |
| Sender | `10244618` | `10244754` | Clears stack area, writes words +4/+8 and byte +0 at `31103F58` |
| Post → SEND PC | `10243832 → 10387B5E` | `1024396E → 10388872` | `[2,0,pointer]`; only the last two words enter DATA |

The first byte is a **word count**, not a proven opcode. The sender
gets zero from the envelope byte. Neither command semantics nor the
meaning of every packed field follows from this. Request+8 is **not**
initialized as a result by the packer. After a successful second wait
and a zero envelope byte, Nikon itself copies the reply there.

**Table provenance.** The resource-50 setter `102FA582 / 102FADBA`
publishes `C7F00000`. Nikon adds `11FDE0` and translates the address to
`15F1FDE0`. The bench maps separate zero storage, not real coherent
calibration bytes. The [whole-resource recipe](mipu-avc-frame-identity.md#resource50-fill-command)
would put the source at `13F9FDE0`; the first `CA100`-byte slice does
not reach it. This run performs no such fill. At `102FF96C / 103001A4`
the code uses a `170`-byte cache range, but reads only `168` bytes:
144 signed bytes and 108 signed halfwords (last start `15F1FF46`).
For source column `i=0…11` and row `j=0…20` the observed word is at
`rows + floor(i/2)*0x380 + j*0x28 + (i%2)*4`. Inside marks `81` and
`8123` at offsets 0 and 90 hex change exactly the first word and
word at +1E0 by sign extension. A mark at +168 changes neither.
The row hash changes only inside; the inline request hash and SEND
stay fixed. This tests pointer indirection, not valid table contents.

**Program boundary.** At `102445DE / 1024471A` the skipped transfer
would use `122A4F38 / 122BD960`, length `27800`, destination `80300000`.
Same SHA-256 `3d4ec1c8d56984cc296d732cd5d9dc06b5fdcaeb74b811cd92f3c013dbfe4dac`.
Both slices actually write `8030C000` to `24060014`. A start register
write is not a download. The peer does not execute this image, dereference
DATA[1], consume the table or produce any job output. No claim about its
ISA or unseen command handler.

#### Transport and the counterexample

The boot now includes the `0x14`-byte channel `0x154` RX descriptor copy
from `C1806EF4` to `C1CEE6BC / C1CF113C` (tail `1024369A / 102437D6`).
Without this step the separate RX unit field is zero. This is a port
descriptor, not the pointed request. The unit-1 table row
`1078C9FC / 1078F57C` selects `24061080/84`. The write of 1 goes to
**MMIO** `24061000 + 100 + 08 = 24061108`, not an instruction address.

| Native path | C1.62 | C1.70 |
| --- | --- | --- |
| ARM IRQ → wrapper | `10103674 → 101071D8` | `101036A8 → 1010720C` |
| E3 / E4 Thumb ISR | `10387864 / 1038785E` | `10388578 / 10388572` |
| Dispatch → channel callback | `103877F4 → 102435E2` | `10388508 → 1024371E` |
| ACK SET / reply listener → SET | `10243656 / 10244588 → 10244592` | `10243792 / 102446C4 → 102446CE` |
| Reply word → request+8 store | `C1D3F064 → 1024467A` | `C1D41AE4 → 102447B6` |

1. `silent`: at 49,999 ns TCB `31100300` is still linked on
   `200026A0` (handle `01000036` in `C1806EC0`). Mask/mode 1/1,
   infinite timeout. `FFCE0000` alone is not expiry.
2. `normal`: the timer raises both lines. Service **only E3** (SPI
   195+32). MBADR0=100; callback (0,0) reads +138=2, clears +134=2,
   SETs mask 1 (bit 0). The same task returns 1, releases mailbox 0 and parks
   on **another** object, `200026C0` (handle `01000037` in
   `C1808D24`), mask/mode 1/1, 10,000 ticks. IRQ1 remains high.
3. Deliver **E4** (196+32). MBADR1=480; callback (1,7) reads nine
   words from +4C0…+4E0, clears +494=2 and passes the counted copy
   to the listener. Word 0 echoes outgoing DATA[0], the rest are zero.
   SET, return 1, clear the reply bit, load → store → read of status
   zero. The builder returns 1 and clears the leading word. Lane 1
   completes `10000000` with the original graph. `early` services E4
   then E3 before either wait. Both bits persist until consumed;
   the transport bit is cleared **before the next SEND**.
4. `ack` produces no reply. Only the first wait succeeds. In
   `held/late/prior` both levels are generated, but IRQ1 is not
   serviced before expiry. The kernel deadline queue keeps the TCB
   asleep through tick 10104 and releases it at 10105 (start 104,
   timeout 10000 plus one quantum). The builder returns **0**, no
   status transfer occurs, yet the graph caller still returns through
   the same lane. Kernel ticks and virtual device ns are independent.
5. The same lane then accepts F13 packet `3003C918` for graph
   `3003C800`, another RAW descriptor, same TCB and same static
   request address. Mailbox 0 is released on ACK. A reply bit can
   survive the next SEND. `held` and `late` match through F13 SEND. Hold E4:
   F13's ACK alone leaves it blocked. Dispatch **F12's pending E4**
   after F13 SEND but **before** the second timer fires: the first
   object's wait is unchanged, the second object's bit is now 1.
   F13 gets its own ACK and accepts status zero **without servicing
   its own E4**. `prior` delivers F12's E4 even before F13 enters
   the sender, with the same result. No request token comparison
   on this route. No invented foreign channel or duplicate IRQ;
   this is a delayed level, not proof of device behavior in flight.

#### First actual consumer and lifetime

[Continuation](../../scripts/avc_w8_port.py). The first proven consumer
of the **reply** is the listener, then the sender and builder. It is
not an image consumer. The next independent wait is lane 3 column 0,
TCB `31100500`. The cell `C1864360 / C18647D8` holds handle
`01000001` for kernel object `20002000`. Only
`20000000` is present against mask `81000000`. After 1000 ticks plus
one quantum the kernel returns failure. The caller tests the sign of
the **unchanged output pattern** initialized to `81000000`, not a
received high bit. It sets argument+4 to 1. Remaining queued nodes
finish via skip. No entry at `10269A18 / 10269B54` or AVC submit
`10486644 / 10487514`.

- **Next candidate, static:** `10263BCC / 10263D08` tests `42193081`,
  argument bit 0 and a signed counter. A positive count is decremented;
  only the other arm SETs `01000000` at `10263BF8 / 10263D34`.
  The earlier register slice ended before its installer. `bind` runs
  the original final load and tail branch into `102B8256 / 102B860A`:
  the cell `C1864844 / C1864CBC` now holds the Thumb listener. Still
  no call. The count was set to 1 at `10265916 / 10265A52` and stays
  there. Earlier `42193081` configuration replies use different callback
  pointers. **OPEN:** which live job delivers qualifying reports before
  this deadline? The START workers are still suspended after publishing
  their replies. No manual listener entry, IRQ synthesis for image
  completion or assumed dependence on Core B.
- **Observed terminal:** `43080001` reaches `103D24BE / 103D32EE`.
  Membership +6C goes 4→0. The skip arm calls disposal at
  `10266D22 / 10266E5E`. F12's W8 record `31430D68` then descriptor
  `31430D00` reach the heap wrapper. Both exit at
  `1034B354 / 1034C278` without matching either arena: the bench
  supplies storage, not registered native heaps. **Requests**, not
  successful frees. Nikon clears +94, +A8 and +AC, then changes
  owner 3→1 at `1032627A / 10326BEE`. +68 and RAW mirror +130
  persist. The old `raw[].companion` names that mirror, not +AC.
- **Still shared:** F12–18 initially hold A,B,C,D,A,B,C. Mode 6 clears
  F12's A without releasing the allocation. F16 still holds A, B and C
  retain both aliases. Rotation (+10) is D,A,B,C, not a free list;
  staging (+50) empty, history/subscriber (+70/+90) A,B,C. The W8
  queues retain the last three descriptors. Seven distinct W8 allocation
  records reference two spans (base `EDB82C00` or `EF5A6A00`, length
  `1A23E00`, C at +22C2C0). The guest reads F12's +AC field in disposal,
  not its backing. No observed CPU read/write of `8AF14400…8AF4A3FF`
  or either W8 span, no model image I/O. F labels are observer ordinals.
  Neither first backing read nor last use of a generation is established.

**Method, not a port.** The [external evidence registry](../RESEARCH.md)
distinguishes retained inputs and codec release. At JKWTCN
`dac7884addd0dd583ef516d9a498b33d21980f5e`,
[codec_released / repeat_retained](https://github.com/JKWTCN/z7ii-extensions/blob/dac7884addd0dd583ef516d9a498b33d21980f5e/extensions/plugins/movie_slow_shutter/movie_slow_shutter_frames.h)
check pending references and actual use separately;
[z72_raw_copy_status_once](https://github.com/JKWTCN/z7ii-extensions/blob/dac7884addd0dd583ef516d9a498b33d21980f5e/extensions/sdk/movie/movie_raw_source.h)
distinguishes token, index, address and cursor. Here we log aliases,
allocations and accesses separately. Neither the foreign addresses nor
a generation token were imported.

#### Verification

Sol traced the publisher and implemented the pinned adapter. The lead
integrated IRQ delivery and replay. Independent `gpt-6.3-astra` (xhigh)
reran all ten schedules on each master, checked guest IAR, EOI, kernel
SET and the sign branch, and tested an additional cut: in a temporary
observer, use `fire(ack_only=True)` only for the second timer (deadline
100000 ns) and check the remaining IRQ levels accordingly. With **no
new reply generated**, `late/prior` still complete F13 with both lines
low; `held` still blocks. That extra control is separate from the
recorded full-peer runs.

The [old RAW](#avc-w8-raw) and six [companion](#avc-w8-companion)
controls remain unchanged. The former preserves 3→3→4, alignment
at seven, and the 1000-retry fallthrough without a fourth entry:
`041B0080(argument)` via +54 at `10268D4A / 10268E86` is **not**
the post-submit `041B0080(frame)` via +58 at `1026B106 / 1026B242`.
Companion `delay` holds the fourth publication, not a waiting consumer;
its `early` is an isolated builder test, not the early-IRQ schedule.

On each master these controls, first admission, 16 MIPU surface cases
and the separate lifetime replay passed. The latter checks 120 decoded
pictures and stale redelivery, not a movie from F12. Two clips, physical
`0x400`, sensor exposure and internal N-Log remain unverified.

Repository, dependencies, graph and CLI checks passed locally. With
optional tools: 97/97 tests passed. Without them: 90 passed, 7 skipped
(three pinned xioi analyzer tests, one arm64 converter and three patched
converter tests). Public CI does not replay the private masters.

<a id="avc-w8-lane3"></a>
### F12: what wakes lane 3, and which pixels actually move?

15 December 2026 · `static`, `emulated` · Baseline `7305e79`, integrated on `b1d9265` (workflow change only).
[Trace for both masters](avc-w8-lane3.json) · [prior transport controls](#avc-w8-port).

**It is the live IIP interrupt path, not another mailbox reply.** In
this schedule the first qualifying report for bank 8 consumes a shared
count of one. The second signals the group on which F12 is sleeping.
The original graph takes the non-skip path. This extends, not replaces,
the `bind` result above: registration and resuming the three START
workers alone do not produce that signal.

| EG master | Live reports → F12 wait | W8 reads → W3 pixels | F12 AVC gate (zero branch) | Companion pixels / Core B program | Last use |
| --- | --- | --- | --- | --- | --- |
| C1.62 | PASS | PASS (model) | `1026B0B6 → 1026B0D0`, BLOCKED | BLOCKED | OPEN |
| C1.70 | PASS | PASS (model) | `1026B1F2 → 1026B20C`, BLOCKED | BLOCKED | OPEN |

PCs and addresses below are hex, **C1.62 / C1.70**. EG load base
`10020000`; subtract it for file offsets only. F numbers, job numbers,
dimensions, counts and times are decimal. The [runner](../../scripts/check_w8_lane.py)
verifies both master SHA-256 values against the established records
and compares the prefix against the [port trace](avc-w8-port.json).
Use the same [local inputs and model checkout](../../README.md#replay-the-movie-path)
and [IPCU source](#avc-w8-port). No camera, firmware distribution or download step.

```sh
"$py" scripts/check_w8_lane.py C1.70 "$master170" --check-trace
"$py" scripts/check_w8_lane.py C1.62 "$master162" --check-trace
"$py" -m unittest discover -s tests -p test_w8_lane.py
```

`--trace` prints one build. Each schedule has its own guest and
temporary disk. **Within** a schedule the [observer](../../scripts/avc_w8_lane.py)
continues the same guest, including its FIFO packets, workers, register
state and saved wait. It does not enter the listener, seed the counter,
set a lane bit, supply a wait result, fill in a frame flag or move an
owner. The trace shares equal prefixes and unchanged controls only
after comparing them in the runner. `packets` gives words +08 through
+18; `replies` and `irqs.path` give PC, R0–R3 and return PC. `decisions`
gives PC, R0–R3, saved flags R5 and the count. `timeline` is the F12
kernel wait, not device timestamps.

#### Command replies and live reports are different paths

1. **Setup.** The original installer (`102B8256 / 102B860A`) stores
   `10263BCD / 10263D09` at `C1864844 / C1864CBC`. The type-8 builder
   loads it at `102BB36C / 102BB720` and sets both descriptor +4 and +8.
   The first word is 1000. On C1.62 a monolithic Unicorn run skipped
   stores following the Thumb clear and produced an empty header. We
   rejected that run. On **both** builds the observer now stops on the
   actual BL (`102BB35A / 102BB70E`), checks its return to PC+4 and
   the 64 cleared bytes, then observes the original loads and stores.
   No pointer or return register is repaired by the host.
2. **Commands.** Receive `102E438A / 102E4696` and activation
   `103B6942 / 103B769E` run command 4 for jobs 8 then 9. Their
   `42193081` replies go through message+0C to `102650E4 / 10265220`
   and `10264590 / 102646CC`, **not** to the image listeners. START
   (command 1, jobs 9 then 8) reuses the packets with ID `42193083`.
   The retained message+14 points at the descriptor; the worker's
   list at job+3C starts at descriptor+40.
3. **Run the suspended workers.** The harness supplies distinct empty
   TCB storage at START, as for the controller. After their real
   START replies these are runnable (state 1), stopped by the observer,
   not waiting. With F12 parked, restore each saved context once.
   All three enter real indefinite waits (state 2, empty bits, TCB at
   the waiter head). They remain there even when F12 advances. No
   waiting thread was made runnable by the bench.

| Worker (object) | TCB, saved SP | PC after reply | Command queue | Next event handle / mask |
| --- | --- | --- | --- | --- |
| IIP 9 `C1D4FBC8 / C1D52648` | `31200900`, `31203FD0` | `103B65C8 / 103B7324` | `0100000B` | `01000032 / A` |
| IIP 8 `C1D4FB80 / C1D52600` | `31200800`, `31202FD0` | `103B65C8 / 103B7324` | `0100000B` | `01000019 / A` |
| MIPU `C1D4FEB8 / C1D52938` | `31200A00`, `31204FD0` | `102E6F92 / 102E729E` | `0100000C` | `01000034 / 150` |

The report is a **synchronous call with register arguments** from the
ISR, not a new task message. The initial pending status `(1,0,0)`
signals `01000004` mask 2, with no report. With the native IIP starts
`131/121` and both IN_MODE fields 3, two calls to the pinned
[expeed6_iip_lv_frame](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_iip.c)
select ring rows 0 then 1 on both channels. Each ends with status
`(0,0,073C)`: `400 | 114 | 228`. The pinned model asserts level on
**any** nonzero status, even with +10/+14 zero. This is the live
callback, **not** the one-shot `expeed6_iip_job_done`. Neither status
nor its `400` bit is MIPU's refill condition.

**What the bench schedules.** [probe_live](../../scripts/movie_iip_probe.c)
calls the LV callback with temporary timer storage. No autonomous
`lv_ns` cadence or next due time is simulated. The bench chooses when
to service the model level, presenting the three status words at the
existing [Producer.irq](../../scripts/avc_producer_stream.py) boundary
and entering the original ISR on the IRQ stack. This is not a test of
GIC delivery for IIP. The two IPCU IRQs still take their separate
[transport path](#avc-w8-port). The pinned IPCU timer's 50,000 ns,
host LV turns and Nikon kernel ticks are distinct clocks.

| Original operation | C1.62 | C1.70 | Observed value |
| --- | --- | --- | --- |
| Read `20100018/1C/20` and acknowledge by writing back | `103BE7C8` | `103BF564` | W1C both times, level drops |
| Translate through 15 mask pairs at `C1801E38` | `103BE80A` | `103BF5A6` | `41051003, 05AB` |
| Split by job configuration | `103B67F0` | `103B754C` | `(0B,0,0)` then `(2B,1,0)` |
| Mask and lookup | `10389F74` | `1038AC88` | `flags & 4045 != 0`; forwards full flags |
| Bank 8 +28 → message → descriptor | `C1D4F770 → C2375280 → C23752B8` | `C1D521F0 → C2377F00 → C2377F38` | job config bytes `00 03 03` |
| Bank 9 +28 → message → descriptor | `C1D4F7A0 → C2375458 → C2375490` | `C1D52220 → C23780D8 → C2378110` | job config bytes `01 03 02` |
| Selector zero → adapter → BX descriptor+4 | `102E449E → 102E6708 → 102E6720` | `102E47AA → 102E6A14 → 102E6A2C` | constructs `42193081`, not the current START ID |
| Bank 8 listener | `10263BCC` | `10263D08` | `(42193081,0B)`, bit 0 set |
| Bank 9 listener | `10263C10` | `10263D4C` | `(42193081,2B)`, different SET including `02000000` |

Raw LV bit `4` maps to flag `1`. Bank 8 takes the low flags
(`05AB & 401F = 0B`; config byte 3 selects the `3000` extension,
zero here). The subscription is an intersection test, not a mask
on the forwarded argument. In the **conditional** `filter` control,
only raw bit `40` is presented at ISR entry, mapping to flag `4`.
It passes the subscription and enters the same listener, sets +78
to 1, but leaves count 1 and never signals the lane. This diagnostic
is not a model frame and is never used to continue F12.

#### Which report wakes the task?

The frame-1 setup (`10265898 / 102659D4`, returning to
`103CDDF2 / 103CEC22`) writes 1 at `10265916 / 10265A52` to
**group cell** `C1864360 / C18647D8` plus AC. This is not frame+AC.
In the observed stream it is a shared count of initial qualifying
notifications to skip, not a number of jobs remaining. The only other
observed store is the decrement at `10263BE8 / 10263D24`. Neither a new
ring row nor F13 resets it. A new setup could reinitialize it; this
window does not enumerate every possible writer or session.

F12 = frame `30037000`, graph `30037800`, argument `30038000`.
Packet `30037970` waits on TCB `31100500`, handle `01000001`,
object `20002000`, mask `81000000`, timeout 1000. The output initially
contains the mask. `FFCE0000` while parked is not a completed return.

| Kernel tick | Operation | Count / +90 | Group bits | F12 |
| --- | --- | --- | --- | --- |
| 104 | Park, resume workers, clear initial status | 1 / 0 | `20000000` | state 2 |
| 104 | First LV row and ISR | 0 / 0 | `62800000` | state 2 |
| 104 → 1104 | Next row, hold the new level high | 0 / 0 | `62800000` | state 2 |
| 1104 | Deliver that IRQ in `live` | 0 / 1 | `63800000` | state 1, wait output `63800000` |
| 1105 | **Instead** keep it pending in `held` | 0 / 0 | `62800000` | timeout, output still `81000000` |

For the first report the signed count is positive. For the second,
it is zero: Nikon increments +90 at `10263BF4 / 10263D30` and calls
SET at `10263BF8 / 10263D34` with the group cell and `01000000`.
The other flags do not intersect the wait mask. Both qualifying
reports also signal the separate +2C group with 4. The **same**
F12 waiter resumes at `10269376 / 102694B2` with return 1, clears
`01000000`, resets +90 at `10269390 / 102694CC` and tests a nonnegative
output. In the timeout arm it returns 0, tests the unchanged negative
pattern and sets argument+4 to 1. This is delivery versus non-delivery
of the very same pending level, not different pixels or a longer timeout.

#### Actual data before the wake

**Native setup, modeled bytes.** The RAW and W8 descriptors are those
of the same prepared builder, not the older movie guest's test addresses.
The bench supplies scene A, FE settings (unity gain), initial tables,
RAM and scheduled device turns. [Mipu](../../scripts/avc_w8_mipu.py)
binds the FE shim to the four addresses from those RAW records. The
original writes program MIPU including +310…31C and +488…4A4, pitch
and START +8 at `1036B90C / 1036C108`. There is no host copy into W8
or W3. The four [existing image patches](#avc-w8-port) and pinned
device/shim inputs are unchanged.

- The modeled FE writes four 2020×1138 RAW12 surfaces, pitch 3040.
  MIPU reads rows of the first (`875A9400`, crop 4,4), writes the
  first W8 pair, and retains the develop. The next armed
  [mipu_stream_tick](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_mipu.c)
  writes both pairs **without another RAW read**. Generation is 1
  throughout. Status is already `1000` at the first streaming write;
  the MIPU interrupt is held here. No new claim about guest interrupt
  timing beyond the [separate callback experiment](mipu-callback-order.md).
- W8 Y/C are `EDB82C00/EDDAEEC0` then `EF5A6A00/EF7D2CC0`.
  Active 2012×1130 Y, 565 interleaved C rows, pitch 2016, C offset
  `22C2C0`. Each write is 2012 bytes. The first IIP data read of
  each pair is at that Y base (2012 bytes, bus index 206).
  The observer checks **every** W8 read and output write against
  the programmed rows: two full and two 1920×1080 windows, 6,630
  W8 reads and 5,280 writes across W3/4/5/6 per turn. Cached
  develop queries do not replace the measured DRAM reads.
- W3 corresponds to the +A8 card descriptors on F12 and F13.
  Y/C are `CE000000/CE1FFE00` and `CE339800/CE539600`. Width
  and pitch 1920, 1080 Y and 540 C rows. Active hashes of each
  plane match the upper-left W8 window with padding excluded.
  Both rows run **before** the second IRQ wakes F12. The association
  is by the programmed ring and pointers, not by a frame token.
- **Counterexamples.** In `no_stream`, omit just the streaming
  callback. Row 1 reads the original `F1` fill and produces the
  independently hashed fill on both card planes. In `no_develop`
  service neither MIPU callback: both rows do that, generation and
  successful peer lookups are zero. Same IRQ reports, wait output
  and non-skip terminal. Thus even a timely SET does not certify
  the data, a new exposure or that the triggering row belonged to F12.
- **Different backing.** The four companion spans start at `8AF14400`
  with stride `D800`. W2 points there; no observed CPU or modeled pixel
  access to them. For `w2<35<28<28?` the probe records −2 when
  `iip_out_trace` fails (an observer label, not a device error code):
  [iip_unit_class / render_unit](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/iip_model.c)
  maps unit `28` to class 7, not implemented in the renderer.
  A completed W3 copy is not a completed W2 operation. CPU hooks
  found no pixel access in either W8 span. Reading a descriptor
  during disposal is not reading its pixels.

#### Same graph, different lifetime and two independent stale signals

With skip clear, mode 6 finds frame+270 zero (`102693C8 / 10269504`).
At node 5.2 (`1026B0A4 / 1026B1E0`) the argument+4 test passes.
`LDR` at `1026B0B4 / 1026B1F0` reads **frame+30 = 0**. The next
`CBZ` returns before the +74 test or submit. The only observed
writes to +30/+34 are the initial clears at `1035C398 / 1035D2F0`.
No single-row entry (`10269A18 / 10269B54`), AVC submit
(`10486644 / 10487514`) or post-submit `041B0080(frame)`. A wait
attempt with handle zero elsewhere on this path is not a successful
device operation.

Both paths reach `43080001` at `103D24BE / 103D32EE`, membership
4→0, owner 3→1. **Only timeout** clears +94/+A8/+AC, requests the two
unmatched frees described above and leaves +68 and RAW mirror +130.
Success retains all five fields. F12's W8 descriptor `31430D00`
and record `31430D68` are distinct from the first span. F16 still
holds companion A (`31430C60`, allocation `31430C80`) and a different
W8 descriptor on the same pair. This is not last use or safe release.

- **Lane 3:** continue F13 (`3003C000/3003C800/3003D000`) with
  its own SEND, ACK and reply, and no third LV turn. After `live`
  the bit has been cleared. After `held` the pending level is not
  serviced. Either way `31100500` sleeps again. In `late` service
  the second image IRQ only **after** F12's timeout terminal, before
  F13 SEND. F13 immediately obtains `63800000`, clears the bit and
  completes lane 3 without skip. No second decrement.
- **IPCU, separate guests:** the original [ten schedules](#avc-w8-port)
  are unchanged. In the extra `ack_only` cuts only the second peer
  timer stops after ACK, before generating a new reply. Withhold F12
  E4 (`held`): F13 blocks. Dispatch it before (`prior`) or just after
  (`late`) F13 SEND: F13 accepts the old reply after its own E3 with
  both lines now low. In the original full-peer cases the second
  reply was generated but its E4 was not serviced. At both SENDs
  the 1500-byte request address repeats, RAW descriptors differ
  (`3141E1A0 → 3141E0E0`), inline hashes differ and referenced row
  hashes match. These comparisons do not supply a correlation token.

**Limits and next test.** Who writes +30 and the associated +34 for
a recording frame before node 5.2? Compare recording and idle admission
upstream of the observed clear. The [older isolated movie fixture](../../scripts/avc_producer_stream.py)
seeds these fields in `Producer.acquire`. Do not copy that setup into
this path. There is no joined F12 movie, Core B program execution,
validated resource-50 calibration, hardware timing, physical bit 10,
second clip or internal N-Log result. The [retained-input method](#avc-w8-port)
does not transfer any other camera's addresses or tokens.

#### Verification

Nine new schedules per master: `live`, `held`, `late`, `no_stream`,
`no_develop`, `filter` and three second-ACK cuts. Independent
`gpt-6.3-astra` (xhigh) replayed all nine and all ten port schedules
on **each** master, checked the code paths and the seven new public
tests. In an extra review-only check, allowing the observer to log
writes under an already high IRQ, two LV turns before one ISR gave
just **one** bank-8 report and a timeout on both builds. That check
is not a standard schedule in the JSON.

The earlier RAW and companion controls (including 1000 retries),
first admission, 16 MIPU surface checks per build, lifetime, W8 and
refill replays passed. The separate movie controls still check all
120 decoded pictures and reject stale reuse. Repository, dependency,
graph and CLI checks passed. Locally 104/104 unit tests passed with
optional tools; without them 97 passed, 7 skipped (three pinned
xioi analyzer, one arm64 CLI, three patched converter). Public CI
does not run the private firmware replays.

<a id="avc-w8-frame30"></a>
### Recording admission: F12 through node 5.2, AVC and the short END group

[Both traces](avc-w8-frame30.json) · [runner](../../scripts/check_w8_frame.py) ·
[guest](../../scripts/avc_w8_frame.py) · [previous zero branch](#avc-w8-lane3).

**C1.70 primary, C1.62 confirmation.** Both PASS for native field
production, AVC input acceptance, a pixel-exact modeled IDR and six
container calls. Both BLOCKED for a finalized movie. Last use OPEN.
This is one scheduled guest per case, not a spliced movie. The upper
START **fails** even in the positive admission case. The lower session
was opened separately in that guest.

#### What changed at the factory

`static`, `emulated`. Addresses in this section are runtime hex,
**C1.70 / C1.62**, EG base `10020000`. For a file offset subtract
that base, not the RAM address of a frame. Frame numbers, counts,
dimensions and pitches are decimal.

The earlier [isolated producer](../../scripts/avc_producer_stream.py)
in `Producer.acquire` writes `(+30,+34,+270)=(1,n,1)`. The #32
lane-3 guest does **not** make those stores, but shares a STOP fixture:
`Mode2Movie` starts the dispatcher at phase 3, session mode 2. That
is not capture mode 6 or profile 4. In nonzero session mode the field
helper exits without storing anything. The earlier zero branch is
still reproducible. Here the same dispatcher is constructed only once
and the three already-recording checkpoints are disabled.

| Instruction or object | C1.70 | C1.62 |
| --- | --- | --- |
| Caller, mode-zero request API | `103EC07C → 10325C16` | `103ED7A0 → 103252A2` |
| Dispatcher D, phase processor | `C1868A70, 10319978` | `C18685F0, 10319004` |
| Factory and initial clear PC | `103215BC, 1035D2F0` | `10320C48, 1035C398` |
| Remainder helper → store `F+270` | `103F92F6 → 1032172C` | `103F8396 → 10320DB8` |
| Factory BL → field helper | `103217DE → 1032139C` | `10320E6A → 10320A28` |
| Store 1 to `+30` / copy counter to `+34` | `103213B8 / 103213CA` | `10320A44 / 10320A56` |
| Node 5.2 → submit BL → AVC entry | `1026B1E0 → 1026B232 → 10487514` | `1026B0A4 → 1026B0F6 → 10486644` |
| Input queue, post-enqueue PC | `C1F58E04, 10488D0A` | `C1F56384, 10487E3A` |

The helper also has a static call on the frame at `[r5+10]`
(`10322980 / 1032200C`). It is **not** the caller observed for F12.
The traces check both clears, each subsequent store, the call site,
the inputs to the remainder calculation and the count stores for F1–19.
The observed rule is:

```text
if byte[D+13] != 0: return             # leave both fields alone
if word[D+114] == 0:
    F.flag = 0; D.count = 0
elif D.count != 0 or word[F+270] != 0:
    F.flag = 1; D.count += 1
else:
    F.flag = 0
F.ordinal = D.count                     # +34; count is D+124
```

`F.flag` is a word at `+30`, **eligibility**, not image readiness.
The factory calls the signed-remainder helper with `(n−1, divisor 4,
remainder 0)`. Thus F1/5/9/13/17 carry `+270=1`. F1–2 reset the counter,
F3–4 are armed but still before a mark, and F5 starts counting. F12/13/16
carry `(1,8)/(1,9)/(1,12)`, not `(1,n)`. Once counting, F12 does not
need its own mark. The F12 hook sees no read of `+34` in this mode.
Only the alternate mode `12` hex at node 5.2 passes it to
`10487518 / 10486648` with `cfg+4D6`. Do not treat it as a timestamp,
output index, exposure ID or successful-submit count.

**Prediction and control.** If the missing state is an admission
condition, withholding the upper worker should suppress the submit
even with a valid image. The original caller posts the mode-zero
request. Phase 1 arms the F1 path; F2 makes F1 ready,
`041A0012(F1)` contributes 1 to `D+120` and phase 2 queues upper
`10`. In `hold_start` that task remains runnable, `D+114=0`,
F12 has valid A pixels but reads `+30=0` and does not submit.

In `stream`, the missing `snapshot+18C` at `10459E5E / 10458F8A`
causes the result `(0,80000000)`. Nevertheless Nikon emits
`04180000(0)`, queues and processes its own `4000` STOP, and the
dispatcher processes the queued selector (`1031A07C / 10319708`).
The readiness mask goes `1 → 3 → 0`. Phase 3 sets `D+114=1` at
`103199D2 / 1031905E`. The guest runs movie 2 and the outer STOP
request before F12. No manual gate stores, delayed self-STOP,
substitute upper success or `1B0C` marker.

#### Which bytes reached the encoder?

The bench selects the existing mode-6 config, supplies test scenes,
RAM, selected boot slices, task order, model timers and IRQ entry.
It retains the lower [Full HD OPEN and file adapter](#avc-pixel-movie)
(`120000/1001`, GOP 60, 2,000 ms input, 64 MiB limit), not a second
manual submit. The model is the [same pinned implementation](#avc-w8-source)
and [IPCU signal model](#avc-w8-port) with existing adapter changes.
The DSP does not execute Core B. No physical timing, W2 companion
pixels, MIPU bit `400` source or sensor frame identity follows.

1. The modeled job populates four RAW slots, reads the crop from
   `875A9400` and the live path writes both W8 pairs. For F12,
   `30037000+94 → 31430D00`, Y/C `EDB82C00/EDDAEEC0`. The row width
   is 2012, pitch 2016, heights 1130/565. Compare both 1920×1080
   active windows (540 C rows) immediately before each IIP turn.
   The guest checks the complete bus address/length lists, including
   other enabled outputs and their cache hits. W3 always writes 1,620
   rows of 1,920 bytes. Unused card data starts as `ED`, W8 as `F1`.
2. LV0 copies A to the actual F12 card via IIP. The bench switches
   the FE scene to B and gain from 1 to 0.5 before LV1. The model
   develops generation 2 and overwrites both W8 pairs. The **second**
   IIP report releases F12. At submit W8 holds B, but F12's W3 slot
   still holds A. The check compares the slot with the **saved
   pre-LV0 bytes**, not the then-current W8 address.
3. Node 5.2 observes clear `arg+4`, set `F+30`, clear `arg+74`,
   `cfg+2795 != 1` and clear `F+10`. `F+A8 → 31430DE0` yields
   `(31430DF8,1,0)`. The exact 32-byte packet is type 2, pitch 1920,
   allocation height 1088, active 1920×1080, Y/C
   `CE000000/CE1FFE00`. Enqueue on input lane 0 returns 1;
   `041B0080(F12)` follows. The cyclic observer runs after this
   node, not via a second submit. Ring slots 29,0,1 then 2,3,4
   drain in triples. F14's original refill programs the second
   IIP bank. Seven LV turns supply six submissions; row 6 is ahead
   of F17, not a seventh accepted frame. From F13 the MIPU ISR
   acknowledges actual `1000` and signals `400000`; a coalesced
   level does not count frames.
4. After F17 the driver programs indexed pairs 0/1, 4/5, 8/9,
   32/33, 36/37, 40/41. The H.264 model reads **only 0/1**:
   2,073,600 Y and 1,036,800 C bytes from F12. Its first bank write
   is 3,149,799 bytes (AUD/SPS/PPS/IDR). Check every NAL ring entry,
   DMA size and hash, untouched tails, native callback and release.
   FFmpeg decodes this bank AU to NV12 and both active planes compare
   byte for byte. The next five P-skip units read no new pixels; an
   accepted F13 or F16 is not an encoded B picture.

| Separate guest | Discriminator and observation on both masters |
| --- | --- |
| `first_b` | Change scene and gain before LV0. IDR SHA-256 changes from `16fe93d034fe…` to `6b4388dbc487…` and decodes to B, matching the second card of `stream`. Scene and gain are not isolated here. |
| `cached` | Same new FE scene at LV1, gain stays 1. No new MIPU bus traffic; status still `1000`. F13 and F16 submit A. The byte check rejects the intended B, even though all six container calls succeed. |
| `no_develop` | Neither MIPU write runs. IIP copies `F1` fill, F12 still enqueues successfully. Stop at input acceptance, not an IDR claim. |
| `late` | Delay the second IIP IRQ past the F12 timeout. F12 skips submit and clears its three pointers. After its terminal, release that IRQ. F13 accepts row 1 without a third LV turn, not the F12 card. |
| `stream` reuse | F12 and F16 share RAW `3141E1A0`, companion `31430C60` and W8 plane addresses, but not W8 descriptors, W3 destinations or content. F16 reads already developed B, not another FE generation. |

In `stream` the terminal owner masks are 1 for F12–16 and 5 for F17
(from 3 and 7 respectively), with membership zero. The terminal and
later snapshots retain all three pointers. `041B0040`, AVC result-object
release, input retirement and output byte-credit return are distinct.
Neither last use nor a safe recycling rule is established.

#### From six callbacks to the first missing movie transition

The ordinary stage comparisons at `104A4954 / 104A3A84` see 1…6
against 60 and take the short branch. **This is not a discard.**
After the six submission turns and five further picture turns, 189
empty cyclic turns bring the already requested STOP to its boundary.
The model supplies the sync and END interrupts (`80`, `8080`);
END cancels the alarm. The stock END caller `104A5158 / 104A4288`
formats the tail. `104A5178 / 104A42A8` sends `420C0003` with status
1, six exact bank spans and a debit of 3,150,165 bytes. The regular
full-group publish PC is a comparison site, not this sender.

Nikon accepts the output and writer queues, separates SPS/PPS and
converts the six spans in place. The observer compares the converted
bytes against the saved AUs **before** FS submission. At
`104E1E18 / 104DE528` all six container calls return zero; the
`43060002` callback reports six, both queues drain and the debit
returns to zero. This proves transfer into the container implementation,
**not** that any sample reached disk.

After movie ACK 2 the upper `4000` route emits `04180101(3)`, **not**
the `20 → 04180001` route used by the earlier [mode-2 STOP](#movie-mode2).
The original ROM subscription for channel 1 reaches
`10323DC6 / 10323452`. A missing subscriber in the first attempt was
a **bench omission**. In the main guest, before the recording request,
execute the boot literal load and BL at `103F31E0 / 103F4904`. The
stock setter checks for an empty slot and stores a Thumb callback at
`D+48` (`10324D34 / 103243C0`). No supplied function pointer.

The relay at `103248BA / 10323F46` sees `r0=15` hex, payload byte
3 and a nonzero `r2=[D+48]`. The call at `103246D8 / 10323D64`
delivers **`04160015(3)`**. The `0416001B` request from the separate
[mode-2 run](#movie-mode2) is not one of the two owner FIFO entries:

| Order | Callback PC, C1.70 / C1.62 | Observation |
| --- | --- | --- |
| 1 | `103E9DEA / 103EB520` | Phase 3: `0416001A`, return PC `103199F6 / 10319082`. Already pending when the STOP relay starts. The review probe observed selector `1A` and eight zero payload bytes. |
| 2 | `103EDC40 / 103EF364` | `103EE5CC / 103EFCF0` posts one byte (3) at `103EECD4 / 103F03F8`. Depth grows 1→2. |

**First blocked continuation.** Schedule the owner task on its actual
`8000` wake. Its `BLX` at `10228B52 / 10228AAA` selects the **first**
entry. On that path `1043E244 / 1043D384` loads zero from `C1811A80`.
Stop before the load at `1038815A / 10387446` would dereference
`[0+8]`. FIFO depth is now one: the second callback, still carrying
3. The separate dispatcher has 20 other pending commands. Stage is
3, movie posts are `[2]`. There is no evidence of global quiescence.

**`unbound` control.** Omit only the boot registration through the
ACK snapshot. The same six records reach the container. The relay
takes the zero branch; only the earlier callback is queued. After
this comparison, run the 20 dispatcher commands first using the
[RAW detour profile setup](#avc-w8-raw) and 17 distinct config
allocations. The dispatcher parks still at phase 3. The earlier owner
work hits the same null base, now with no second callback behind it.
The different scheduling after ACK is not evidence that the bound
dispatcher would drain the same way.

No substitute service, phase 4, injected work result, guest close
or file reconstruction. The temporary backend saw OPEN (handle 49,
logical handle 1), no write and a zero-byte file. Host cleanup of
that file is not a successful guest close.

**Next:** run the four [setting reports](#avc-w8-admission) in this
guest before upper START and test whether the original snapshot avoids
self-STOP. Establish the owner service initialization independently.
Do not use the already-open lower fixture to infer an upper OPEN.

#### Replay and review

Use the [local masters and model sources](../../README.md#replay-the-movie-path)
and the [IPCU input](#avc-w8-port) as for #32 (`d06810a`). The runner
checks both EG hashes and the pinned model sources. The JSON contains
the complete `stream` columns; each control replaces only its changed
columns, independently per master. `fields` rows are
`[n,F,BL,phase,session,armed,prior_count,mark,flag,ordinal]`.
`cadence` gives the call PC, frame, zero-based operand, divisor,
remainder, store PC and result. `log` orders the original calls,
scheduled model activity and submissions; `codec.transfer` orders
the END group, writer and FS actions. No proprietary inputs or media.

```sh
"$py" scripts/check_w8_frame.py C1.70 "$master170" --check-trace
"$py" scripts/check_w8_frame.py C1.62 "$master162" --check-trace
"$py" -m unittest discover -s tests -p test_w8_frame.py
```


Independent `gpt-6.3-astra` (xhigh) acceptance on a clean index export:
both seven-case replays and eight falsification tests passed. A separate
review observer rejected any fixture-level submit and checked the bytes
at the container calls, not just at the earlier writer request. Joining
the parameter sets and reversing NAL framing recovered the six original
AUs on each build. FFmpeg decoded **six copies of F12** in `stream`.
The container payload lengths were 3,149,775 and five times 18 bytes;
concatenated SHA-256
`105909183d437e1484e21f1c5219d63ea016eb399c02fa6aba4177e475d33d6a`.
A second review-only guard found no host writes to the tracked frame
or dispatcher fields in `stream` and `hold_start` on either build.

Regressions on both masters: surface 16/16, admission, RAW, companion,
IPCU, lane 3, lifetime, refill, W8, producer, AVC output, file adapter
and one/two GOP MOV controls passed against the original traces. The
blocked outcomes of those controls are unchanged. Local checks passed:
`pip check`, repository/dependency smoke checks, graph validation, both
CLI help commands and 112/112 tests with optional tools. Without those
tools 105 passed, seven skipped (three pinned analyzer, one arm64 CLI,
three patched converter). This is not a CI run; private firmware
replays are local only.

<a id="avc-w8-upper-start"></a>
### Upper START: real settings delivery, two refusal bits and the inactive AVC branch

[Per-build traces](avc-w8-upper-start.json) · [replay and validator](../../scripts/check_w8_upper.py) ·
[boot and observers](../../scripts/avc_w8_upper.py) · [prior capture](#avc-w8-frame30).

**C1.70 primary, C1.62 confirmation.** `static`, `emulated`. Fifteen guests per
master, PASS for the observations, BLOCKED for upper OPEN and a connected
MOV. The four reports do reach the snapshot. **They do not suffice to
start a recording.** Removing the separate lower OPEN leaves the same two
images at the submit call, six notices, but **zero accepted jobs**.
Addresses below are runtime hex, C1.70 / C1.62, ARM Thumb, EG load base
`10020000`. Use the same two masters and SHA-256s as the previous section
(also in this trace and the graph). Frame numbers and counts are decimal.

#### Starting states and evidence boundary

- `cold` means *before lower OPEN*, not a power-on trace. `before_open`
  builds the cyclic service and binds callbacks. There is no separate
  codec configuration client, media-limit input, FS opener, recording
  byte or prior reply word. The scheduler marks a TCB runnable. The
  dispatcher starts without the old recording checkpoint.
- `stream` retains the [previous guest](#avc-w8-frame30): a separate
  original lower OPEN, local temporary file, and the bench's two
  already-open movie/phase values. It gets the same new boot slices,
  recording caller and image sequence as `cold`. It **does not resume**
  a failed cold OPEN. The two starting states differ by more than a bit.
- The bench chooses boot windows, phase arguments, task order, modeled
  waits/interrupts and fresh heap storage (`32000000..325FFFFF`); it does
  not supply readiness, mode output, a GPIO pointer, an attach notice,
  an AVC result or a successful write. Firmware initializes those objects
  that exist. The settings startup task-launch call is stubbed; the
  property loop and consumers run under explicit scheduling. This is not
  a claim about a complete boot order. Mode 6/profile 4, marked test
  scenes and gain, modeled MIPU, IIP, IPCU signalling, H.264 and patches
  are unchanged from the [F12 replay](#avc-w8-frame30). No Core B job or
  physical encoding is inferred.

#### Why the snapshot used to be zero

The old recording guest did not run the [separate settings path](#avc-w8-admission).
Copying only its final mask would miss a prerequisite. Stock group
initialization at `10101EDA` copies ROM defaults into RAM, including
key 0 = `FFFFFFFF`, key 4 = 0 and `168C` = 0. The trace records actual
stores even for zero → zero. The first reporting window now includes
the eight-key batch getter `101004A0`, BL at `103EFDC8 / 103F14EC`.
`1010181A` copies key 0 to cache `C23E3050 / C23E03B0` + C.
The four stock call sites submit selectors 1, 8, 2, 4; accumulated
masks are 1, 3, 7, F. These are selected instruction windows, not four
autonomously scheduled reporters.

The recording caller `103EC07C / 103ED7A0` reaches the live/cache checks
for keys 0 and 4. At `1026D0CE / 1026CF92` the sampled and live masks
must match and be nonzero for `1B28`. Only F also calls
`10100640(1B0C,1,1)` at `1026D0FE / 1026CFC2`. Follow the same queue
entry through `10101158 → 1010102C`, the property task at `1010028C`
(event bits `32 → 1 → 0`) and `043F0000`. The 46-key subscription
includes `1B0C` last. Receiver `1045AE92 / 10459FBE` stores 1 at
`1045B22C / 1045A358` to `C296E654 / C296B994` (snapshot +18C).
Both the earlier `20000` validation and actual `10` START after F2 read 1.

| Change to the same boot | First difference | START result flags |
| --- | --- | --- |
| All four reports and batch | Both comparisons match, `1B0C=1` delivered | `80000001` |
| `omit`: only three reports | Mask 7 publishes `1B28` but not readiness | `80000000`, early missing byte |
| `no_cache`: omit just the eight-key BL | Mask F; key 0 compares `FFFFFFFF` to 0 at `103E8ECA / 103EA616`, before key 4. Also loses cached `056B/0C29`. No publisher. | `80000000`, early missing byte |

#### Why START still refuses

With readiness present the return pair is `(0,80000001)` at
`1045A69E / 104597CA`. The instrumented ORs, not just the final word,
distinguish the causes:

1. **Bit 0.** The classifier `10477AF8 / 10476C24` sees slot bytes
   `C188ABD8 / C188A738` both zero, so it does not call the information
   query. It writes zero into both status fields. The selected index
   `record+88` is 0. Status 0 or 1 at `record+48+20*index` sets bit 0
   at `10459C36 / 10458D62`. A host filesystem is not a registered card.
2. **Bit 31.** `record+1C` remains zero; `10459CC2 / 10458DEE` adds
   `80000000`. With +18C set, `1045C14E / 1045B27A` tests **another**
   byte, snapshot +35, against 1. It is zero, skipping the store at
   `1045C158 / 1045B284`. In a separate receiver check `168C` writes
   +35 (`1045B17C / 1045A2A8`); `168B`, `168D` and `1B0C` do not.

For the latter, the early mode FIFO and caller OR 2 then 10 into
`40000100`. Rule `1033AABA / 1033A146` (descriptor `11906C70 / 118EE3B8`)
runs twice **before** the positive readiness notice. Its vector is
`1B0C, 4, 168C, 4000011B, 4000011C, 40000330, 40000112, 40000100`,
values `0,0,0,0,0,0,0,12`. In this branch `10327D74 / 10327400`
selects the low byte of key 4. The rule stages `(168C,0)` twice;
`1010060C` sees no change, so neither is sent. `latch` runs the stock
selector window at `103E8DE2 / 103EA52E`: `40000112` becomes 1, so it
keeps the previous zero. `no_mode` omits the early callback, leaving
mode bits 10: an extra high-bit OR does not change the result. A
nonzero key 4 or an applicable override has not been produced.

Three diagnostic guests fork before F2; no unfinished request is
returned to the START caller. Stock stores `1050995A / 10505FFE` put
aliased object addresses `1570D840,158EAC80` at `C189DAB4 / C189B038`.
`storage` calls `1050ABE6 / 1050728A` and gets `043A0085` without an
attached descriptor, versus `043A0082` in `no_storage`. Neither is
`043A0080`. `media` enters `1042EF52 / 1042E06A` with phase 1 and
stops **before** the unbacked read `10519590 / 10515C34` at `2B000010`.
The code computes `(value >> 2) & 101` and tests result bit 8 at
`1049FFEE / 1049F11E`. This is not the MIPU interrupt status. The
[upstream card-detect model](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_cd.c)
has a presence input; this guest does not map it. Test that input
separately from completion, publication and successful attachment.

#### STOP, no job versus a repeated picture

The refusal sends `04180000(0)` and posts `4000` to itself. Phase 3
still arms frame eligibility. At `10492A84 / 10491BB4` the prior reply
word `C188ABD0 / C188A730` is zero in `cold`. Execution returns at
`10492AA4 / 10491BD4` without posting movie bit 2 or waiting for it.
The bound `04180101(3) → 04160015(3)` callback is queued **before**
the phase-3 owner work in this schedule. In `stream` the word is 1:
movie bit 2, END and ACK precede the relay, reversing those two entries.

| Observation | `cold` | `stream` |
| --- | --- | --- |
| F12, F13, F16 (+30,+34) | (1,8), (1,9), (1,12) | same |
| Active W3 Y/C at submit and end | A, B×5 | same |
| `C181177C` at six calls | 0; `10488CA6 / 10487DD6` branches to `10488D20 / 10487E50` | 1 after separate lower OPEN |
| `041B0080` notices / accepted packets | 6 / 0, empty queue, no encoder DMA | 6 / 6 |
| Encoded / writer / file | none | 1 IDR + 5 P-skip; 6 container calls; only FS OPEN, 0 bytes, no flush/close |

`at_submit` records frame, card, both addresses and both full-plane
hashes at the guard, not at an unrelated notification. `ffprobe` and
FFmpeg consume the six **Annex B** units directly. All six 1920×1080
NV12 images equal the first active pair byte for byte. `first_b`
changes the first IDR to B, `cached` retains A despite the B request.
`late` times out F12 and lets F13 proceed on an old interrupt;
`no_develop` passes untouched fill. Neither early control is assigned
a decoded tail. There is **no connected file** for a timebase,
duration, sample table or STANDARD/N-Log comparison. The separate
120-picture MOV is not this outcome.

#### Finishing the callback is not releasing the last frame owner

Boot windows `10200052..7A` and `10200FC2..CA` provide the logical
table. Binding `107638DA / 10760D72` and phase 2 at `107638FA / 10760D92`
reach `1043DF68 / 1043D0A8`. The stock store `1043E010 / 1043D150`
sets `C1811A80` to `C1802C44`, a logical GPIO descriptor (ID 23, bit 4,
+8 = `04282008`), **not a video buffer**. Owner work loads it at
`1043E244 / 1043D384`. `1038815A / 10387446` can now read +8 and
`1038817A / 10387466` writes `00100010` to modeled register memory.
`no_gpio` omits that phase and reproduces the null pointer with the
STOP callback still queued. No physical GPIO is accessed.

The bound FIFO drains, service state 2 → 3 → 4. Phase-1 UI setup
`10204B96` installs `10204E3D`; the optional `0410003E` reaches a
zero default at `1020E644 / 1020E618`. `no_ui` still drains. In the
pre-opened run the other 20 dispatcher entries drain too. No
`04180001` or transition to dispatcher phase 5 was seen. F12's
`frame+0C` goes 0 → 1 → 3 → 1; F12–16 finish with mask 1, F17 with 5.
F18/19 still have 3. As in the baseline, F12/F16 share upstream
backing but **not** their video slots. Empty membership and the
owner-service callback do not establish last use or safe reissue.

#### Reproduce and falsify

Use the [local inputs and tools](../../README.md#replay-the-movie-path)
from the previous replay. The two base cases and their independent
`remove`/`replace` deltas expand via `check_w8_upper.expand`. The
baseline hash binds each master to its own `avc-w8-frame30.json`.
`match` compares unchanged capture fields to that replay (excluding
the upper log, renumbered event handles and changed continuation;
cold submissions are checked separately and no cold codec is assumed).

```sh
"$py" scripts/check_w8_upper.py C1.70 "$master170" --check-trace
"$py" scripts/check_w8_upper.py C1.62 "$master162" --check-trace
"$py" -m unittest discover -s tests -p test_w8_upper.py
```

Independent Astra 6.3/xhigh acceptance: both 15-case JSON replays
matched. Separate submit hooks and planar decoding for `stream`,
`first_b` and `cached` recovered F12 × 6 per run (A/B/A); each of
the 30 P pictures across those guests had `mb_skip_run=8160`.
Both masters passed the previous surface (16/16), STOP, W8 lifetime,
admission, RAW, companion, IPCU, lane 3, frame, refill, W8, producer,
AVC output, file and one/two GOP regressions. The prior blocked cases
remain blocked. Local dependency, repository, graph, CLI and unit checks
passed: 119/119 with the optional tools; 112 passed and seven skipped
without them. These are local results, not public CI.


<a id="avc-w8-media-admission"></a>
### Media admission: a slot notification is not an attached card

[Per-build traces](avc-w8-media-admission.json) · [replay and validator](../../scripts/check_w8_media.py) ·
[device boundary and scheduler](../../scripts/avc_w8_media.py) · [upper START baseline](#avc-w8-upper-start).

**C1.70 primary / C1.62 confirmation.** `static`, `emulated`. Same two EG
masters (SHA-256 in the trace and graph), Thumb runtime addresses, load
base `10020000`. Four pre-OPEN captures per build, plus three separate
property controls. **PASS** for the measured refusals. **Refuted**:
detecting a card, receiving a callback or seeing slot byte 1 is enough
to use it. **BLOCKED**: upper OPEN → connected MOV. No camera.

#### Prediction and controls

If the earlier refusal only needed presence, running the original probe
with CD bit 10 and servicing the request should remove the low error bit
without a replacement. Instead the **reason** for refusal changes. Each
row starts a fresh cold guest. Numbers in this table are hex. Only slot
0 is under test; the slot-1 job is not completed.

| Model input and schedule | Slot 0 command → result | Notification → slot byte → selected status | Upper START mask |
| --- | --- | --- | --- |
| `absent`: CD=0 | `043A0001` removal → `043A0041(043A0080,0)` | `043A0023` → 2 → 1 | `80000001` |
| `held`: CD=400, withhold driver turn | `043A0000` → waiting for reply bit 2; no callback | No final notification → 0 → 0 | `80000001` |
| `reply_pending`: same missing device, run driver only | Reply 2 stored, worker runnable; no callback | No final notification → 0 → 0 | `80000001` |
| `no_endpoint`: CD=400, dispatch driver and resume worker, no PCI function | `043A0000` → `043A0040(043A0089,0)` | `043A002E` → 1 → 2 | `80000002` |

**Nikon code.** Continue the previous pre-OPEN setup, now running
the registration, pin and driver constructor windows and the remaining
storage and two-slot setup after acquiring and launching F1 and the
first upper check, but before `issue(1)`. The existing phase-1 UI object
is bound by `102017DC..102017E4`: store `102459D2 / 10245896` to
`C1811E3C`. The phase-1 probe `1042EF52 / 1042E06A` reads `2B000010`
at `10519590 / 10515C34`, shifts right 2 and masks with `101`.
This is **not** the MIPU status register. The probe returns 0 with
both slot bytes still zero. `043A002D` is a preliminary notice.

- Queue `C2A5FF04 / C2A5D244`: observe all six words at
  `1049A108 / 10499238` and after extraction at `105090F4 / 10505798`.
  With presence, the first packet is `(043A0000,callback,0,1,1,0)`.
  Slot 1 is queued second in every case. The first worker turn in
  all three presence cases posts `(2,0,0)` to the driver and blocks in
  `WAIT(01000035,2,1)`. The first difference from `held` is whether
  the runnable driver gets a turn.
- **First missing positive input:** a real configuration-space response
  at `2A80003C`, LDR `1051B1C4 / 10517868`. The negative device returns
  `FFFFFFFF` at offsets `3C,04,34`. The first read by itself is not
  the reject. The status advertises a capability list; its pointer
  is `FF`. The accessor rejects that unaligned offset **before** a bus
  read (`1051B1AC / 10517850`, result 6). Three walks return −1 at
  `10518E32 / 105154D6` and take the zero-return branch. A fourth
  triplet and alignment rejection occur on the other caller. The
  driver observes −1 at `1048538C / 104844BC` and stores reply 2 at
  `1048598E / 10484ABE` before waking the worker. The reply **value**
  is read at `1048575A / 1048488A`, returned at `10485764 / 10484894`
  and later overwritten by slot 1 at `10485736 / 10484866`. Withhold
  only the worker's second turn: all 12 config reads and the store
  remain. The driver itself reads the cell at `10485852 / 10484982`,
  but there is no worker load at `1048575A / 1048488A`, callback,
  slot change or query. The worker is runnable with mask 2. That mask
  alone is not the reply.
- The worker selects the presence recheck (`1049691E / 10495A4E`);
  it returns 1. Kind 4 misses required kind 1 at `1049894A / 10497A7A`.
  `10509088 / 1050572C` compares the resulting `043A0089` against
  `043A0080`, takes the failure path and posts `043A002E`. The subscriber
  stores 1 at `104775CE / 104766FA`. The indirect callback still runs.
  Next `(2,1,0)` is **slot 1**, not a second slot-0 return.
- The subsequent information query itself returns `043A0080`, but
  byte +1 is **4** (`10477A80 / 10476BAC`). The selected record is
  classified **2** at +48. `10459BF8 / 10458D24` ORs 2 if either
  status equals 2; only slot 0 does here.
  The independent high bit persists. In every case START returns
  `(0,mask)` and self-posts STOP before the six later submit calls.

**Model and harness.** Bounded register semantics based on Arne Baeyens'
qemu-expeed, GPL-2.0-or-later, commit `663416a2eebf9ea67c6e4fd3bfe5e05606525975`:
[cd_read and master presence](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_cd.c),
[pcieglue_read/write, DBI, npcie_cfg_read and expeed6_install_xqd](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6_pcie.c),
[generic all-ones fallback](https://github.com/abaeyens/qemu-expeed/blob/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu/expeed6.c).
The adapter checks aligned word accesses and logs the config reads and
a digest of every bus transaction. No PCI function, card IRQ or disk
success is invented. Presence plus **no endpoint** is deliberately a
negative test, **not** the normal QEMU machine: `Z6II_XQD` would also
install an NVMe device backed by an image. The isolated file backend
acts much later and cannot answer a PCI read.

The host selects setup windows and task turns, supplies fresh RAM,
one extra kernel semaphore slot, TCBs and stacks, and enters the
stock flag task loops instead of running a full OS boot. Original code
creates the flag groups and issues the commands, waits and responses.
DELAY uses the guest deadlines and alarm dispatch (tick 100 → 996 →
1216 in the failed attach, decimal). No conversion to wall seconds.
This happens **before** timed capture waits; it is not evidence that
storage enumeration can block in the middle of those waits safely.

#### Separate property control and capture scope

In an independent guest the early call `10200634 → 1010096C →
10101D10` changes key 0 to `FFFFFFFF` and explicitly stores zero to
key 4 (`1035D208 → C253D804 / 1035C2B0 → C253AB5C`). Omitting the
first BL leaves both zero. The next BL handles only `045D..0462`
and `0B1C..0B21` in both runs. The group-0 resource check branches
on a zero selector (`1010262E / 101025FA`) and returns 1 without a
store. These are bounded caller checks, not a full settings restore.
The capture uses the prior group initializer, not imported test values.
A live update of key 4 or an applicable selector override before `168C`
is still missing: snapshot `+18C=1` but `+35=0`.

The trace stores common capture columns once, plus case-specific
changes from [the cold baseline](avc-w8-upper-start.json). The replay
compares the underlying graph, pictures, timing and references against
the earlier capture. Account for the measured preflight ticks and
three (worker still waiting or runnable) or four 12-byte allocations
rounded to 16. W8 descriptor
addresses from F14 on move by `30` or `40` hex. No relocation of Y/C,
no timestamp rewrite in the guest. The images at F12 and F13 differ,
but AVC is inactive. Six notifications, zero accepts, no new encoded
pictures, writer data, file or close. F12's owner mask remains 1.
A drained STOP FIFO does not authorize recycling that video buffer.
The delayed-IRQ, stale and untouched controls and the 120-frame MOV
from the separate lower-session experiment remain regressions only.
STANDARD versus N-Log in a connected video: **not run**.

Reproduce with [the pinned local inputs](../../README.md#replay-the-movie-path):
`scripts/check_w8_media.py C1.70 "$master170" --check-trace` and
`C1.62 "$master162" --check-trace` under the analysis Python.
Use `--trace` instead for JSON. Public tests validate the evidence,
not the private masters. Next: follow a backed PCI function through
the stock capability walk and slot classification, independently of
the setting branch. Do not satisfy either check with an edited result.

Independent Astra 6.3/xhigh replays matched the four captures and
three startup checks per master, including the withheld worker turn.
The validator rejected 12 additional mutations per build. Local
regressions passed on both: the 16 surface cases, STOP, W8 lifetime,
admission, RAW, companion, IPCU, lane 3, frame, upper START, refill,
W8, producer, AVC output, file and one/two GOP checks. The earlier
limitations remain. Both lower-session W8 files matched the previous
SHA-256; ffprobe and FFmpeg confirmed 120 pictures over 1.001 seconds,
PTS=DTS with 1001/120000-second steps, and two distinct luma hashes
switching on picture 61. This is not a movie from the new guest.


<details>
<summary>Evidence graph metadata</summary>

<!-- research-graph -->
```json
{
  "id": "exp.avc-stop-pending",
  "label": "Native AVC STOP: periodic service, one-shot alarm, client return and marked tail inputs",
  "anchor": "avc-stop-pending",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/check_avc_stop_group.py","scripts/trace_avc_service.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_iip_completion.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_mipu_wait.py"],
  "conditions": "Modeled 4K session, original STOP client. Three historical controls plus matched alarm-callback hold/delivery, one optional periodic service before expiry, replace/cancel/restart, and below/at-group controls with distinct input payloads.",
  "limits": "Synthetic clock, bootstrap RAM, explicit scheduling and no matching active codec lane. Client returns, but this client-only prefix establishes no marked codec completion, last use, output bundle, finalized clip or movie teardown.",
  "nodes": [
    {"id":"object.avc-stop-client","label":"Original movie-control STOP client entry","anchor":"stop-trace","space":"runtime-code","addresses":{"C1.62":"0x10487F48","C1.70":"0x10488E18"}},
    {"id":"object.avc-output-notice-receiver","label":"Registered receiver: lifecycle notice reached; output-bundle branches static only in the original STOP prefix","anchor":"stop-checkpoints","space":"runtime-code","addresses":{"C1.62":"0x10487C0A","C1.70":"0x10488ADA"}},
    {"id":"object.movie-moov-type-load","label":"Load of the moov box type (static mux landmark, not a successful file close)","anchor":"stop-checkpoints","space":"runtime-code","addresses":{"C1.62":"0x10536594","C1.70":"0x1053A050"}},
    {"id":"claim.avc-stop-pending-record","label":"One accepted inlet record reaches the ring under STOP and remains unread across 200 service replies; the empty control receives the same replies with no append.","anchor":"stop-trace","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-stop-wake-retires-job","label":"The inner service reply under STOP retires the marked record or satisfies the STOP caller.","anchor":"stop-trace","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-stop-admission","label":"At outer state 2, before inner stop runs, the original upload still admits a separately marked late input.","anchor":"stop-trace","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"object.avc-stop-alarm-callback","label":"Callback registered on the inner worker's one-shot alarm","anchor":"stop-alarm","space":"runtime-code","addresses":{"C1.62":"0x104A3214","C1.70":"0x104A40E4"}},
    {"id":"claim.avc-stop-alarm","label":"The native kernel starts, replaces and cancels this alarm. Holding its due callback suppresses the inner 0x100; running it wakes the inner worker.","anchor":"stop-alarm","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-stop-phase-reply","label":"The inner lifecycle notice wakes the outer worker, whose transition to state 3 closes admission and posts the client's separate 0x04. The client clears it, delays and returns.","anchor":"stop-alarm","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-stop-late-location","label":"At client return A is unread in the ring. B remains in the inlet or, with one additional periodic IRQ before expiry, is unread at ring entry zero.","anchor":"stop-tail","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-stop-group-gate","label":"With STOP already pending, two marked records remain unread; three are selected in order into a single input bank without issuing a device command.","anchor":"stop-group","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"condition.avc-stop-output-identity","label":"No device-produced codec output or per-input sample mapping is established. Neither duration nor another recorder's repeated exports identify these stock AVC samples.","anchor":"stop-tail"},
    {"id":"question.avc-stop-retirement","label":"Can one identified Y/C bank generation be linked to a type-4 completion with actual NAL records and stream bytes without the codec fixture?","anchor":"avc-output-lane0","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-stop-pending-record","depends_on","object.avc-stop-client"],
    ["claim.avc-stop-pending-record","depends_on","claim.avc-wake-without-packet"],
    ["claim.avc-stop-wake-retires-job","depends_on","claim.avc-stop-pending-record"],
    ["question.avc-stop-retirement","depends_on","claim.avc-stop-pending-record"],
    ["question.avc-stop-retirement","depends_on","claim.avc-stop-admission"],
    ["claim.avc-stop-alarm","depends_on","object.avc-stop-alarm-callback"],
    ["claim.avc-stop-phase-reply","depends_on","claim.avc-stop-alarm"],
    ["claim.avc-stop-phase-reply","depends_on","object.avc-output-notice-receiver"],
    ["claim.avc-stop-late-location","depends_on","claim.avc-stop-phase-reply"],
    ["claim.avc-stop-late-location","depends_on","claim.timer-service"],
    ["claim.avc-stop-group-gate","depends_on","claim.two-banks"],
    ["question.avc-stop-retirement","depends_on","claim.avc-stop-late-location"],
    ["question.avc-stop-retirement","depends_on","claim.avc-stop-group-gate"],
    ["question.avc-stop-retirement","depends_on","claim.movie-tail-disposition"],
    ["question.avc-stop-retirement","depends_on","claim.movie-source-reference"],
    ["question.avc-stop-retirement","depends_on","claim.movie-continuous-stop"],
    ["question.avc-stop-retirement","depends_on","claim.movie-receipt-retired"],
    ["question.avc-stop-retirement","depends_on","claim.movie-worker-resources"],
    ["question.avc-stop-retirement","depends_on","claim.movie-worker-timeout"],
    ["question.avc-stop-retirement","depends_on","claim.movie-worker-payload"],
    ["question.avc-stop-retirement","depends_on","claim.movie-iip-data"],
    ["question.avc-stop-retirement","depends_on","claim.movie-iip-irq-implies-data"],
    ["question.avc-stop-retirement","depends_on","claim.movie-jpeg-views"],
    ["question.avc-stop-retirement","depends_on","claim.movie-upper40-needs-iip"],
    ["question.avc-stop-retirement","depends_on","claim.movie-iip-phase"],
    ["question.avc-stop-retirement","depends_on","claim.movie-iip-phase-rows"],
    ["question.avc-stop-retirement","depends_on","claim.movie-iip-chroma-layout"],
    ["question.avc-stop-retirement","depends_on","claim.movie-chroma-selectors"],
    ["question.avc-stop-retirement","depends_on","claim.movie-chroma-components"],
    ["question.avc-stop-retirement","depends_on","claim.movie-chroma-replay"],
    ["question.avc-stop-retirement","limited_by","condition.movie-chroma-hardware"],
    ["question.avc-stop-retirement","depends_on","claim.movie-jpeg-roles"],
    ["question.avc-stop-retirement","depends_on","claim.movie-jpeg-fs"],
    ["question.avc-stop-retirement","depends_on","claim.movie-jpeg-saved"],
    ["question.avc-stop-retirement","depends_on","claim.movie-avc-lane0"],
    ["question.avc-stop-retirement","depends_on","claim.avc-output-group"],
    ["question.avc-stop-retirement","depends_on","claim.avc-output-writer"],
    ["question.avc-stop-retirement","depends_on","claim.avc-output-storage"],
    ["question.avc-stop-retirement","depends_on","claim.avc-output-credit"],
    ["question.avc-stop-retirement","limited_by","condition.avc-stop-output-identity"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.movie-stop-teardown",
  "label": "Movie phase senders, delayed dispatch, and disposition of both AVC tail generations",
  "anchor": "movie-teardown",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_movie_teardown.py","scripts/movie_tail_inventory.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_iip_completion.py","scripts/trace_mipu_wait.py"],
  "conditions": "Observe before AVC STOP, then enter the common upper teardown caller separately. The same saved caller sends movie 4 then 16. Compare an additional IRQ moving B to ring[0], and a matched held movie 4 with the writer cyclic still delivered.",
  "limits": "Modeled recording state, scheduler, clock and heaps, no active codec lane or real media. Upper mode-2 stage-6 work is not run; a source reference survives this observed window, not necessarily a complete physical STOP.",
  "nodes": [
    {"id":"object.movie-phase-caller","label":"Common stock movie 0x04 and 0x10 caller","space":"runtime-code","addresses":{"C1.62":"0x10459454","C1.70":"0x1045A328"}},
    {"id":"object.movie-first-record-subscriber","label":"Subscriber for the first-record source-slot lookup","space":"runtime-code","addresses":{"C1.62":"0x103CE9E8","C1.70":"0x103CF818"}},
    {"id":"claim.movie-phase-order","label":"In the separate-entry run, movie 4 arrives in state 2 and requests writer 2; the phase reply lets the common caller post movie 16.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-source-reference","label":"A, not B, produces first-record notice. Without worker dispatch, the work receipt still points to A's source slot when conditional teardown ends.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-tail-disposition","label":"Inner close drops lane-1 A (or A and B), zeroes the unread ring; outer reset discards B if still on lane 0. No marked payload read, ring take or encoder command during teardown.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-tail-flush","label":"The observed movie teardown drains these short AVC tails into the encoder.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"condition.movie-upper-entry","label":"The modeled upper STOP returns; a separate invocation of the native common teardown caller is not evidence that a continuous upstream sequence scheduled it."}
  ],
  "edges": [
    ["claim.movie-phase-order","depends_on","object.movie-phase-caller"],
    ["claim.movie-phase-order","limited_by","condition.movie-upper-entry"],
    ["claim.movie-phase-order","depends_on","claim.avc-stop-phase-reply"],
    ["claim.movie-tail-disposition","depends_on","claim.movie-phase-order"],
    ["claim.movie-tail-disposition","depends_on","claim.avc-stop-late-location"],
    ["claim.movie-tail-flush","depends_on","claim.movie-tail-disposition"],
    ["claim.movie-source-reference","depends_on","object.movie-first-record-subscriber"],
    ["claim.movie-tail-disposition","limited_by","condition.avc-stop-output-identity"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.movie-stop-mode2",
  "label": "One mode-2 STOP: first-record worker, 0x041B0060, upper 0x80 and teardown",
  "anchor": "movie-mode2",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_movie_mode2.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/movie_tail_inventory.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_iip_completion.py","scripts/trace_mipu_wait.py"],
  "conditions": "One session-owner STOP after admission of A; late B, single ring entry. Schedule original upper, dispatcher, owner, list, movie and writer handlers. Compare the same session preset with no first-record subscription, and with an existing writer error.",
  "limits": "Modeled recording checkpoints, scheduling, IRQs, memory and one 0x0F allocator node. No 0x2D/0x0C resources, active codec lane, pixels, physical media or successful close. Software list removal and free requests are not hardware last use.",
  "nodes": [
    {"id":"object.movie-mode2-stop","label":"Session-owner STOP entry","space":"runtime-code","addresses":{"C1.62":"0x103E7EF0","C1.70":"0x103E67A4"}},
    {"id":"object.movie-work-callback","label":"Worker tail branch to the 0x041B0060 receiver","space":"runtime-code","addresses":{"C1.62":"0x103CE32A","C1.70":"0x103CF15A"}},
    {"id":"object.movie-stage4-compare","label":"Unsigned current versus target test in substage 4","space":"runtime-code","addresses":{"C1.62":"0x103193EC","C1.70":"0x10319D60"}},
    {"id":"object.movie-upper-post80","label":"Upper 0x80 poster, reached via mode 2 stage 7","space":"runtime-code","addresses":{"C1.62":"0x1045AAE2","C1.70":"0x1045B9B6"}},
    {"id":"claim.movie-receipt-retired","label":"The list worker removes A's receipt, returns the slot to pool list +10, then invokes pool cleanup and requests frees before its result callback. No model heap accepts the frees.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-result-needs-data","label":"Nonzero work+0x28 in 0x041B0060 requires processed payload bytes.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.movie-continuous-stop","label":"With both lookups null, A selects upper 0x40 with movie 4 and 8 before 0x80. Empty bypasses 0x40. Both reach stage 7, upper 0x80, common teardown once and upper state 0; a prior writer error does not change A's route.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-80-needs-close","label":"The upper 0x80 requires a successful writer close.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"condition.movie-mode2-backing","label":"The descriptor routine keeps its initial 1 after null 0x2D and 0x0C lookups. Four report lengths are zero. Writer close returns 1 and sets the error latch."}
  ],
  "edges": [
    ["claim.movie-receipt-retired","depends_on","claim.movie-source-reference"],
    ["claim.movie-receipt-retired","depends_on","object.movie-work-callback"],
    ["claim.movie-result-needs-data","depends_on","claim.movie-receipt-retired"],
    ["claim.movie-result-needs-data","limited_by","condition.movie-mode2-backing"],
    ["claim.movie-continuous-stop","depends_on","object.movie-mode2-stop"],
    ["claim.movie-continuous-stop","depends_on","object.movie-stage4-compare"],
    ["claim.movie-continuous-stop","depends_on","object.movie-upper-post80"],
    ["claim.movie-continuous-stop","depends_on","claim.movie-receipt-retired"],
    ["claim.movie-continuous-stop","depends_on","claim.movie-phase-order"],
    ["claim.movie-continuous-stop","limited_by","condition.movie-mode2-backing"],
    ["claim.movie-continuous-stop","limited_by","condition.avc-stop-output-identity"],
    ["claim.movie-80-needs-close","depends_on","claim.movie-continuous-stop"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.movie-worker-pixels",
  "label": "Single STOP with 0x2D and 0x0C: IIP address programming, output timeout and slot free request",
  "anchor": "movie-worker-pixels",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_movie_worker_pixels.py","scripts/movie_worker_resources.py","scripts/check_movie_mode2.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/movie_tail_inventory.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "One mode-2 STOP per fresh session. Original common and profile-3 resource iterations, A and inverted A, profile 2 without 0x2D, profile 3 without common 0x0C. Real mailbox and wait operations, no completion IRQ.",
  "limits": "Profile byte and loop indices, metadata heap, 0x0F backing, scheduling, cache and MMIO storage are model boundaries. No emulated DMA, actual recording profile, physical free, AVC sample or MOV.",
  "nodes": [
    {"id":"object.movie-resource-selector","label":"Original selector for the profile-specific ROM table","space":"runtime-code","addresses":{"C1.62":"0x10302BFE","C1.70":"0x10303436"}},
    {"id":"object.movie-iip-program","label":"MMIO store of source and 0x2D plane addresses","space":"runtime-code","addresses":{"C1.62":"0x103BF528","C1.70":"0x103C02C4"}},
    {"id":"object.movie-view-length","label":"Store to view 1 length, including zero over zero","space":"runtime-code","addresses":{"C1.62":"0x102B41B0","C1.70":"0x102B4564"}},
    {"id":"claim.movie-worker-resources","label":"Both typed allocations succeed with the common 0x0C and profile-3 0x2D records. Profile 2 has no 0x2D. Losing either resource preserves the default result 1.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-worker-payload","label":"Issuing the two requests suffices for a CPU read of A pixels or a filled view before the slot free request in the no-completion run.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.movie-worker-timeout","label":"The list wait expires while IIP remains active. A second receiver times out, returns status 2 and wakes the sender. View 1 length is written as zero; work result 0 bypasses upper 0x40 with A present.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"condition.movie-worker-devices","label":"Profile 3 is selected by the harness. Device registers store addresses but do not move pixels or issue completion IRQs. IIP still references the slot descriptor at the declined free."}
  ],
  "edges": [
    ["claim.movie-worker-resources","depends_on","object.movie-resource-selector"],
    ["claim.movie-worker-resources","limited_by","condition.movie-worker-devices"],
    ["claim.movie-worker-timeout","depends_on","claim.movie-worker-resources"],
    ["claim.movie-worker-timeout","depends_on","claim.movie-receipt-retired"],
    ["claim.movie-worker-timeout","depends_on","object.movie-iip-program"],
    ["claim.movie-worker-timeout","depends_on","object.movie-view-length"],
    ["claim.movie-worker-timeout","limited_by","condition.movie-worker-devices"],
    ["claim.movie-worker-payload","depends_on","claim.movie-worker-timeout"],
    ["claim.movie-worker-payload","limited_by","condition.movie-worker-devices"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.movie-iip-deadline",
  "label": "Continuous mode-2 STOP: pinned one-shot IIP and JPEG view production versus the native deadlines",
  "anchor": "movie-iip-deadline",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_movie_iip_deadline.py","scripts/movie_iip_model.py","scripts/check_frontend_model_writer.py","scripts/check_movie_worker_pixels.py","scripts/movie_worker_resources.py","scripts/check_movie_mode2.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/movie_tail_inventory.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "One STOP per fresh session. Profile 3, patterned slot A, original low backing or initial pool base 0x90000000. No peripheral, IIP early or late, JPEG only, both, and paired active-byte inversion. qemu-expeed 663416a2 one-shot slices.",
  "limits": "Model RAM, metadata, scheduled IRQ delivery, independent virtual and kernel clocks. Half-height C and out-of-range vertical phase on pass 4. No physical last-use, AVC sample or successful MOV close.",
  "nodes": [
    {"id":"object.movie-iip-start","label":"Stock unit 0x32 start write to 0x20100960","space":"runtime-code","addresses":{"C1.62":"0x103BEA14","C1.70":"0x103BF7B0"}},
    {"id":"object.movie-iip-isr","label":"IIP status acknowledge and channel event","space":"runtime-code","addresses":{"C1.62":"0x103BE7C8","C1.70":"0x103BF564"}},
    {"id":"object.movie-jpeg-go","label":"JPEG GO write after view programming","space":"runtime-code","addresses":{"C1.62":"0x103C0206","C1.70":"0x103C0FA2"}},
    {"id":"object.movie-jpeg-irq","label":"View encoder IRQ 0x69 handler","space":"runtime-code","addresses":{"C1.62":"0x103BF97A","C1.70":"0x103C0716"}},
    {"id":"claim.movie-iip-data","label":"With fixture DRAM placement, IIP writes independently verified Y and half-height C from A before the channel IRQ. Four callbacks beat their list deadlines. A late first callback clears the bank but does not reverse expiry.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-iip-irq-implies-data","label":"The unit status and callback alone guarantee that the model wrote a transformed image. Low A fails the window check but still yields the callback.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.movie-jpeg-views","label":"On the unmodified model, stock retries select four complete JPEG views and work result 1. Inverting A changes views 0, 1 and 2, not the black view 3. IIP alone leaves status 2 and result 0.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-upper40-needs-iip","label":"Upper 0x40 requires IIP completion or a contribution from A. JPEG alone encodes the untouched markers and also reaches 0x40 with IIP still active at free.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"condition.movie-iip-format","label":"Profile 3 is supplied. The unmodified resampler uses half-height C even on tag 1. Its signed-32 Y decode yields no input rows on pass 4. Timer order is scheduled, not measured."}
  ],
  "edges": [
    ["claim.movie-iip-data","depends_on","claim.movie-worker-resources"],
    ["claim.movie-iip-data","depends_on","claim.movie-worker-timeout"],
    ["claim.movie-iip-data","depends_on","object.movie-iip-start"],
    ["claim.movie-iip-data","depends_on","object.movie-iip-isr"],
    ["claim.movie-iip-data","limited_by","condition.movie-iip-format"],
    ["claim.movie-iip-irq-implies-data","depends_on","claim.movie-iip-data"],
    ["claim.movie-jpeg-views","depends_on","claim.movie-iip-data"],
    ["claim.movie-jpeg-views","depends_on","object.movie-jpeg-go"],
    ["claim.movie-jpeg-views","depends_on","object.movie-jpeg-irq"],
    ["claim.movie-jpeg-views","limited_by","condition.movie-iip-format"],
    ["claim.movie-jpeg-views","limited_by","condition.avc-stop-output-identity"],
    ["claim.movie-upper40-needs-iip","depends_on","claim.movie-jpeg-views"],
    ["claim.movie-upper40-needs-iip","depends_on","claim.movie-receipt-retired"],
    ["claim.movie-upper40-needs-iip","depends_on","claim.movie-continuous-stop"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.movie-iip-phase",
  "label": "Pass-4 Y phase: stock field, independent reader, row-labelled IIP and JPEG controls",
  "anchor": "movie-iip-phase",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_movie_iip_phase.py","scripts/movie_iip_phase_stock.py","scripts/check_movie_iip_deadline.py","scripts/movie_iip_model.py","scripts/check_frontend_model_writer.py","scripts/check_movie_worker_pixels.py","scripts/movie_worker_resources.py","scripts/check_movie_mode2.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/movie_tail_inventory.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Profile 3, initial DRAM pool 0x90000000, pinned qemu-expeed 663416a2 versus opt-in Y decode, fresh STOPs with patterned, inverted, labelled, C-poisoned and late controls. Separate stock caller and arithmetic/field probes.",
  "limits": "The independent reader and surface helpers are not called in this STOP. No physical sampling claim. Half-height model C persists. Upper 0x80 does not prove a sample or MOV close.",
  "nodes": [
    {"id":"object.movie-phase-builder","label":"Stock scaler builder","space":"runtime-code","addresses":{"C1.62":"0x102B8350","C1.70":"0x102B8704"}},
    {"id":"object.movie-phase-reader","label":"Separate Y height calculation with signed 31-bit extract","space":"runtime-code","addresses":{"C1.62":"0x102B944A","C1.70":"0x102B97FE"}},
    {"id":"object.movie-chroma-origin","label":"Stock C origin by tag and pitch","space":"runtime-code","addresses":{"C1.62":"0x103A4960","C1.70":"0x103A568C"}},
    {"id":"claim.movie-iip-phase","label":"The guest packs bits 30:0 of signed Q16 Y and preserves bit 31. A second guest caller binds the same builder to SBFX. The pass-4 value is -59.5, not +32708.5.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-iip-phase-rows","label":"Decoding only that field restores all 360 source Y rows and active JPEG rows 15 through 104. Earlier views and IIP deadline decisions are unchanged.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-iip-chroma-layout","label":"Stock tag 1 addresses full-height C, unlike tag 2. With only the Y fix, modeled IIP and JPEG use half the active C rows, distinct from storage alignment.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"condition.movie-chroma-conversion","label":"The Y-only model does not expand C writes or JPEG source reads. Hardware sampling remains unobserved."}
  ],
  "edges": [
    ["claim.movie-iip-phase","depends_on","object.movie-phase-builder"],
    ["claim.movie-iip-phase","depends_on","object.movie-phase-reader"],
    ["claim.movie-iip-phase","depends_on","claim.movie-iip-data"],
    ["claim.movie-iip-phase-rows","depends_on","claim.movie-iip-phase"],
    ["claim.movie-iip-phase-rows","depends_on","claim.movie-jpeg-views"],
    ["claim.movie-iip-phase-rows","limited_by","condition.movie-chroma-conversion"],
    ["claim.movie-iip-phase-rows","limited_by","condition.avc-stop-output-identity"],
    ["claim.movie-iip-chroma-layout","depends_on","object.movie-chroma-origin"],
    ["claim.movie-iip-chroma-layout","depends_on","claim.movie-iip-data"],
    ["claim.movie-iip-chroma-layout","limited_by","condition.movie-chroma-conversion"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.movie-iip-chroma",
  "label": "Vertical C controls on the stock movie IIP windows and JPEG view reader",
  "anchor": "movie-iip-chroma",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_movie_chroma.py","scripts/movie_chroma_stock.py","scripts/check_movie_iip_phase.py","scripts/movie_iip_phase_stock.py","scripts/check_movie_iip_deadline.py","scripts/movie_iip_model.py","scripts/check_frontend_model_writer.py","scripts/check_movie_worker_pixels.py","scripts/movie_worker_resources.py","scripts/check_movie_mode2.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/movie_tail_inventory.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "One profile-3 STOP per session with DRAM pool 0x90000000. Same Y phase fix throughout. Paired native builders and RGB probe; pinned 663416a2 plus Y fix versus optional C patch. Constant Y, unique C rows, tag-2 first output, same-surface JPEG controls, original pattern and late callback.",
  "limits": "8-bit two-plane window modes only. The alternate descriptor and RGB caller are fixtures. Repeating rows at the final window is a model choice. No proof of hardware filtering, physical component order, AVC samples or MOV close.",
  "nodes": [
    {"id":"object.movie-chroma-packer","label":"Pack IIP window fields including +21 into bits 11:8","space":"runtime-code","addresses":{"C1.62":"0x103BF3AE","C1.70":"0x103C014A"}},
    {"id":"object.movie-chroma-jpeg","label":"JPEG source format store at 0x24072000","space":"runtime-code","addresses":{"C1.62":"0x103BFD10","C1.70":"0x103C0AAC"}},
    {"id":"object.movie-chroma-rgb","label":"Separate CPU producer of tag-1 interleaved pairs","space":"runtime-code","addresses":{"C1.62":"0x102B49EA","C1.70":"0x102B4D9E"}},
    {"id":"claim.movie-chroma-selectors","label":"With data format 0 and two planes, full versus half C height maps to IIP window [11:8] = 0 versus 2 and JPEG [2:0] = 1 versus 2. Pitches, dimensions and JPEG downscale are separate.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-chroma-components","label":"The stock CPU producer writes Cb then Cr on each tag-1 row for adjacent RGB pairs and rejects tag 2 without touching the planes.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-chroma-replay","label":"The field-driven model writes and reads 120 C rows in pass 4. In a separate first-output tag-2 control the producer and both consumers switch from 2160 to 1080 distinct rows.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-chroma-producer-only","label":"Expanding only the IIP output is sufficient. The old JPEG reader ignores changes to the lower 60 rows of the same corrected surface.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"condition.movie-chroma-hardware","label":"The input A byte order is a fixture assumption. Hardware filtering, lane order, unit 4A processing and physical JPEG sampling remain open."}
  ],
  "edges": [
    ["claim.movie-chroma-selectors","depends_on","object.movie-chroma-packer"],
    ["claim.movie-chroma-selectors","depends_on","object.movie-chroma-jpeg"],
    ["claim.movie-chroma-selectors","depends_on","claim.movie-iip-chroma-layout"],
    ["claim.movie-chroma-components","depends_on","object.movie-chroma-rgb"],
    ["claim.movie-chroma-components","limited_by","condition.movie-chroma-hardware"],
    ["claim.movie-chroma-replay","depends_on","claim.movie-iip-phase-rows"],
    ["claim.movie-chroma-replay","depends_on","claim.movie-chroma-selectors"],
    ["claim.movie-chroma-replay","depends_on","claim.movie-chroma-components"],
    ["claim.movie-chroma-replay","limited_by","condition.movie-chroma-hardware"],
    ["claim.movie-chroma-replay","limited_by","condition.avc-stop-output-identity"],
    ["claim.movie-chroma-producer-only","depends_on","claim.movie-chroma-replay"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.movie-jpeg-consumer",
  "label": "Four STOP JPEG views through movie metadata to FS finalization",
  "anchor": "movie-jpeg-consumer",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/trace_resource50_fill.py","scripts/check_movie_iip_phase.py","scripts/movie_iip_phase_stock.py","scripts/check_movie_iip_deadline.py","scripts/movie_iip_model.py","scripts/check_frontend_model_writer.py","scripts/check_movie_worker_pixels.py","scripts/movie_worker_resources.py","scripts/check_movie_mode2.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/movie_tail_inventory.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Continuous profile-3 STOP with corrected Y and C and pool 0x90000000. Original checkpoint, partial OPEN, marked valid JPEG2, metadata format switch and omitted FS sizing query. Separate stock reader in RAM.",
  "limits": "Bus transfer and device status modeled. File backend absent before STOP. No proof of a physical write, AVC sample, successful MOV close, on-camera playback or tag-2 color order.",
  "nodes": [
    {"id":"object.movie-ncdt-composer","label":"Nikon NCDT composer and still-view packer","space":"runtime-code","addresses":{"C1.62":"0x104AEB72","C1.70":"0x104B236E"}},
    {"id":"object.movie-view-selector","label":"Still-view read selector including NCVW fallback","space":"runtime-code","addresses":{"C1.62":"0x104AD61C","C1.70":"0x104B0E18"}},
    {"id":"object.movie-fs-final","label":"FS request 0x20 handler for movie finalization","space":"runtime-code","addresses":{"C1.62":"0x104DDDA4","C1.70":"0x104E1694"}},
    {"id":"object.movie-udta","label":"Container user-data header and payload attachment","space":"runtime-code","addresses":{"C1.62":"0x1051FD84","C1.70":"0x105236E0"}},
    {"id":"object.movie-file-open-adapter","label":"File opener with null backend in this replay","space":"runtime-code","addresses":{"C1.62":"0x1053463E","C1.70":"0x105380FA"}},
    {"id":"object.movie-avc-lane0","label":"AVC lane-0 queue consumer, distinct from upper STOP 0x40","space":"runtime-code","addresses":{"C1.62":"0x10486DE0","C1.70":"0x10487CB0"}},
    {"id":"claim.movie-jpeg-roles","label":"Upper 0x40 packages JPEG3/0/1/2 as NCTH/NCVW/NCM1/NCM2 in NCDT. The stock reader selects these views; the JPEG2 DQT control changes only NCM2[7].","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-jpeg-fs","label":"The movie and writer forward one metadata span to FS 0x20 for udta. A null backend at OPEN leaves a logical handle without a container. Both helpers return 3; FS replies (1,1) and the writer latches error before teardown.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-jpeg-saved","label":"The four JPEGs are AVC samples and the final reply with upper 0x80 establishes a saved MOV. This path packages still views and reaches teardown with an error.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.movie-avc-lane0","label":"The 0x420C0003 receiver has a separate lane-0 enqueue and task bit 0x40 leading to a bundle peek in states 1/2. Only lifecycle notices executed in the JPEG replay.","evidence":["static"],"hypothesis":"supported"},
    {"id":"condition.movie-jpeg-io","label":"Profile 3, partial OPEN, scratch pool and bus copy are modeled. Readback is a separate RAM replay. No file write, file offset, confirmed flush, successful close or hardware observation."}
  ],
  "edges": [
    ["claim.movie-jpeg-roles","depends_on","claim.movie-chroma-replay"],
    ["claim.movie-jpeg-roles","depends_on","claim.movie-jpeg-views"],
    ["claim.movie-jpeg-roles","depends_on","object.movie-ncdt-composer"],
    ["claim.movie-jpeg-roles","depends_on","object.movie-view-selector"],
    ["claim.movie-jpeg-roles","limited_by","condition.movie-jpeg-io"],
    ["claim.movie-jpeg-fs","depends_on","claim.movie-jpeg-roles"],
    ["claim.movie-jpeg-fs","depends_on","claim.movie-continuous-stop"],
    ["claim.movie-jpeg-fs","depends_on","object.movie-file-open-adapter"],
    ["claim.movie-jpeg-fs","depends_on","object.movie-fs-final"],
    ["claim.movie-jpeg-fs","depends_on","object.movie-udta"],
    ["claim.movie-jpeg-fs","limited_by","condition.movie-jpeg-io"],
    ["claim.movie-jpeg-saved","depends_on","claim.movie-jpeg-fs"],
    ["claim.movie-jpeg-saved","limited_by","condition.avc-stop-output-identity"],
    ["claim.movie-avc-lane0","depends_on","claim.avc-stop-phase-reply"],
    ["claim.movie-avc-lane0","depends_on","object.movie-avc-lane0"],
    ["claim.movie-avc-lane0","limited_by","condition.avc-stop-output-identity"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-output-lane0",
  "label": "Grouped AVC 0x420C0003 through output lane 0 to writer admission and FS refusal",
  "anchor": "avc-output-lane0",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_image_wait.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py","scripts/trace_frame_identity.py"],
  "conditions": "Single movie STOP window, 4K session, partial OPEN and stock writer initialization. Modeled type-4 NAL records and synthetic decodable IDRs. Empty, 14/15, invalid reported VCL, budget boundary, zero budget and omitted initialization controls.",
  "limits": "Not a device completion. No bank or timestamp identity, physical reuse, working storage backend, saved sample or closed MOV.",
  "nodes": [
    {"id":"object.avc-result-callback","label":"Registered codec callback: modeled type 4 and NAL descriptors enter here","space":"runtime-code","addresses":{"C1.62":"0x104A3D74","C1.70":"0x104A4C44"}},
    {"id":"object.avc-result-formatter","label":"AVC result group formatter","space":"runtime-code","addresses":{"C1.62":"0x104A369A","C1.70":"0x104A456A"}},
    {"id":"object.avc-output-sender","label":"Inner worker BLX publishing 0x420C0003","space":"runtime-code","addresses":{"C1.62":"0x104A3AB0","C1.70":"0x104A4980"}},
    {"id":"object.avc-output-queue","label":"Two lanes of 0x3F0-byte output bundles","space":"runtime-ram","addresses":{"C1.62":"0xC1F563A8","C1.70":"0xC1F58E28"}},
    {"id":"object.avc-output-budget","label":"Unsigned session limit vs reservation plus charge","space":"runtime-code","addresses":{"C1.62":"0x10486FB8","C1.70":"0x10487E88"}},
    {"id":"object.avc-writer-queue","label":"Three movie writer lanes of 0x3F8-byte packets","space":"runtime-ram","addresses":{"C1.62":"0xC1F56E00","C1.70":"0xC1F59880"}},
    {"id":"object.avc-writer-submit","label":"Writer submits parameter sets and sample descriptors to FS","space":"runtime-code","addresses":{"C1.62":"0x104A7060","C1.70":"0x104A7F30"}},
    {"id":"object.avc-sample-context","label":"Null context branch for the first sample","space":"runtime-code","addresses":{"C1.62":"0x105201B8","C1.70":"0x10523B14"}},
    {"id":"object.avc-output-release","label":"Writer callback retires output lane 1","space":"runtime-code","addresses":{"C1.62":"0x10487BE4","C1.70":"0x10488AB4"}},
    {"id":"object.avc-output-credit","label":"Inner worker stores remaining stream debit","space":"runtime-code","addresses":{"C1.62":"0x104A3B0A","C1.70":"0x104A49DA"}},
    {"id":"claim.avc-output-group","label":"The stock worker publishes one 0x420C0003 group with 15 members, not one wake per picture. An invalid reported first VCL type yields a zero bundle rejected before enqueue.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-output-writer","label":"Movie writer accepts the group and repacks the 15 supplied IDRs in place. At a limit below 52915308 it still queues but discards without payload access.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-output-storage","label":"Writer admission establishes a stored sample. In this replay FS receives 15 descriptors, but the first sample returns 3 on the null container and FS reports 2.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-output-credit","label":"After FS refusal the odd sequence selects the callback, clearing both queue entries and returning 486508 bytes of credit. Without pre-OPEN initialization sequence zero leaves output lane 1 occupied.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-output-mov","label":"The fixture is now verified with local storage. Does a physical recording follow the same path?","evidence":["unverified"],"hypothesis":"open"},
    {"id":"condition.avc-output-model","label":"Modeled stream, event, memory, session budget and IRQ schedule. No encoder or file backend. Releasing accounting credit does not prove storage reuse."}
  ],
  "edges": [
    ["claim.avc-output-group","depends_on","claim.avc-stop-alarm"],
    ["claim.avc-output-group","depends_on","claim.movie-avc-lane0"],
    ["claim.avc-output-group","depends_on","object.avc-result-callback"],
    ["claim.avc-output-group","depends_on","object.avc-result-formatter"],
    ["claim.avc-output-group","depends_on","object.avc-output-sender"],
    ["claim.avc-output-group","depends_on","object.avc-output-queue"],
    ["claim.avc-output-group","limited_by","condition.avc-output-model"],
    ["claim.avc-output-writer","depends_on","claim.avc-output-group"],
    ["claim.avc-output-writer","depends_on","object.avc-output-budget"],
    ["claim.avc-output-writer","depends_on","object.avc-writer-queue"],
    ["claim.avc-output-writer","depends_on","object.avc-writer-submit"],
    ["claim.avc-output-writer","limited_by","condition.avc-output-model"],
    ["claim.avc-output-storage","depends_on","claim.avc-output-writer"],
    ["claim.avc-output-storage","depends_on","claim.movie-jpeg-fs"],
    ["claim.avc-output-storage","depends_on","object.avc-sample-context"],
    ["claim.avc-output-storage","limited_by","condition.avc-output-model"],
    ["claim.avc-output-credit","depends_on","claim.avc-output-writer"],
    ["claim.avc-output-credit","depends_on","claim.avc-output-storage"],
    ["claim.avc-output-credit","depends_on","object.avc-output-release"],
    ["claim.avc-output-credit","depends_on","object.avc-output-credit"],
    ["claim.avc-output-credit","limited_by","condition.avc-output-model"],
    ["question.avc-output-mov","depends_on","claim.movie-file-saved"],
    ["question.avc-output-mov","depends_on","claim.movie-file-ack"],
    ["question.avc-output-mov","depends_on","claim.movie-file-failure"],
    ["question.avc-output-mov","depends_on","claim.avc-output-writer"],
    ["question.avc-output-mov","depends_on","claim.avc-output-storage"],
    ["question.avc-output-mov","depends_on","claim.avc-output-credit"],
    ["question.avc-output-mov","limited_by","condition.avc-output-model"],
    ["claim.avc-output-group","limited_by","condition.avc-stop-output-identity"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.movie-file-backend",
  "label": "From 15 synthetic AVC results to a closed, independently verified local MOV",
  "anchor": "movie-file-backend",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/movie_extent_probe.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py","scripts/trace_frame_identity.py"],
  "conditions": "Continuous writer OPEN through STOP on the original synthetic AVC group, 64 MiB limit, 128 KiB media alignment, local file callbacks. No backend, failed first write and missing switch controls. Separate original FAT-cache probe.",
  "limits": "Modeled storage extents, memory transfers and codec completions. No physical encoding, directory commit, JPEG integration or card recording.",
  "nodes": [
    {"id":"object.movie-file-open","label":"Original container creation after a live lower OPEN","space":"runtime-code","addresses":{"C1.62":"0x104DE7E0","C1.70":"0x104E20D0"}},
    {"id":"object.movie-file-buffer","label":"Buffered write worker handler","space":"runtime-code","addresses":{"C1.62":"0x10760934","C1.70":"0x1076349C"}},
    {"id":"object.movie-file-switch","label":"Sixth operation before finalization","space":"runtime-code","addresses":{"C1.62":"0x105346F6","C1.70":"0x105381B2"}},
    {"id":"object.movie-file-join","label":"Lower close links the new tail to the old head","space":"runtime-code","addresses":{"C1.62":"0x10467A9E","C1.70":"0x10468972"}},
    {"id":"object.movie-file-finalize","label":"Movie container finalizer","space":"runtime-code","addresses":{"C1.62":"0x10538A00","C1.70":"0x1053C4BC"}},
    {"id":"object.movie-file-error","label":"Writer stores drain error after failed write","space":"runtime-code","addresses":{"C1.62":"0x104A6964","C1.70":"0x104A7834"}},
    {"id":"claim.movie-file-extents","label":"A separate stock FAT-cache replay confirms that the new extent precedes the old one and rounds up to a cluster.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-file-saved","label":"Stock writer with modeled local storage saves a verified 617290-byte MOV: 15 exact samples in ID order, 15 decoded frames and a real close.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.movie-file-ack","label":"Zero STOP and successful close suffice to prove a valid MOV. Without SWITCH the header overwrites media despite both results.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.movie-file-failure","label":"A real first-write EBADF reaches drain status 4, writer error 1 and phase 10 result 1 despite a later zero finalizer and local close.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"condition.movie-file-model","label":"Host files and fsync, 128 KiB alignment, modeled RAM and DMA, guest task scheduling, synthetic AVC. Separate FAT cache, not a mounted volume."},
    {"id":"question.movie-file-source","label":"Can one Y/C generation be matched to the actual encoder job and bytes behind this AVC callback without a codec fixture?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.movie-file-extents","depends_on","object.movie-file-join"],
    ["claim.movie-file-extents","limited_by","condition.movie-file-model"],
    ["claim.movie-file-saved","depends_on","claim.avc-output-writer"],
    ["claim.movie-file-saved","depends_on","claim.movie-continuous-stop"],
    ["claim.movie-file-saved","depends_on","claim.movie-file-extents"],
    ["claim.movie-file-saved","depends_on","object.movie-file-open"],
    ["claim.movie-file-saved","depends_on","object.movie-file-buffer"],
    ["claim.movie-file-saved","depends_on","object.movie-file-finalize"],
    ["claim.movie-file-saved","depends_on","object.movie-file-switch"],
    ["claim.movie-file-saved","limited_by","condition.movie-file-model"],
    ["claim.movie-file-ack","depends_on","claim.movie-file-saved"],
    ["claim.movie-file-ack","depends_on","object.movie-file-switch"],
    ["claim.movie-file-ack","limited_by","condition.movie-file-model"],
    ["claim.movie-file-failure","depends_on","object.movie-file-error"],
    ["claim.movie-file-failure","depends_on","object.movie-file-buffer"],
    ["claim.movie-file-failure","limited_by","condition.movie-file-model"],
    ["question.movie-file-source","depends_on","claim.movie-file-saved"],
    ["question.movie-file-source","limited_by","condition.avc-stop-output-identity"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-pixel-movie",
  "label": "From marked Full HD Y/C through modeled I_PCM and native IRQ delivery to a verified MOV",
  "anchor": "avc-pixel-movie",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py","scripts/trace_frame_identity.py"],
  "conditions": "Marked 1920x1080 Y, neutral C, stock 1/5/0 preset, pinned H.264 core with scripts/avc_pixel_probe.c. Single-GOP controls and continuous A-to-B vs A-to-A with 2000 ms OPEN input; zero-duration discard.",
  "limits": "Modeled command sync, scheduling, device and files. Two fresh IDRs at most, not real-time encoding. No level, physical DMA, bitrate, sensor or N-Log claim.",
  "nodes": [
    {"id":"object.avc-pixel-preset","label":"Original Full HD preset row copy","space":"runtime-code","addresses":{"C1.62":"0x105204C6","C1.70":"0x10523E22"}},
    {"id":"object.avc-pixel-start","label":"Guest call to issue picture command C00=8000","space":"runtime-code","addresses":{"C1.62":"0x105A190C","C1.70":"0x105AB4E4"}},
    {"id":"object.avc-pixel-irq","label":"Stock IRQ 110 entry for the H.264 device","space":"runtime-code","addresses":{"C1.62":"0x1051B90C","C1.70":"0x1051F268"}},
    {"id":"object.avc-pixel-worker","label":"H264EV1 worker handler","space":"runtime-code","addresses":{"C1.62":"0x1051B8A0","C1.70":"0x1051F1FC"}},
    {"id":"object.avc-pixel-type4","label":"Native dispatch of type 4 from device records","space":"runtime-code","addresses":{"C1.62":"0x105A1042","C1.70":"0x105AAC1A"}},
    {"id":"claim.avc-pixel-pin","label":"The unchanged pin starts encoding on +454=2. Instead it disarms the timer and the guest blocks before DMA.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-pixel-idr","label":"With readiness and command gating, the model reads the first guest-selected Y/C pair and writes an exact I_PCM IDR. P-skip reads no new pixels.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-pixel-movie","label":"Native IRQ processing and writer save an IDR and 59 P-skip samples. Two separate marked inputs differ at exactly 220800 decoded Y positions per build.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"condition.avc-pixel-model","label":"Supplied Y/C and descriptors, H.264 core at 663416a2, added readiness and END scheduling, local two-extent storage. No physical input or level validation."},
    {"id":"question.avc-pixel-next","label":"Does a later IDR in this live session read a newly refilled generation across the GOP boundary? See claim.avc-next-idr for the two-GOP answer.","anchor":"avc-next-idr","evidence":["unverified"],"hypothesis":"open"},
    {"id":"object.avc-next-submit","label":"Full HD input submitter","anchor":"avc-next-idr","space":"runtime-code","addresses":{"C1.62":"0x10486644","C1.70":"0x10487514"}},
    {"id":"object.avc-next-duration","label":"Compare configured duration plus 1000 against elapsed milliseconds","anchor":"avc-next-idr","space":"runtime-code","addresses":{"C1.62":"0x10486EB6","C1.70":"0x10487D86"}},
    {"id":"claim.avc-next-duration","label":"At zero duration the 120-sample offer crosses the 1000 ms threshold. The writer discards group two despite sufficient byte budget.","anchor":"avc-next-idr","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-next-idr","label":"One session reads generations 1 and 61 via pair 0/1 and saves A x 60 then B x 60. A valid A-to-A file fails the pixel check at index 60.","anchor":"avc-next-idr","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-next-producer","label":"Can an upstream Full HD producer populate the submitted planes with verified content and lifetime? See claim.avc-producer for mode 6.","anchor":"avc-producer","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-pixel-pin","depends_on","claim.cpu-command"],
    ["claim.avc-pixel-idr","depends_on","object.avc-pixel-preset"],
    ["claim.avc-pixel-idr","depends_on","object.avc-pixel-start"],
    ["claim.avc-pixel-idr","limited_by","condition.avc-pixel-model"],
    ["claim.avc-pixel-idr","supports","question.pixel-read"],
    ["claim.avc-pixel-movie","depends_on","claim.avc-pixel-idr"],
    ["claim.avc-pixel-movie","depends_on","object.avc-pixel-irq"],
    ["claim.avc-pixel-movie","depends_on","object.avc-pixel-worker"],
    ["claim.avc-pixel-movie","depends_on","object.avc-pixel-type4"],
    ["claim.avc-pixel-movie","depends_on","claim.movie-file-extents"],
    ["claim.avc-pixel-movie","depends_on","claim.avc-output-writer"],
    ["claim.avc-pixel-movie","limited_by","condition.avc-pixel-model"],
    ["claim.avc-pixel-movie","supports","question.movie-file-source"],
    ["question.avc-pixel-next","depends_on","claim.avc-pixel-movie"],
    ["question.avc-pixel-next","limited_by","condition.avc-pixel-model"],
    ["claim.avc-next-duration","depends_on","object.avc-next-duration"],
    ["claim.avc-next-duration","limited_by","condition.avc-pixel-model"],
    ["claim.avc-next-idr","supports","question.avc-pixel-next"],
    ["claim.avc-next-idr","depends_on","object.avc-next-submit"],
    ["claim.avc-next-idr","depends_on","claim.avc-pixel-movie"],
    ["claim.avc-next-idr","depends_on","claim.avc-next-duration"],
    ["claim.avc-next-idr","limited_by","condition.avc-pixel-model"],
    ["question.avc-next-producer","depends_on","claim.avc-next-idr"],
    ["question.avc-next-producer","limited_by","condition.avc-pixel-model"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-producer",
  "label": "Live Full HD IIP writes to the native AVC card pool, two IDRs and one MOV",
  "anchor": "avc-producer",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_avc_producer.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Mode 6, kind 9, synthetic W8 memory, live-row fix, 120 ticks, two groups at 120000/1001. Native pool, original node 77, 2000 ms OPEN input. Matched low-backing, repeated-status and cached-row controls.",
  "limits": "Modeled task windows, hardware and RAM. Actual memory transfers and a closed local MOV; not a sensor path, physical release guarantee, color order or N-Log.",
  "nodes": [
    {"id":"object.avc-producer-filter","label":"Original movie snapshot filter","space":"runtime-code","addresses":{"C1.62":"0x10354C54","C1.70":"0x10355B90"}},
    {"id":"object.avc-producer-row","label":"IIP live ring row address store","space":"runtime-code","addresses":{"C1.62":"0x103BEB38","C1.70":"0x103BF8D4"}},
    {"id":"object.avc-producer-refill","label":"Four-slot refill gate","space":"runtime-code","addresses":{"C1.62":"0x1026A31A","C1.70":"0x1026A456"}},
    {"id":"object.avc-producer-submit","label":"Card worker call to AVC submit","space":"runtime-code","addresses":{"C1.62":"0x1026B0F6","C1.70":"0x1026B232"}},
    {"id":"claim.avc-producer-mode","label":"Raw rate 0 selects AVC rate index 5 and matches mode 6, job 9. Raw 5 maps to 25 fps instead.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-producer","label":"The live IIP model fills W1 from W8. Native card slots 0 and 45 supply the exact two IDRs in one A-to-B MOV. Neither backing is overwritten before its AVC read.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-producer-fresh","label":"A wake and accepted card descriptor prove fresh pixels. The stock queue also accepts poison and generation 2 at submission 31 without new DMA.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"condition.avc-producer","label":"Supplied W8 DRAM bytes and task windows. Explicit LV ticks, temporary no-stream cache change, existing H.264 timing adapter and local file backend. No menu-to-OPEN or physical DMA claim."},
    {"id":"question.avc-w8-source","label":"Which upstream operation actually writes the mode-6 frame+94 W8 pair, with what generation, pitch and crop? See claim.avc-w8-source.","anchor":"avc-w8-source","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-producer-mode","depends_on","object.avc-producer-filter"],
    ["claim.avc-producer","depends_on","claim.avc-producer-mode"],
    ["claim.avc-producer","depends_on","object.avc-producer-row"],
    ["claim.avc-producer","depends_on","object.avc-producer-refill"],
    ["claim.avc-producer","depends_on","object.avc-producer-submit"],
    ["claim.avc-producer","depends_on","claim.avc-next-idr"],
    ["claim.avc-producer","supports","question.avc-next-producer"],
    ["claim.avc-producer","limited_by","condition.avc-producer"],
    ["claim.avc-producer-fresh","depends_on","object.avc-producer-submit"],
    ["claim.avc-producer-fresh","limited_by","condition.avc-producer"],
    ["question.avc-w8-source","depends_on","claim.avc-producer"],
    ["question.avc-w8-source","limited_by","condition.avc-producer"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-w8-source",
  "label": "Mode-6 MIPU writes W8 before IIP, AVC and two IDRs in one MOV",
  "anchor": "avc-w8-source",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_avc_w8.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/check_avc_producer.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Profile 2, supplied FE setup and marked scenes. Native mode-6 resource and packet windows, modeled FE and MIPU, guarded W8 to W1 rows, 2000 ms OPEN input and two 60-result groups.",
  "limits": "Modeled gain, calibration, tasks and timing. IRQ delivered after callback. No MIPU bank refill, sustained release, native sensor setup, physical exposure or N-Log claim.",
  "nodes": [
    {"id":"object.avc-w8-reserve","label":"Mode 6 reserve of resource 0x1A","space":"runtime-code","addresses":{"C1.62":"0x102669A8","C1.70":"0x10266AE4"}},
    {"id":"object.avc-w8-assign","label":"Publish replenished surface pointer at frame+0x94","space":"runtime-code","addresses":{"C1.62":"0x10264412","C1.70":"0x1026454E"}},
    {"id":"object.avc-w8-x","label":"MIPU ch0 width and horizontal origin store","space":"runtime-code","addresses":{"C1.62":"0x1036C49C","C1.70":"0x1036CC98"}},
    {"id":"object.avc-w8-y","label":"MIPU ch0 height and vertical origin store","space":"runtime-code","addresses":{"C1.62":"0x1036C48C","C1.70":"0x1036CC88"}},
    {"id":"object.avc-w8-start","label":"MIPU START from 0x42190803","space":"runtime-code","addresses":{"C1.62":"0x1036B90C","C1.70":"0x1036C108"}},
    {"id":"object.avc-w8-refill","label":"MIPU bank refill predicate on +8C","space":"runtime-code","addresses":{"C1.62":"0x10269E98","C1.70":"0x10269FD4"}},
    {"id":"claim.avc-w8-owner","label":"Profile 2 resource 0x1A supplies two recurring spans for 120 distinct W8 objects published to separate MIPU and IIP lists.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-crop","label":"The two origin words crop RAW columns and rows at MIPU; IIP reads from W8 offset zero at stride 2016.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-source","label":"Nikon programs MIPU; the model fills W8 from RAW. With scheduled DRAM rows, both generations reach IDRs 1 and 61 and 120 decoded pictures in one MOV.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-fresh","label":"A new MIPU event and successful submit imply fresh W8 pixels. The same-key control instead submits A at 61 without new upstream writes.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"condition.avc-w8","label":"Synthetic FE inputs, power and calibration, modeled scheduling and W8 row fix. Status 0x1000 leaves gate zero and 116 MIPU references pending."},
    {"id":"question.avc-w8-refill","label":"What raises MIPU status 0x400, enables +8C and retires or refills the pending W8 descriptors? See claim.avc-w8-refill for the conditional result.","anchor":"avc-w8-refill","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-w8-owner","depends_on","object.avc-w8-reserve"],
    ["claim.avc-w8-owner","depends_on","object.avc-w8-assign"],
    ["claim.avc-w8-crop","depends_on","object.avc-w8-x"],
    ["claim.avc-w8-crop","depends_on","object.avc-w8-y"],
    ["claim.avc-w8-source","depends_on","object.avc-w8-start"],
    ["claim.avc-w8-source","depends_on","claim.avc-w8-owner"],
    ["claim.avc-w8-source","depends_on","claim.avc-w8-crop"],
    ["claim.avc-w8-source","depends_on","claim.avc-producer"],
    ["claim.avc-w8-source","supports","question.avc-w8-source"],
    ["claim.avc-w8-source","limited_by","condition.avc-w8"],
    ["claim.avc-w8-fresh","depends_on","object.avc-w8-start"],
    ["claim.avc-w8-fresh","limited_by","condition.avc-w8"],
    ["question.avc-w8-refill","depends_on","claim.avc-w8-source"],
    ["question.avc-w8-refill","depends_on","object.avc-w8-refill"],
    ["question.avc-w8-refill","limited_by","condition.avc-w8"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-w8-refill",
  "label": "W8 bank requests: pinned status failure, native node 2, two conditional thresholds and frame ownership",
  "anchor": "avc-w8-refill",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_w8_refill.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/check_avc_w8.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/check_avc_producer.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Full HD mode 6, profile 2. Original START return and graph worker. Pinned stream vs opt-in vector consumption at fixed gain. Separate supplied-status and disposal controls.",
  "limits": "Neither assumed threshold establishes the device source of bit 10. Serial task scheduling and supplied RAW admissions. No movie STOP to capture disposal link, physical DMA or N-Log.",
  "nodes": [
    {"id":"object.avc-w8-worker","label":"Mode 6 graph node 2 operation","space":"runtime-code","addresses":{"C1.62":"0x10269D1C","C1.70":"0x10269E58"}},
    {"id":"object.avc-w8-status","label":"Original MIPU read before W1C","space":"runtime-code","addresses":{"C1.62":"0x1036E3BC","C1.70":"0x1036EBB8"}},
    {"id":"object.avc-w8-latch","label":"Status bit 10 sets handler context+8C","space":"runtime-code","addresses":{"C1.62":"0x102647F4","C1.70":"0x10264930"}},
    {"id":"object.avc-w8-active","label":"START sender sets request_base+4 on return","space":"runtime-code","addresses":{"C1.62":"0x102C1440","C1.70":"0x102C17F4"}},
    {"id":"object.avc-w8-publish","label":"Bank publisher with enable check","space":"runtime-code","addresses":{"C1.62":"0x102C1576","C1.70":"0x102C192A"}},
    {"id":"object.avc-w8-clear","label":"Frame disposal clears +94","space":"runtime-code","addresses":{"C1.62":"0x10266DA4","C1.70":"0x10266EE0"}},
    {"id":"claim.avc-w8-event","label":"FRAME_DONE or the guest counter generates bit 10. The pinned 120 callbacks and separate wrap control never set the latch.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-refill","label":"Delivered bit 10 latches +8C. With RAW credit, active START sender and two conditional bank devices, node 2 commits 29 alternating updates. Both produce the same two IDRs.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-disposal","label":"The 120 frames still own W8 metadata at movie STOP. Only a separate capture disposal window frees records and objects and clears frame+94.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"condition.avc-w8-refill","label":"The pin emits 0x1000 only on stream ticks. Service after 3 or 4 entries is an explicit hypothesis; the bench schedules packets, RAW admissions and separate disposal."},
    {"id":"question.avc-w8-bit10","label":"Which device transition raises bit 10 relative to the third/fourth transfers, line cursor, bank select and +10 commit?","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.avc-w8-lifetime","anchor":"avc-w8-lifetime","label":"What schedules capture disposal of the last frame+94 owner after both W8 subscribers and movie STOP?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-w8-event","depends_on","object.avc-w8-status"],
    ["claim.avc-w8-event","depends_on","object.avc-w8-latch"],
    ["claim.avc-w8-event","limited_by","condition.avc-w8-refill"],
    ["claim.avc-w8-refill","depends_on","claim.avc-w8-source"],
    ["claim.avc-w8-refill","depends_on","object.avc-w8-latch"],
    ["claim.avc-w8-refill","depends_on","object.avc-w8-worker"],
    ["claim.avc-w8-refill","depends_on","object.avc-w8-active"],
    ["claim.avc-w8-refill","depends_on","object.avc-w8-publish"],
    ["claim.avc-w8-refill","limited_by","condition.avc-w8-refill"],
    ["claim.avc-w8-refill","supports","question.avc-w8-refill"],
    ["claim.avc-w8-disposal","depends_on","claim.avc-w8-owner"],
    ["claim.avc-w8-disposal","depends_on","object.avc-w8-clear"],
    ["claim.avc-w8-disposal","limited_by","condition.avc-w8-refill"],
    ["claim.avc-w8-disposal","supports","question.avc-w8-refill"],
    ["question.avc-w8-bit10","depends_on","claim.avc-w8-preack"],
    ["question.avc-w8-lifetime","depends_on","claim.avc-w8-held"],
    ["question.avc-w8-lifetime","depends_on","claim.avc-w8-last-owner"],
    ["question.avc-w8-lifetime","depends_on","question.avc-w8-admission"],
    ["question.avc-w8-lifetime","depends_on","question.avc-w8-second-clip"],
    ["question.avc-w8-bit10","depends_on","claim.avc-w8-refill"],
    ["question.avc-w8-bit10","depends_on","claim.avc-w8-event"],
    ["question.avc-w8-bit10","limited_by","condition.avc-w8-refill"],
    ["question.avc-w8-lifetime","depends_on","claim.avc-w8-disposal"],
    ["question.avc-w8-lifetime","limited_by","condition.avc-w8-refill"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-w8-lifetime",
  "label": "W8 frame lifetime: capture graph barrier, conditional last-owner return and repeat START refusal",
  "anchor": "avc-w8-lifetime",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_w8_lifetime.py","scripts/avc_w8_graph.py","scripts/avc_w8_lifetime.py","scripts/avc_w8_restart.py","scripts/check_w8_refill.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/check_avc_w8.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/check_avc_producer.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Same Full HD replay as refill. Extend node 2, native graph mail and upper START after file close. Earlier entry, owner masks, property messages and extra acquisitions are separate controls.",
  "limits": "Partial capture headers, no complete admission, no live terminal or second OPEN. Synthetic scene, conditional MIPU thresholds. No long-run pool bound or camera inference.",
  "nodes": [
    {"id":"object.avc-w8-notice","label":"Post-submit 041B0080 call","space":"runtime-code","addresses":{"C1.62":"0x1026B106","C1.70":"0x1026B242"}},
    {"id":"object.avc-w8-barrier","label":"First incomplete graph lane BNE","space":"runtime-code","addresses":{"C1.62":"0x10245332","C1.70":"0x1024546E"}},
    {"id":"object.avc-w8-terminal","label":"Graph terminal sends 041B0040","space":"runtime-code","addresses":{"C1.62":"0x103D2622","C1.70":"0x103D3452"}},
    {"id":"object.avc-w8-mask","label":"Clear capture owner bits at frame+0C","space":"runtime-code","addresses":{"C1.62":"0x10326262","C1.70":"0x10326BD6"}},
    {"id":"object.avc-w8-start-check","label":"Upper START checks snapshot+18C","space":"runtime-code","addresses":{"C1.62":"0x10458F8A","C1.70":"0x10459E5E"}},
    {"id":"object.avc-w8-property","label":"Property 1B0C stores snapshot byte","space":"runtime-code","addresses":{"C1.62":"0x1045A358","C1.70":"0x1045B22C"}},
    {"id":"claim.avc-w8-held","label":"120 submit notices do not return capture ownership. Lane 0 finds lane 1 unfinished. One graph waits and 119 packets queue through STOP; no terminal callback or W8 free.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-last-owner","label":"Only in the separate graph terminal test: 041B0040 clears bit 1. Mask 2 releases record then object, mask 3 retains them.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-restart","label":"Repeat upper START on the same guest refuses a zero snapshot+18C before OPEN with or without prior dispatch. Four separate acquisitions reach 124 objects, not a second clip.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-preack","label":"Bank and cursor at guest IRQ read distinguish conditional 1400 after entry 3 vs 4. Both yield the same 29 refills and A to B MOV. Replayed status with no new bytes fails freshness.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"condition.avc-w8-lifetime","label":"Node-2 schedule omits earlier capture owners and other lanes. No group +40/+44 SET. Separate mask and property tests do not supply the missing inputs in the movie. Thresholds are model choices."},
    {"id":"question.avc-w8-admission","label":"Who admits the frame and signals handler+40/+44? See claim.avc-w8-wake and claim.avc-w8-return. Can a productive graph also return?","anchor":"avc-w8-admission","evidence":["unverified"],"hypothesis":"open"},
    {"id":"question.avc-w8-second-clip","label":"Can the 1B0C reports reach the next upper START on the movie guest, and what is the balance across two complete clips? See claim.avc-w8-setting.","anchor":"avc-w8-admission","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-w8-held","depends_on","claim.avc-w8-refill"],
    ["claim.avc-w8-held","depends_on","object.avc-w8-notice"],
    ["claim.avc-w8-held","depends_on","object.avc-w8-barrier"],
    ["claim.avc-w8-held","limited_by","condition.avc-w8-lifetime"],
    ["claim.avc-w8-last-owner","depends_on","object.avc-w8-terminal"],
    ["claim.avc-w8-last-owner","depends_on","object.avc-w8-mask"],
    ["claim.avc-w8-last-owner","depends_on","claim.avc-w8-disposal"],
    ["claim.avc-w8-last-owner","limited_by","condition.avc-w8-lifetime"],
    ["claim.avc-w8-restart","depends_on","object.avc-w8-start-check"],
    ["claim.avc-w8-restart","depends_on","object.avc-w8-property"],
    ["claim.avc-w8-restart","limited_by","condition.avc-w8-lifetime"],
    ["claim.avc-w8-preack","depends_on","claim.avc-w8-event"],
    ["claim.avc-w8-preack","depends_on","claim.avc-w8-refill"],
    ["claim.avc-w8-preack","limited_by","condition.avc-w8-lifetime"],
    ["question.avc-w8-admission","depends_on","claim.avc-w8-held"],
    ["question.avc-w8-admission","depends_on","claim.avc-w8-last-owner"],
    ["question.avc-w8-admission","limited_by","condition.avc-w8-lifetime"],
    ["question.avc-w8-second-clip","depends_on","claim.avc-w8-restart"],
    ["question.avc-w8-second-clip","limited_by","condition.avc-w8-lifetime"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-w8-admission",
  "label": "Mode-6 capture admission, paired readiness, terminal vs image processing, and separate property origin",
  "anchor": "avc-w8-admission",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_w8_admission.py","scripts/avc_w8_admit.py","scripts/avc_w8_wake.py","scripts/avc_w8_metadata.py","scripts/avc_w8_property.py","scripts/trace_card_controller.py","scripts/trace_resource50.py","scripts/avc_w8_graph.py","scripts/avc_w8_lifetime.py","scripts/avc_w8_restart.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "First factory guest with stock scheduler and ten mailboxes. Hold/resume the sender with identical queues. Cold, initialized and published metadata. Separate report windows 7 vs F.",
  "limits": "Incoming work, metadata queue and RAW list growth not joined to the movie. No W8 reuse, second clip, device bit-10 or camera claim.",
  "nodes": [
    {"id":"object.avc-w8-factory","label":"Mode 6 factory graph call","space":"runtime-code","addresses":{"C1.62":"0x10321372","C1.70":"0x10321CE6"}},
    {"id":"object.avc-w8-pending","label":"041A0001 state-3 detour BNE, not the supplier","space":"runtime-code","addresses":{"C1.62":"0x103234FE","C1.70":"0x10323E72"}},
    {"id":"object.avc-w8-post","label":"041A0009 sender before the first event BL","space":"runtime-code","addresses":{"C1.62":"0x103D2ADE","C1.70":"0x103D390E"}},
    {"id":"object.avc-w8-bypass","label":"Store 1 to argument+4 after the index test","space":"runtime-code","addresses":{"C1.62":"0x10267A74","C1.70":"0x10267BB0"}},
    {"id":"object.avc-w8-pair","label":"Metadata pair publication","space":"runtime-code","addresses":{"C1.62":"0x10273EAE","C1.70":"0x10273FEA"}},
    {"id":"object.avc-w8-earlier","label":"041A0006 sends frame pointer by reference","space":"runtime-code","addresses":{"C1.62":"0x1022EFDA","C1.70":"0x1022F09A"}},
    {"id":"object.avc-w8-raw-count","label":"Compare count from frame+12C with 4","space":"runtime-code","addresses":{"C1.62":"0x10268D1E","C1.70":"0x10268E5A"}},
    {"id":"object.avc-w8-publisher","label":"Positive 1B0C call","space":"runtime-code","addresses":{"C1.62":"0x1026CFC2","C1.70":"0x1026D0FE"}},
    {"id":"claim.avc-w8-admit","label":"Original factory requests masks 1,2,4. The controller admits its graph. Withhold the transition to state 8: pending frame with masks 1,4 only; no graph.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-supply","label":"With only a pending frame, 04200001 produces 041A0001. State +7=3 rejects the direct branch. The later RAW experiment continues the detour and tests a ready frame.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-wake","label":"Given a ready frame and supplied work, the supplier selects that frame and sends 041A0009. Hold the first BL: both waits remain. Resume: +40 then +44 wake with mask 2, the scheduler queues column 1.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-return","label":"Without published metadata eight packets bypass processing. The terminal runs without manual entry, clears membership and sends 041B0040. Owner 7 becomes 5; no release or submit.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-pair","label":"In the callback-tail control both records become ready. Only the longer window posts +24 via 041A0006. The guest then reads count 1, below 4; the high-bit poll also misses.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-setting","label":"Isolated reports 1,8,2,4 yield mask F, 1B0C=1 and a snapshot store after two task turns. Omitting 4 leaves readiness zero despite the same pending bit.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"condition.avc-w8-window","label":"Test RAM, startup, work and list windows, serialized task turns. Metadata tail starts after the list check. Isolated property guest. Not the node-2 movie or a physical capture."},
    {"id":"question.avc-w8-record","label":"Who supplies work, admits the same frame to the 041A000A path and fills the frame+12C list through count 4 or an observed alternative before W8 assignment?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-w8-admit","depends_on","object.avc-w8-factory"],
    ["claim.avc-w8-admit","limited_by","condition.avc-w8-window"],
    ["claim.avc-w8-supply","depends_on","object.avc-w8-pending"],
    ["claim.avc-w8-supply","limited_by","condition.avc-w8-window"],
    ["claim.avc-w8-wake","depends_on","object.avc-w8-post"],
    ["claim.avc-w8-wake","depends_on","claim.avc-w8-admit"],
    ["claim.avc-w8-wake","limited_by","condition.avc-w8-window"],
    ["claim.avc-w8-return","depends_on","object.avc-w8-bypass"],
    ["claim.avc-w8-return","depends_on","claim.avc-w8-wake"],
    ["claim.avc-w8-return","depends_on","claim.avc-w8-last-owner"],
    ["claim.avc-w8-return","limited_by","condition.avc-w8-window"],
    ["claim.avc-w8-pair","depends_on","object.avc-w8-pair"],
    ["claim.avc-w8-pair","depends_on","object.avc-w8-earlier"],
    ["claim.avc-w8-pair","depends_on","object.avc-w8-raw-count"],
    ["claim.avc-w8-pair","depends_on","claim.avc-w8-wake"],
    ["claim.avc-w8-pair","limited_by","condition.avc-w8-window"],
    ["claim.avc-w8-setting","depends_on","object.avc-w8-publisher"],
    ["claim.avc-w8-setting","depends_on","claim.avc-w8-restart"],
    ["claim.avc-w8-setting","limited_by","condition.avc-w8-window"],
    ["claim.avc-w8-admit","supports","question.avc-w8-admission"],
    ["claim.avc-w8-wake","supports","question.avc-w8-admission"],
    ["claim.avc-w8-return","supports","question.avc-w8-admission"],
    ["claim.avc-w8-setting","supports","question.avc-w8-second-clip"],
    ["question.avc-w8-record","depends_on","claim.avc-w8-supply"],
    ["question.avc-w8-record","depends_on","claim.avc-w8-pair"],
    ["question.avc-w8-record","depends_on","claim.avc-w8-return"],
    ["question.avc-w8-record","limited_by","condition.avc-w8-window"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-w8-raw",
  "label": "Capture tick, native metadata publication, shared RAW list and empty companion guard",
  "anchor": "avc-w8-raw",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_w8_raw.py","scripts/avc_w8_raw.py","scripts/avc_w8_holder.py","scripts/check_surface_producer.py","scripts/compare_hdmi_card.py","scripts/check_w8_admission.py","scripts/avc_w8_admit.py","scripts/avc_w8_wake.py","scripts/avc_w8_metadata.py","scripts/avc_w8_property.py","scripts/trace_card_controller.py","scripts/trace_resource50.py","scripts/avc_w8_graph.py","scripts/avc_w8_lifetime.py","scripts/avc_w8_restart.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "One mode-6 guest per schedule. Original factory, 04200001 and task receivers. Delay publication, omit F2, change command, drain the alternate task, delay F4 or exhaust the retry loop. Compare first controller turns at 3/4/6/7.",
  "limits": "Selected boot and command prefixes, scheduler order and storage supplied. No supplier-route origin, pixel transfers, W8, joined movie, second clip or physical 0x400 evidence.",
  "nodes": [
    {"id":"object.avc-w8-ready-turn","label":"Factory drains pending before admitting the next frame","space":"runtime-code","addresses":{"C1.62":"0x10233406","C1.70":"0x102334C6"}},
    {"id":"object.avc-w8-tick-send","label":"Source BLX 041A0009 with selected F1","space":"runtime-code","addresses":{"C1.62":"0x1022E092","C1.70":"0x1022E156"}},
    {"id":"object.avc-w8-side-turn","label":"Enqueue separate state-3 callback","space":"runtime-code","addresses":{"C1.62":"0x103158D8","C1.70":"0x1031624C"}},
    {"id":"object.avc-w8-record-slot","label":"Publish F1 at callbacks+1F4","space":"runtime-code","addresses":{"C1.62":"0x10237AB0","C1.70":"0x10237B70"}},
    {"id":"object.avc-w8-membership","label":"041A000A search result for node+8=F1","space":"runtime-code","addresses":{"C1.62":"0x1022F2E4","C1.70":"0x1022F3A4"}},
    {"id":"object.avc-w8-raw-store","label":"Factory stores rotated RAW descriptor to frame+68","space":"runtime-code","addresses":{"C1.62":"0x1023B9C0","C1.70":"0x1023BA80"}},
    {"id":"object.avc-w8-raw-retry","label":"BLT after count below four and high-bit poll miss","space":"runtime-code","addresses":{"C1.62":"0x10268D3C","C1.70":"0x10268E78"}},
    {"id":"object.avc-w8-raw-notify","label":"041B0080(argument) on handler+54, before any submit","space":"runtime-code","addresses":{"C1.62":"0x10268D4A","C1.70":"0x10268E86"}},
    {"id":"object.avc-w8-align","label":"Reverse scan and alignment of shared RAW references","space":"runtime-code","addresses":{"C1.62":"0x102CE1C0","C1.70":"0x102CE574"}},
    {"id":"object.avc-w8-table","label":"42193081 callback wakes the mask-4 waiter only","space":"runtime-code","addresses":{"C1.62":"0x102650E4","C1.70":"0x10265220"}},
    {"id":"object.avc-w8-raw-guard","label":"CBNZ on empty companion pool pending list","space":"runtime-code","addresses":{"C1.62":"0x10264F0E","C1.70":"0x1026504A"}},
    {"id":"object.avc-w8-alloc-gate","label":"Read argument+74 before +AC and W8 assignment","space":"runtime-code","addresses":{"C1.62":"0x103CDA4E","C1.70":"0x103CE87E"}},
    {"id":"object.avc-w8-display-hold","label":"Publish route-0 display descriptor to +714","space":"runtime-code","addresses":{"C1.62":"0x103E375C","C1.70":"0x103E458C"}},
    {"id":"claim.avc-w8-source-turn","label":"F2 makes F1 ready. A single capture tick selects F1 and sends 041A0009 before the state-3 detour. Without F2 both tasks remain parked.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-supplier-required","label":"A supplied work object is necessary for the first wake. Counterexample: source selects F1 with an empty supplier queue and no participants.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-metadata-turn","label":"Command 1 publishes F1; 0 wakes both tasks but omits the metadata slot. The original 041A000A verifies membership and posts +24 before writing the two flags.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-raw-turn","label":"Factory turns append four rotating descriptors. Withhold F4: 3 twice. Admit F4: 4. Withhold for 1000 delays: same 041B0080(argument), not AVC submit.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-alignment","label":"First controller turn at 3, 4 or 6 returns shift -1. At 7, shift 3 retains D A B C; +70 still holds seven references. A table callback wakes only the controller.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-companion","label":"RAW control without the +AC constructor: all seven argument+74 checks skip allocation. With four aligned RAW entries the subscriber list is empty; builder returns 0. No W8 or AVC submit.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-display-hold","label":"Separate display guest: rotating +714 to +718 on an empty turn does not imply a new callback. Display packet identity is not capture-frame identity.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"condition.avc-w8-raw","label":"Factory cadence, command prefixes, zero backing, scheduled task turns. Deferred state-3 worker in main. Display guest and MOV separate. No RAW bytes, camera timing, exposure or hardware 0x400."},
    {"id":"question.avc-w8-companion","label":"Which stock transition admits argument+74=0 frames and fills the +AC pending list before the builder? Track frame ownership through W8 assignment and real submit.","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-w8-source-turn","depends_on","object.avc-w8-ready-turn"],
    ["claim.avc-w8-source-turn","depends_on","object.avc-w8-tick-send"],
    ["claim.avc-w8-source-turn","depends_on","object.avc-w8-side-turn"],
    ["claim.avc-w8-source-turn","depends_on","claim.avc-w8-admit"],
    ["claim.avc-w8-source-turn","depends_on","claim.avc-w8-supply"],
    ["claim.avc-w8-source-turn","limited_by","condition.avc-w8-raw"],
    ["claim.avc-w8-supplier-required","depends_on","claim.avc-w8-source-turn"],
    ["claim.avc-w8-supplier-required","limited_by","condition.avc-w8-raw"],
    ["claim.avc-w8-metadata-turn","depends_on","object.avc-w8-record-slot"],
    ["claim.avc-w8-metadata-turn","depends_on","object.avc-w8-membership"],
    ["claim.avc-w8-metadata-turn","depends_on","claim.avc-w8-source-turn"],
    ["claim.avc-w8-metadata-turn","depends_on","claim.avc-w8-pair"],
    ["claim.avc-w8-metadata-turn","limited_by","condition.avc-w8-raw"],
    ["claim.avc-w8-raw-turn","depends_on","object.avc-w8-raw-store"],
    ["claim.avc-w8-raw-turn","depends_on","object.avc-w8-raw-retry"],
    ["claim.avc-w8-raw-turn","depends_on","object.avc-w8-raw-notify"],
    ["claim.avc-w8-raw-turn","depends_on","claim.avc-w8-metadata-turn"],
    ["claim.avc-w8-raw-turn","limited_by","condition.avc-w8-raw"],
    ["claim.avc-w8-alignment","depends_on","object.avc-w8-align"],
    ["claim.avc-w8-alignment","depends_on","object.avc-w8-table"],
    ["claim.avc-w8-alignment","depends_on","claim.avc-w8-raw-turn"],
    ["claim.avc-w8-alignment","limited_by","condition.avc-w8-raw"],
    ["claim.avc-w8-companion","depends_on","object.avc-w8-raw-guard"],
    ["claim.avc-w8-companion","depends_on","object.avc-w8-alloc-gate"],
    ["claim.avc-w8-companion","depends_on","claim.avc-w8-alignment"],
    ["claim.avc-w8-companion","limited_by","condition.avc-w8-raw"],
    ["claim.avc-w8-display-hold","depends_on","object.avc-w8-display-hold"],
    ["claim.avc-w8-display-hold","limited_by","condition.avc-w8-raw"],
    ["claim.avc-w8-source-turn","supports","question.avc-w8-record"],
    ["claim.avc-w8-metadata-turn","supports","question.avc-w8-record"],
    ["claim.avc-w8-raw-turn","supports","question.avc-w8-record"],
    ["claim.avc-w8-alignment","supports","question.avc-w8-record"],
    ["question.avc-w8-companion","depends_on","claim.avc-w8-source-turn"],
    ["question.avc-w8-companion","depends_on","claim.avc-w8-metadata-turn"],
    ["question.avc-w8-companion","depends_on","claim.avc-w8-raw-turn"],
    ["question.avc-w8-companion","depends_on","claim.avc-w8-alignment"],
    ["question.avc-w8-companion","depends_on","claim.avc-w8-companion"],
    ["question.avc-w8-companion","limited_by","condition.avc-w8-raw"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-w8-companion",
  "label": "Mode-6 companion publication, route threshold and repeated W8 assignment through the first port command",
  "anchor": "avc-w8-companion",
  "runs": {
    "C1.62": {"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},
    "C1.70": {"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}
  },
  "scripts": ["scripts/check_w8_raw.py","scripts/avc_w8_prepared.py","scripts/avc_w8_companion.py","scripts/avc_w8_raw.py","scripts/avc_w8_holder.py","scripts/check_surface_producer.py","scripts/compare_hdmi_card.py","scripts/check_w8_admission.py","scripts/avc_w8_admit.py","scripts/avc_w8_wake.py","scripts/avc_w8_metadata.py","scripts/avc_w8_property.py","scripts/trace_card_controller.py","scripts/trace_resource50.py","scripts/avc_w8_graph.py","scripts/avc_w8_lifetime.py","scripts/avc_w8_restart.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Stock resource selector, factory F1–18, controller and receiver turns. Compare omit, profile2, delay/resume, isolated count 3 and deferred controller at F13.",
  "limits": "Assignment is not new data or retirement. Bounded boot, no device program or channel reply. No new MOV, second clip, physical bit 10 or camera claim.",
  "nodes": [
    {"id":"object.avc-w8-ac-pool","label":"Companion pool, not RAW, its mirror, W8 or the card pool","space":"runtime-ram","addresses":{"C1.62":"0xC235BC30","C1.70":"0xC235E870"}},
    {"id":"object.avc-w8-ac-ctor","label":"Constructor caller loading the companion pool, one subscriber, eight cached list nodes","space":"runtime-code","addresses":{"C1.62":"0x10263EA4","C1.70":"0x10263FE0"}},
    {"id":"object.avc-w8-ac-prepare","label":"Type 8 prepares four companion rows for F1","space":"runtime-code","addresses":{"C1.62":"0x1026527A","C1.70":"0x102653B6"}},
    {"id":"object.avc-w8-ac-publish","label":"Subscriber append BL paused on the fourth row","space":"runtime-code","addresses":{"C1.62":"0x102CE070","C1.70":"0x102CE424"}},
    {"id":"object.avc-w8-ac-count","label":"Nonempty subscriber count versus four required rows","space":"runtime-code","addresses":{"C1.62":"0x10264F18","C1.70":"0x10265054"}},
    {"id":"object.avc-w8-ac-consume","label":"Pop subscriber reference and copy a descriptor to the MIPU request","space":"runtime-code","addresses":{"C1.62":"0x102CE16E","C1.70":"0x102CE522"}},
    {"id":"object.avc-w8-ac-profile","label":"Family 1, CFG+2795=0, +4D5=1: resource selector returns 4","space":"runtime-code","addresses":{"C1.62":"0x10314E28","C1.70":"0x1031579C"}},
    {"id":"object.avc-w8-ac-aux","label":"Profile 2 boundary: output 0 enabled with null request+34C","space":"runtime-code","addresses":{"C1.62":"0x102BF8EA","C1.70":"0x102BFC9E"}},
    {"id":"object.avc-w8-ac-limit","label":"Mode-6 compare: positive controller+4C at or below current ID","space":"runtime-code","addresses":{"C1.62":"0x103D2976","C1.70":"0x103D37A6"}},
    {"id":"object.avc-w8-ac-grant","label":"Clear the route byte of F12 after threshold comparison","space":"runtime-code","addresses":{"C1.62":"0x103D29AA","C1.70":"0x103D37DA"}},
    {"id":"object.avc-w8-ac-state","label":"Controller enters state 2 after job and MIPU start callbacks","space":"runtime-code","addresses":{"C1.62":"0x103CDA38","C1.70":"0x103CE868"}},
    {"id":"object.avc-w8-ac-store","label":"Store R0 into this frame+AC","space":"runtime-code","addresses":{"C1.62":"0x102643E8","C1.70":"0x10264524"}},
    {"id":"object.avc-w8-ac-w8","label":"Store dynamic W8 descriptor into this frame+94","space":"runtime-code","addresses":{"C1.62":"0x10264412","C1.70":"0x1026454E"}},
    {"id":"object.avc-w8-ac-port","label":"F12 lane 1 command entry","space":"runtime-code","addresses":{"C1.62":"0x10243832","C1.70":"0x1024396E"}},
    {"id":"object.avc-w8-ac-doorbell","label":"Write 1 to 24061108 before waiting for reply","space":"runtime-code","addresses":{"C1.62":"0x10387B5E","C1.70":"0x10388872"}},
    {"id":"object.avc-w8-ac-reply","label":"Registered channel callback, low-byte-zero arm (static only)","space":"runtime-code","addresses":{"C1.62":"0x10243640","C1.70":"0x1024377C"}},
    {"id":"claim.avc-w8-ac-publish","label":"Type 8 stages four rows before assignment. With the omitted constructor restored, +90 receives all four. Withhold the fourth: only three are visible. Resume: the same request takes four and succeeds.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-ac-free","label":"Four rotating pointers constitute an exclusive free list or guarantee four published entries. With no subscriber +50 holds all four and +90 none.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-ac-profile","label":"The original selector yields 4 for the supplied mode-6 preset. The profile-2 control lacks output 0 even after the companion count succeeds.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-ac-route","label":"F12 clears +74 at threshold 12 and receives +AC and W8. F13 only receives them after the pending controller turn enters state 2.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-ac-repeat","label":"F12–18 take A,B,C,D,A,B,C with three live aliases. Seven W8 descriptors reference two surface pairs. No assigned object has reached final use.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-ac-wait","label":"F1–11 finish with owner 1. F12 issues a channel 0x154 command and blocks on mask 1. No image completion or AVC submit.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"condition.avc-w8-ac","label":"Bounded boot and device registration, supplied storage and cadence. Separate three-row builder and disposal probes. No channel response, pixel transfer or joined STOP."},
    {"id":"question.avc-w8-port","label":"Which channel 0x154 response after 0x24061108 invokes the registered callback for F12, wakes lane 1 and permits the first assigned graph to reach its actual consumers?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-w8-ac-publish","depends_on","claim.avc-w8-alignment"],
    ["claim.avc-w8-ac-publish","depends_on","claim.avc-w8-companion"],
    ["claim.avc-w8-ac-publish","depends_on","object.avc-w8-ac-pool"],
    ["claim.avc-w8-ac-publish","depends_on","object.avc-w8-ac-ctor"],
    ["claim.avc-w8-ac-publish","depends_on","object.avc-w8-ac-prepare"],
    ["claim.avc-w8-ac-publish","depends_on","object.avc-w8-ac-publish"],
    ["claim.avc-w8-ac-publish","depends_on","object.avc-w8-ac-count"],
    ["claim.avc-w8-ac-publish","depends_on","object.avc-w8-ac-consume"],
    ["claim.avc-w8-ac-publish","limited_by","condition.avc-w8-ac"],
    ["claim.avc-w8-ac-publish","supports","question.avc-w8-companion"],
    ["claim.avc-w8-ac-free","depends_on","claim.avc-w8-ac-publish"],
    ["claim.avc-w8-ac-free","limited_by","condition.avc-w8-ac"],
    ["claim.avc-w8-ac-profile","depends_on","claim.avc-w8-ac-publish"],
    ["claim.avc-w8-ac-profile","depends_on","object.avc-w8-ac-profile"],
    ["claim.avc-w8-ac-profile","depends_on","object.avc-w8-ac-aux"],
    ["claim.avc-w8-ac-profile","limited_by","condition.avc-w8-ac"],
    ["claim.avc-w8-ac-profile","supports","question.avc-w8-companion"],
    ["claim.avc-w8-ac-route","depends_on","claim.avc-w8-ac-profile"],
    ["claim.avc-w8-ac-route","depends_on","object.avc-w8-ac-limit"],
    ["claim.avc-w8-ac-route","depends_on","object.avc-w8-ac-grant"],
    ["claim.avc-w8-ac-route","depends_on","object.avc-w8-ac-state"],
    ["claim.avc-w8-ac-route","depends_on","object.avc-w8-ac-store"],
    ["claim.avc-w8-ac-route","depends_on","object.avc-w8-ac-w8"],
    ["claim.avc-w8-ac-route","limited_by","condition.avc-w8-ac"],
    ["claim.avc-w8-ac-route","supports","question.avc-w8-companion"],
    ["claim.avc-w8-ac-repeat","depends_on","claim.avc-w8-ac-route"],
    ["claim.avc-w8-ac-repeat","depends_on","object.avc-w8-ac-pool"],
    ["claim.avc-w8-ac-repeat","limited_by","condition.avc-w8-ac"],
    ["claim.avc-w8-ac-repeat","supports","question.avc-w8-companion"],
    ["claim.avc-w8-ac-wait","depends_on","claim.avc-w8-ac-route"],
    ["claim.avc-w8-ac-wait","depends_on","claim.avc-w8-ac-repeat"],
    ["claim.avc-w8-ac-wait","depends_on","object.avc-w8-ac-port"],
    ["claim.avc-w8-ac-wait","depends_on","object.avc-w8-ac-doorbell"],
    ["claim.avc-w8-ac-wait","limited_by","condition.avc-w8-ac"],
    ["claim.avc-w8-ac-wait","supports","question.avc-w8-companion"],
    ["question.avc-w8-port","depends_on","claim.avc-w8-ac-publish"],
    ["question.avc-w8-port","depends_on","claim.avc-w8-ac-profile"],
    ["question.avc-w8-port","depends_on","claim.avc-w8-ac-route"],
    ["question.avc-w8-port","depends_on","claim.avc-w8-ac-repeat"],
    ["question.avc-w8-port","depends_on","claim.avc-w8-ac-wait"],
    ["question.avc-w8-port","depends_on","object.avc-w8-ac-reply"],
    ["question.avc-w8-port","limited_by","condition.avc-w8-ac"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-w8-port",
  "label": "F12 IPCU transport, stale reply across frames and the lane 3 timeout",
  "anchor": "avc-w8-port",
  "runs": {
    "C1.62": {
      "module": "eg1850_mas_0162a",
      "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b",
      "status": "PASS"
    },
    "C1.70": {
      "module": "eg1850_mas_01700",
      "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4",
      "status": "PASS"
    }
  },
  "scripts": ["scripts/check_w8_port.py","scripts/avc_w8_port.py","scripts/avc_w8_payload.py","scripts/avc_w8_irq.py","scripts/w8_ipcu_model.py","scripts/trace_resource50.py","scripts/check_w8_raw.py","scripts/avc_w8_prepared.py","scripts/avc_w8_companion.py","scripts/avc_w8_raw.py","scripts/avc_w8_holder.py","scripts/check_surface_producer.py","scripts/compare_hdmi_card.py","scripts/check_w8_admission.py","scripts/avc_w8_admit.py","scripts/avc_w8_wake.py","scripts/avc_w8_metadata.py","scripts/avc_w8_property.py","scripts/trace_card_controller.py","scripts/avc_w8_graph.py","scripts/avc_w8_lifetime.py","scripts/avc_w8_restart.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Ten fresh mode-6 guests per EG master. Compare silent, two table marks, full, early, listener bind, ACK cut and three delayed IRQ schedules.",
  "limits": "QEMU signalling only. Timeout disposal is not final use, image processing or a path into the separate movie guest.",
  "nodes": [
    {"id":"condition.avc-w8-port","label":"Pinned IPCU signalling, scheduled interrupts and kernel time, host arenas, mapped zero table. No Core B job, image IRQ or linked movie."},
    {"id":"object.avc-w8-port-send","label":"Mailbox 0 SEND store PC","space":"runtime-code","addresses":{"C1.62":"0x10387B5E","C1.70":"0x10388872"}},
    {"id":"object.avc-w8-port-mmio","label":"IPCU unit 1, mailbox 0 SEND register","space":"mmio","addresses":{"C1.62":"0x24061108","C1.70":"0x24061108"}},
    {"id":"object.avc-w8-port-pack","label":"First full pack into the static envelope","space":"runtime-code","addresses":{"C1.62":"0x102B7E46","C1.70":"0x102B81FA"}},
    {"id":"object.avc-w8-port-table","label":"Resource 50 table address calculation","space":"runtime-code","addresses":{"C1.62":"0x102FF96C","C1.70":"0x103001A4"}},
    {"id":"object.avc-w8-port-sender","label":"Two DATA words, transport call then timed wait","space":"runtime-code","addresses":{"C1.62":"0x10244618","C1.70":"0x10244754"}},
    {"id":"object.avc-w8-port-irq","label":"ARM IRQ entry before dispatch","space":"runtime-code","addresses":{"C1.62":"0x10103674","C1.70":"0x101036A8"}},
    {"id":"object.avc-w8-port-notify","label":"Nine-word reply listener","space":"runtime-code","addresses":{"C1.62":"0x10244588","C1.70":"0x102446C4"}},
    {"id":"object.avc-w8-port-status","label":"Nikon checks status at request+8","space":"runtime-code","addresses":{"C1.62":"0x102B80E0","C1.70":"0x102B8494"}},
    {"id":"object.avc-w8-port-wait","label":"Lane 3 wait with initial output 81000000","space":"runtime-code","addresses":{"C1.62":"0x10269372","C1.70":"0x102694AE"}},
    {"id":"object.avc-w8-port-candidate","label":"Static 42193081 listener; registered but not called in bind","space":"runtime-code","addresses":{"C1.62":"0x10263BCC","C1.70":"0x10263D08"}},
    {"id":"object.avc-w8-port-clear","label":"F12 mode 6 clears its +AC reference","space":"runtime-code","addresses":{"C1.62":"0x10266E76","C1.70":"0x10266FB2"}},
    {"id":"claim.avc-w8-port-publish","label":"F12 packs a shared request. Signed resource-50 marks change two referenced words but neither the inline hash nor the two mailbox data words.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-port-delivery","label":"On the conditional peer E3 wakes the transport wait; E4 separately delivers nine words and wakes the same TCB on a different group. The sender writes status and the builder checks it.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-port-ack","label":"The ACK alone delivers the reply and finishes the timed wait.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-port-late","label":"Delay the first reply past timeout. Its dispatch before or just after F13 SEND satisfies F13 without dispatching the new reply. Withhold dispatch and F13 waits.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-port-skip","label":"Lane 3 expires. The unchanged signed pattern sets skip, the terminal clears F12 +AC and W8, owner 3 to 1. F16 still holds A. Neither W8 heap request matches an arena.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-port-bind","label":"Extending registration installs the second image listener, but it is never called. Its initial counter remains one. No image, single-row consumption or AVC submit.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-w8-lane3","label":"Which live job delivers qualifying 42193081 reports past the initial count and sets 01000000 before F12 lane 3 expires? Does that path read the shared backing?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-w8-port-publish","depends_on","claim.avc-w8-ac-wait"],
    ["claim.avc-w8-port-publish","depends_on","claim.resource50-fill-command"],
    ["claim.avc-w8-port-publish","depends_on","object.avc-w8-port-send"],
    ["claim.avc-w8-port-publish","depends_on","object.avc-w8-port-mmio"],
    ["claim.avc-w8-port-publish","depends_on","object.avc-w8-port-pack"],
    ["claim.avc-w8-port-publish","depends_on","object.avc-w8-port-table"],
    ["claim.avc-w8-port-publish","depends_on","object.avc-w8-port-sender"],
    ["claim.avc-w8-port-publish","limited_by","condition.avc-w8-port"],
    ["claim.avc-w8-port-delivery","depends_on","claim.avc-w8-port-publish"],
    ["claim.avc-w8-port-delivery","depends_on","object.avc-w8-port-irq"],
    ["claim.avc-w8-port-delivery","depends_on","object.avc-w8-port-notify"],
    ["claim.avc-w8-port-delivery","depends_on","object.avc-w8-port-status"],
    ["claim.avc-w8-port-delivery","limited_by","condition.avc-w8-port"],
    ["claim.avc-w8-port-delivery","supports","question.avc-w8-port"],
    ["claim.avc-w8-port-ack","depends_on","claim.avc-w8-port-delivery"],
    ["claim.avc-w8-port-ack","limited_by","condition.avc-w8-port"],
    ["claim.avc-w8-port-late","depends_on","claim.avc-w8-port-delivery"],
    ["claim.avc-w8-port-late","depends_on","claim.avc-w8-port-ack"],
    ["claim.avc-w8-port-late","limited_by","condition.avc-w8-port"],
    ["claim.avc-w8-port-skip","depends_on","claim.avc-w8-port-delivery"],
    ["claim.avc-w8-port-skip","depends_on","claim.avc-w8-ac-repeat"],
    ["claim.avc-w8-port-skip","depends_on","object.avc-w8-port-wait"],
    ["claim.avc-w8-port-skip","depends_on","object.avc-w8-port-clear"],
    ["claim.avc-w8-port-skip","limited_by","condition.avc-w8-port"],
    ["claim.avc-w8-port-bind","depends_on","claim.avc-w8-port-skip"],
    ["claim.avc-w8-port-bind","depends_on","object.avc-w8-port-candidate"],
    ["claim.avc-w8-port-bind","limited_by","condition.avc-w8-port"],
    ["question.avc-w8-lane3","depends_on","claim.avc-w8-port-bind"],
    ["question.avc-w8-lane3","depends_on","claim.avc-w8-port-late"],
    ["question.avc-w8-lane3","depends_on","object.avc-w8-port-wait"],
    ["question.avc-w8-lane3","depends_on","object.avc-w8-port-candidate"],
    ["question.avc-w8-lane3","limited_by","condition.avc-w8-port"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-w8-lane3",
  "label": "Live IIP reports, F12 lane 3, W8 reads and the node 5.2 AVC gate",
  "anchor": "avc-w8-lane3",
  "runs": {
    "C1.62": {
      "module": "eg1850_mas_0162a",
      "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b",
      "status": "PASS"
    },
    "C1.70": {
      "module": "eg1850_mas_01700",
      "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4",
      "status": "PASS"
    }
  },
  "scripts": ["scripts/check_w8_lane.py","scripts/avc_w8_lane.py","scripts/check_w8_port.py","scripts/avc_w8_port.py","scripts/avc_w8_payload.py","scripts/avc_w8_irq.py","scripts/w8_ipcu_model.py","scripts/trace_resource50.py","scripts/check_w8_raw.py","scripts/avc_w8_prepared.py","scripts/avc_w8_companion.py","scripts/avc_w8_raw.py","scripts/avc_w8_holder.py","scripts/check_surface_producer.py","scripts/compare_hdmi_card.py","scripts/check_w8_admission.py","scripts/avc_w8_admit.py","scripts/avc_w8_wake.py","scripts/avc_w8_metadata.py","scripts/avc_w8_property.py","scripts/trace_card_controller.py","scripts/avc_w8_graph.py","scripts/avc_w8_lifetime.py","scripts/avc_w8_restart.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Nine fresh guests per EG master, same mode 6 profile 4 and IPCU prefix. Scheduled live IIP callbacks, delayed ISR, two MIPU cuts, isolated status control and three old-reply ACK cuts.",
  "limits": "Pinned model and bench timing, not Core B execution or an exposure. W2 unsupported. No connected AVC or evidence of final use.",
  "nodes": [
    {"id":"condition.avc-w8-lane3","label":"Scheduled LV callbacks and ISR entry; synthetic FE scene, MIPU IRQ held, pinned IPCU signal only. No autonomous hardware timing, Core B program or joined movie."},
    {"id":"object.avc-w8-lane3-bind","label":"IIP type-8 descriptor reads the installed callback","space":"runtime-code","addresses":{"C1.62":"0x102BB36C","C1.70":"0x102BB720"}},
    {"id":"object.avc-w8-lane3-count","label":"First frame sets shared image skip count to one","space":"runtime-code","addresses":{"C1.62":"0x10265916","C1.70":"0x10265A52"}},
    {"id":"object.avc-w8-lane3-isr","label":"IIP status and write-one-to-clear ISR","space":"runtime-code","addresses":{"C1.62":"0x103BE7C8","C1.70":"0x103BF564"}},
    {"id":"object.avc-w8-lane3-split","label":"Split translated LV flags between jobs 8 and 9","space":"runtime-code","addresses":{"C1.62":"0x103B67F0","C1.70":"0x103B754C"}},
    {"id":"object.avc-w8-lane3-dispatch","label":"Subscription test and lookup of retained IIP request","space":"runtime-code","addresses":{"C1.62":"0x10389F74","C1.70":"0x1038AC88"}},
    {"id":"object.avc-w8-lane3-report","label":"Branch to the listener selected by the request descriptor","space":"runtime-code","addresses":{"C1.62":"0x102E6720","C1.70":"0x102E6A2C"}},
    {"id":"object.avc-w8-lane3-listener","label":"Bank 8 listener tests report ID, flag bit zero and the shared skip count","space":"runtime-code","addresses":{"C1.62":"0x10263BCC","C1.70":"0x10263D08"}},
    {"id":"object.avc-w8-lane3-return","label":"Lane 3 wait returns to the caller on the same task","space":"runtime-code","addresses":{"C1.62":"0x10269376","C1.70":"0x102694B2"}},
    {"id":"object.avc-w8-lane3-set","label":"Bank 8 listener signals the lane 3 group","space":"runtime-code","addresses":{"C1.62":"0x10263BF8","C1.70":"0x10263D34"}},
    {"id":"object.avc-w8-lane3-gate","label":"Node 5.2 takes the zero arm on frame+30 before AVC submit","space":"runtime-code","addresses":{"C1.62":"0x1026B0B6","C1.70":"0x1026B1F2"}},
    {"id":"claim.avc-w8-lane3-report","label":"START workers park. The live ISR, not the command reply, dispatches flags 0B through the job 8 descriptor to the registered 42193081 listener. Job 9 uses another listener.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-lane3-wake","label":"Two separately serviced LV rows: the first report consumes the shared initial count, the next signals 01000000. F12 receives 63800000 before expiry. Hold the same IRQ and skip wins.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-lane3-pixels","label":"The MIPU model writes the two W8 pairs. IIP reads both and the active W3 card planes match the 1920 by 1080 windows. No observed +AC backing access; W2 hits unsupported unit 28.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-lane3-fresh","label":"A timely lane 3 signal proves fresh W8 pixels for this frame.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-lane3-late","label":"A delayed second IIP IRQ after the F12 terminal can satisfy F13 without another LV callback. Separately, even an ACK-only second IPCU timer preserves acceptance of the old E4 reply.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-lane3-gate","label":"In the session-mode-2 checkpoint with skip clear the terminal retains F12 references under owner 1. Node 5.2 reads zero from frame+30 and bypasses AVC submit. F16 still aliases companion A.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-w8-frame30","label":"Who supplies frame+30 and +34 before node 5.2? See the connected phase-3 replay for the mode-zero answer and the remaining upper START boundary.","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-w8-lane3-report","depends_on","claim.avc-w8-port-bind"],
    ["claim.avc-w8-lane3-report","depends_on","object.avc-w8-lane3-bind"],
    ["claim.avc-w8-lane3-report","depends_on","object.avc-w8-lane3-isr"],
    ["claim.avc-w8-lane3-report","depends_on","object.avc-w8-lane3-split"],
    ["claim.avc-w8-lane3-report","depends_on","object.avc-w8-lane3-dispatch"],
    ["claim.avc-w8-lane3-report","depends_on","object.avc-w8-lane3-report"],
    ["claim.avc-w8-lane3-report","depends_on","object.avc-w8-lane3-listener"],
    ["claim.avc-w8-lane3-report","limited_by","condition.avc-w8-lane3"],
    ["claim.avc-w8-lane3-wake","depends_on","claim.avc-w8-lane3-report"],
    ["claim.avc-w8-lane3-wake","depends_on","object.avc-w8-lane3-count"],
    ["claim.avc-w8-lane3-wake","depends_on","object.avc-w8-lane3-set"],
    ["claim.avc-w8-lane3-wake","depends_on","object.avc-w8-lane3-return"],
    ["claim.avc-w8-lane3-wake","limited_by","condition.avc-w8-lane3"],
    ["claim.avc-w8-lane3-pixels","depends_on","claim.avc-w8-lane3-report"],
    ["claim.avc-w8-lane3-pixels","depends_on","claim.avc-w8-ac-repeat"],
    ["claim.avc-w8-lane3-pixels","limited_by","condition.avc-w8-lane3"],
    ["claim.avc-w8-lane3-fresh","depends_on","claim.avc-w8-lane3-wake"],
    ["claim.avc-w8-lane3-fresh","depends_on","claim.avc-w8-lane3-pixels"],
    ["claim.avc-w8-lane3-fresh","limited_by","condition.avc-w8-lane3"],
    ["claim.avc-w8-lane3-late","depends_on","claim.avc-w8-lane3-wake"],
    ["claim.avc-w8-lane3-late","depends_on","claim.avc-w8-port-late"],
    ["claim.avc-w8-lane3-late","limited_by","condition.avc-w8-lane3"],
    ["claim.avc-w8-lane3-gate","depends_on","claim.avc-w8-lane3-wake"],
    ["claim.avc-w8-lane3-gate","depends_on","claim.avc-w8-lane3-pixels"],
    ["claim.avc-w8-lane3-gate","depends_on","object.avc-w8-lane3-gate"],
    ["claim.avc-w8-lane3-gate","depends_on","claim.avc-w8-port-skip"],
    ["claim.avc-w8-lane3-gate","limited_by","condition.avc-w8-lane3"],
    ["claim.avc-w8-lane3-wake","supports","question.avc-w8-lane3"],
    ["claim.avc-w8-lane3-pixels","supports","question.avc-w8-lane3"],
    ["question.avc-w8-frame30","depends_on","claim.avc-w8-lane3-gate"],
    ["question.avc-w8-frame30","depends_on","claim.avc-w8-lane3-fresh"],
    ["question.avc-w8-frame30","depends_on","claim.avc-w8-lane3-late"],
    ["question.avc-w8-frame30","depends_on","object.avc-w8-lane3-gate"],
    ["question.avc-w8-frame30","limited_by","condition.avc-w8-lane3"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-w8-frame30",
  "label": "Native recording fields and F12 through W3, AVC and END to the movie writer",
  "anchor": "avc-w8-frame30",
  "runs": {
    "C1.62": {
      "module": "eg1850_mas_0162a",
      "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b",
      "status": "PASS"
    },
    "C1.70": {
      "module": "eg1850_mas_01700",
      "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4",
      "status": "PASS"
    }
  },
  "scripts": ["scripts/check_w8_frame.py","scripts/avc_w8_frame.py","scripts/check_w8_lane.py","scripts/avc_w8_lane.py","scripts/check_w8_port.py","scripts/avc_w8_port.py","scripts/avc_w8_payload.py","scripts/avc_w8_irq.py","scripts/w8_ipcu_model.py","scripts/trace_resource50.py","scripts/check_w8_raw.py","scripts/avc_w8_prepared.py","scripts/avc_w8_companion.py","scripts/avc_w8_raw.py","scripts/avc_w8_holder.py","scripts/check_surface_producer.py","scripts/compare_hdmi_card.py","scripts/check_w8_admission.py","scripts/avc_w8_admit.py","scripts/avc_w8_wake.py","scripts/avc_w8_metadata.py","scripts/avc_w8_property.py","scripts/trace_card_controller.py","scripts/avc_w8_graph.py","scripts/avc_w8_lifetime.py","scripts/avc_w8_restart.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Seven independent guests per master. Mode 6, profile 4, mode-zero recording caller, upper START and its self-STOP. Synthetic FE, scheduled devices, separately opened lower movie session.",
  "limits": "No successful upper OPEN, disk write, finalization, physical exposure, Core B program, W2, hardware timing or last use.",
  "nodes": [
    {"id":"condition.avc-w8-frame30","label":"Test scenes and gain, scheduled IRQs, existing IPCU/IIP/AVC adapters and independent lower OPEN. The upper snapshot byte is missing."},
    {"id":"object.avc-w8-rec-request","label":"Stock mode-zero recording request API","space":"runtime-code","addresses":{"C1.62":"0x103252A2","C1.70":"0x10325C16"}},
    {"id":"object.avc-w8-rec-state","label":"Dispatcher D: +12 phase, +13 session mode, +114 arm, +124 counter","space":"runtime-ram","addresses":{"C1.62":"0xC18685F0","C1.70":"0xC1868A70"}},
    {"id":"object.avc-w8-rec-arm","label":"Phase 3 arms recording eligibility","space":"runtime-code","addresses":{"C1.62":"0x1031905E","C1.70":"0x103199D2"}},
    {"id":"object.avc-w8-rec-mark","label":"Store frame+270 after testing (n-1) mod 4","space":"runtime-code","addresses":{"C1.62":"0x10320DB8","C1.70":"0x1032172C"}},
    {"id":"object.avc-w8-rec-fields","label":"Session-gated helper writes frame+30 and +34","space":"runtime-code","addresses":{"C1.62":"0x10320A28","C1.70":"0x1032139C"}},
    {"id":"object.avc-w8-rec-submit","label":"Node 5.2 BL using card descriptor +18","space":"runtime-code","addresses":{"C1.62":"0x1026B0F6","C1.70":"0x1026B232"}},
    {"id":"object.avc-w8-rec-accept","label":"AVC input enqueue returns one","space":"runtime-code","addresses":{"C1.62":"0x10487E3A","C1.70":"0x10488D0A"}},
    {"id":"object.avc-w8-rec-callback","label":"Native AVC result callback","space":"runtime-code","addresses":{"C1.62":"0x104A3D74","C1.70":"0x104A4C44"}},
    {"id":"object.avc-w8-rec-tail","label":"END sends 420C0003 after six results","space":"runtime-code","addresses":{"C1.62":"0x104A42A8","C1.70":"0x104A5178"}},
    {"id":"object.avc-w8-rec-sample","label":"Container call on each of the six converted records","space":"runtime-code","addresses":{"C1.62":"0x104DE528","C1.70":"0x104E1E18"}},
    {"id":"object.avc-w8-rec-reject","label":"Upper snapshot+18C comparison","space":"runtime-code","addresses":{"C1.62":"0x10458F8A","C1.70":"0x10459E5E"}},
    {"id":"object.avc-w8-rec-stop","label":"04180101(3) tests D+48. Stock binder delivers 04160015(3); the unbound control skips it","space":"runtime-code","addresses":{"C1.62":"0x10323F46","C1.70":"0x103248BA"}},
    {"id":"object.avc-w8-rec-bind","label":"Original boot callback store to D+48","space":"runtime-code","addresses":{"C1.62":"0x103243C0","C1.70":"0x10324D34"}},
    {"id":"object.avc-w8-rec-queued","label":"Channel 1 recipient posts the one-byte callback behind the earlier request","space":"runtime-code","addresses":{"C1.62":"0x103F03F8","C1.70":"0x103EECD4"}},
    {"id":"object.avc-w8-rec-owner","label":"Pending owner path reaches a null base before LDR +8","space":"runtime-code","addresses":{"C1.62":"0x10387446","C1.70":"0x1038815A"}},
    {"id":"claim.avc-w8-rec-fields","label":"Mode-zero phase 3 and the first marked frame start a rolling eligibility count at F5. F12/13/16 get (1,8)/(1,9)/(1,12). Holding START leaves both words clear.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-rec-submit","label":"Node 5.2 submits W3, not W8. The input queue accepts the exact F12 slot. The delayed IRQ instead permits F13 without another LV turn.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-rec-idr","label":"Only the F12 card is read for the IDR. Both decoded planes match its earlier W8 window despite W8 replacement. Moving the change earlier yields B instead of A.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-rec-fresh","label":"An accepted packet proves new MIPU bytes. The cached B request submits A again on F13/F16; untouched fill also passes F12.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-rec-refs","label":"F12 and F16 share RAW, companion and W8 backing, not W8 descriptors or cards. Terminal owner 1 retains the references. No proof of last use.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-rec-tail","label":"END publishes a short six-unit group. One decoded IDR and five skips reach the writer and six successful container calls, not a disk write.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-rec-stop","label":"Upper START refuses and posts 4000. After ACK 2 the bound relay queues 04160015(3) behind phase-3 work. The older item reaches a null service and the new callback remains pending. No guest close.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-w8-upper-start","label":"Can the four 1B0C reports reach this upper START before snapshot+18C and avoid self-STOP? Trace the ordinary route separately from the D+48 relay and uninitialized owner service.","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-w8-rec-fields","depends_on","object.avc-w8-rec-request"],
    ["claim.avc-w8-rec-fields","depends_on","object.avc-w8-rec-state"],
    ["claim.avc-w8-rec-fields","depends_on","object.avc-w8-rec-arm"],
    ["claim.avc-w8-rec-fields","depends_on","object.avc-w8-rec-mark"],
    ["claim.avc-w8-rec-fields","depends_on","object.avc-w8-rec-fields"],
    ["claim.avc-w8-rec-fields","depends_on","claim.avc-w8-lane3-gate"],
    ["claim.avc-w8-rec-fields","limited_by","condition.avc-w8-frame30"],
    ["claim.avc-w8-rec-submit","depends_on","object.avc-w8-rec-submit"],
    ["claim.avc-w8-rec-submit","depends_on","object.avc-w8-rec-accept"],
    ["claim.avc-w8-rec-submit","depends_on","claim.avc-w8-rec-fields"],
    ["claim.avc-w8-rec-submit","depends_on","claim.avc-w8-lane3-wake"],
    ["claim.avc-w8-rec-submit","depends_on","claim.avc-w8-lane3-late"],
    ["claim.avc-w8-rec-submit","limited_by","condition.avc-w8-frame30"],
    ["claim.avc-w8-rec-idr","depends_on","object.avc-w8-rec-callback"],
    ["claim.avc-w8-rec-idr","depends_on","claim.avc-w8-rec-submit"],
    ["claim.avc-w8-rec-idr","depends_on","claim.avc-w8-lane3-pixels"],
    ["claim.avc-w8-rec-idr","depends_on","claim.avc-pixel-idr"],
    ["claim.avc-w8-rec-idr","limited_by","condition.avc-w8-frame30"],
    ["claim.avc-w8-rec-fresh","depends_on","claim.avc-w8-rec-submit"],
    ["claim.avc-w8-rec-fresh","depends_on","claim.avc-w8-lane3-fresh"],
    ["claim.avc-w8-rec-fresh","limited_by","condition.avc-w8-frame30"],
    ["claim.avc-w8-rec-refs","depends_on","claim.avc-w8-rec-submit"],
    ["claim.avc-w8-rec-refs","depends_on","claim.avc-w8-ac-repeat"],
    ["claim.avc-w8-rec-refs","limited_by","condition.avc-w8-frame30"],
    ["claim.avc-w8-rec-tail","depends_on","object.avc-w8-rec-tail"],
    ["claim.avc-w8-rec-tail","depends_on","object.avc-w8-rec-sample"],
    ["claim.avc-w8-rec-tail","depends_on","claim.avc-w8-rec-idr"],
    ["claim.avc-w8-rec-tail","depends_on","claim.avc-output-group"],
    ["claim.avc-w8-rec-tail","limited_by","condition.avc-w8-frame30"],
    ["claim.avc-w8-rec-stop","depends_on","object.avc-w8-rec-reject"],
    ["claim.avc-w8-rec-stop","depends_on","object.avc-w8-rec-stop"],
    ["claim.avc-w8-rec-stop","depends_on","object.avc-w8-rec-bind"],
    ["claim.avc-w8-rec-stop","depends_on","object.avc-w8-rec-queued"],
    ["claim.avc-w8-rec-stop","depends_on","object.avc-w8-rec-owner"],
    ["claim.avc-w8-rec-stop","depends_on","claim.avc-w8-rec-tail"],
    ["claim.avc-w8-rec-stop","limited_by","condition.avc-w8-frame30"],
    ["question.avc-w8-upper-start","depends_on","object.avc-w8-rec-reject"],
    ["question.avc-w8-upper-start","depends_on","object.avc-w8-rec-stop"],
    ["question.avc-w8-upper-start","depends_on","object.avc-w8-rec-owner"],
    ["question.avc-w8-upper-start","depends_on","claim.avc-w8-setting"],
    ["question.avc-w8-upper-start","depends_on","claim.avc-w8-rec-fields"],
    ["question.avc-w8-upper-start","depends_on","claim.avc-w8-rec-stop"],
    ["question.avc-w8-upper-start","depends_on","claim.avc-w8-rec-refs"],
    ["question.avc-w8-upper-start","limited_by","condition.avc-w8-frame30"],
    ["claim.avc-w8-rec-fields","supports","question.avc-w8-frame30"],
    ["claim.avc-w8-rec-submit","supports","question.avc-w8-frame30"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-w8-upper-start",
  "label": "Upper START before lower OPEN: readiness, two refusal bits, GPIO owner and AVC bypass",
  "anchor": "avc-w8-upper-start",
  "runs": {
    "C1.62": {
      "module": "eg1850_mas_0162a",
      "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b",
      "status": "PASS"
    },
    "C1.70": {
      "module": "eg1850_mas_01700",
      "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4",
      "status": "PASS"
    }
  },
  "scripts": ["scripts/check_w8_upper.py","scripts/avc_w8_upper.py","scripts/check_w8_frame.py","scripts/avc_w8_frame.py","scripts/check_w8_lane.py","scripts/avc_w8_lane.py","scripts/check_w8_port.py","scripts/avc_w8_port.py","scripts/avc_w8_payload.py","scripts/avc_w8_irq.py","scripts/w8_ipcu_model.py","scripts/trace_resource50.py","scripts/check_w8_raw.py","scripts/avc_w8_prepared.py","scripts/avc_w8_companion.py","scripts/avc_w8_raw.py","scripts/avc_w8_holder.py","scripts/check_surface_producer.py","scripts/compare_hdmi_card.py","scripts/check_w8_admission.py","scripts/avc_w8_admit.py","scripts/avc_w8_wake.py","scripts/avc_w8_metadata.py","scripts/avc_w8_property.py","scripts/trace_card_controller.py","scripts/avc_w8_graph.py","scripts/avc_w8_lifetime.py","scripts/avc_w8_restart.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "15 guests per master. Native property and platform init windows, mode-0 recording caller, scheduled tests with or without the separate lower OPEN.",
  "limits": "No completed media attach, upper OPEN, connected MOV, last use, tone comparison or hardware observation.",
  "nodes": [
    {"id":"condition.avc-w8-upper-start","label":"Selected boot windows, scheduler and device models, no card detect in the media control. Lower OPEN and movie checkpoint only in the comparison family."},
    {"id":"object.avc-w8-boot-copy","label":"Property group default initializer","space":"runtime-code","addresses":{"C1.62":"0x10101EDA","C1.70":"0x10101EDA"}},
    {"id":"object.avc-w8-boot-batch","label":"Eight-property batch getter BL preceding report 1","space":"runtime-code","addresses":{"C1.62":"0x103F14EC","C1.70":"0x103EFDC8"}},
    {"id":"object.avc-w8-boot-publish","label":"Call setter for 1B0C=1 after matched mask F","space":"runtime-code","addresses":{"C1.62":"0x1026CFC2","C1.70":"0x1026D0FE"}},
    {"id":"object.avc-w8-boot-byte","label":"043F0000 subscriber stores snapshot+18C","space":"runtime-code","addresses":{"C1.62":"0x1045A358","C1.70":"0x1045B22C"}},
    {"id":"object.avc-w8-boot-rule","label":"Property 4 rule stages key 168C","space":"runtime-code","addresses":{"C1.62":"0x1033A146","C1.70":"0x1033AABA"}},
    {"id":"object.avc-w8-boot-check35","label":"Snapshot+35 compared to 1 before admission+1C store","space":"runtime-code","addresses":{"C1.62":"0x1045B27A","C1.70":"0x1045C14E"}},
    {"id":"object.avc-w8-boot-slot","label":"OR 1 for selected status 0 or 1","space":"runtime-code","addresses":{"C1.62":"0x10458D62","C1.70":"0x10459C36"}},
    {"id":"object.avc-w8-boot-high","label":"OR high bit for missing record+1C","space":"runtime-code","addresses":{"C1.62":"0x10458DEE","C1.70":"0x10459CC2"}},
    {"id":"object.avc-w8-boot-volume","label":"Initialize slot objects in translated RAM","space":"runtime-code","addresses":{"C1.62":"0x10505FFE","C1.70":"0x1050995A"}},
    {"id":"object.avc-w8-boot-detect","label":"Initial slot-0 probe reaches unbacked CD read at 2B000010","space":"runtime-code","addresses":{"C1.62":"0x10515C34","C1.70":"0x10519590"}},
    {"id":"object.avc-w8-boot-guard","label":"Test AVC_ACTIVE before input enqueue","space":"runtime-code","addresses":{"C1.62":"0x10487DD4","C1.70":"0x10488CA4"}},
    {"id":"object.avc-w8-boot-gpio","label":"Phase-2 GPIO descriptor store to C1811A80","space":"runtime-code","addresses":{"C1.62":"0x1043D150","C1.70":"0x1043E010"}},
    {"id":"object.avc-w8-boot-mmio","label":"Owner GPIO store to modeled 04282008","space":"runtime-code","addresses":{"C1.62":"0x10387466","C1.70":"0x1038817A"}},
    {"id":"object.avc-w8-boot-reply","label":"Prior phase word before movie STOP","space":"runtime-code","addresses":{"C1.62":"0x10491BB4","C1.70":"0x10492A84"}},
    {"id":"claim.avc-w8-boot-ready","label":"ROM defaults, consistent property cache and four reports deliver 1B0C via the queue and set +18C before both checks. Omitting the last report or first batch prevents readiness.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-boot-sufficient","label":"Readiness alone admits START. With +18C=1 the selected slot is unready and +35 is still zero; OR 1 then OR 80000000 and self-STOP. The two unchanged 168C values produce no notice.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-boot-medium","label":"Initializing translated slot objects changes query 043A0082 to 043A0085, not 043A0080. The independent stock media probe lacks the presence input.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-boot-notice","label":"A 041B0080 notice proves AVC input acceptance. Without independent lower OPEN, six correct cards produce six notices but bypass the queue at ACTIVE=0.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-boot-owner","label":"Phase 2 binds the logical GPIO; the STOP relay drains in different FIFO order with and without the prior reply. Neither a final frame release nor file close follows in the tested interval.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-boot-repeat","label":"Only the separate lower OPEN accepts six. One IDR and five skips decode to identical planes even after the second input changes. Advancing B changes the first IDR.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-w8-media-admission","label":"Can the stock slot probe publish an attached medium, and what changes the key-4 rule before snapshot+35? Test each gate before inferring upper OPEN, new images or final release.","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-w8-boot-ready","depends_on","object.avc-w8-boot-copy"],
    ["claim.avc-w8-boot-ready","depends_on","object.avc-w8-boot-batch"],
    ["claim.avc-w8-boot-ready","depends_on","object.avc-w8-boot-publish"],
    ["claim.avc-w8-boot-ready","depends_on","object.avc-w8-boot-byte"],
    ["claim.avc-w8-boot-ready","depends_on","claim.avc-w8-setting"],
    ["claim.avc-w8-boot-ready","limited_by","condition.avc-w8-upper-start"],
    ["claim.avc-w8-boot-sufficient","depends_on","claim.avc-w8-boot-ready"],
    ["claim.avc-w8-boot-sufficient","depends_on","object.avc-w8-boot-rule"],
    ["claim.avc-w8-boot-sufficient","depends_on","object.avc-w8-boot-check35"],
    ["claim.avc-w8-boot-sufficient","depends_on","object.avc-w8-boot-slot"],
    ["claim.avc-w8-boot-sufficient","depends_on","object.avc-w8-boot-high"],
    ["claim.avc-w8-boot-sufficient","limited_by","condition.avc-w8-upper-start"],
    ["claim.avc-w8-boot-medium","depends_on","object.avc-w8-boot-volume"],
    ["claim.avc-w8-boot-medium","depends_on","object.avc-w8-boot-detect"],
    ["claim.avc-w8-boot-medium","depends_on","object.avc-w8-boot-slot"],
    ["claim.avc-w8-boot-medium","limited_by","condition.avc-w8-upper-start"],
    ["claim.avc-w8-boot-notice","depends_on","object.avc-w8-boot-guard"],
    ["claim.avc-w8-boot-notice","depends_on","claim.avc-w8-rec-submit"],
    ["claim.avc-w8-boot-notice","depends_on","claim.avc-w8-boot-sufficient"],
    ["claim.avc-w8-boot-notice","limited_by","condition.avc-w8-upper-start"],
    ["claim.avc-w8-boot-owner","depends_on","object.avc-w8-boot-gpio"],
    ["claim.avc-w8-boot-owner","depends_on","object.avc-w8-boot-mmio"],
    ["claim.avc-w8-boot-owner","depends_on","object.avc-w8-boot-reply"],
    ["claim.avc-w8-boot-owner","depends_on","claim.avc-w8-rec-stop"],
    ["claim.avc-w8-boot-owner","depends_on","claim.avc-w8-rec-refs"],
    ["claim.avc-w8-boot-owner","limited_by","condition.avc-w8-upper-start"],
    ["claim.avc-w8-boot-repeat","depends_on","object.avc-w8-boot-guard"],
    ["claim.avc-w8-boot-repeat","depends_on","claim.avc-w8-rec-idr"],
    ["claim.avc-w8-boot-repeat","depends_on","claim.avc-w8-rec-tail"],
    ["claim.avc-w8-boot-repeat","limited_by","condition.avc-w8-upper-start"],
    ["question.avc-w8-media-admission","depends_on","claim.avc-w8-boot-ready"],
    ["question.avc-w8-media-admission","depends_on","claim.avc-w8-boot-sufficient"],
    ["question.avc-w8-media-admission","depends_on","claim.avc-w8-boot-medium"],
    ["question.avc-w8-media-admission","depends_on","claim.avc-w8-boot-notice"],
    ["question.avc-w8-media-admission","depends_on","claim.avc-w8-boot-owner"],
    ["question.avc-w8-media-admission","depends_on","claim.avc-w8-boot-repeat"],
    ["question.avc-w8-media-admission","depends_on","object.avc-w8-boot-detect"],
    ["question.avc-w8-media-admission","depends_on","object.avc-w8-boot-rule"],
    ["question.avc-w8-media-admission","depends_on","object.avc-w8-boot-slot"],
    ["question.avc-w8-media-admission","depends_on","object.avc-w8-boot-check35"],
    ["question.avc-w8-media-admission","limited_by","condition.avc-w8-upper-start"],
    ["claim.avc-w8-boot-ready","supports","question.avc-w8-upper-start"],
    ["claim.avc-w8-boot-sufficient","supports","question.avc-w8-upper-start"],
    ["claim.avc-w8-boot-owner","supports","question.avc-w8-upper-start"]
  ]
}
```

<!-- research-graph -->
```json
{
  "id": "exp.avc-w8-media-admission",
  "label": "Media admission before issue(1): slot queue, driver failure, two START masks and early property controls",
  "anchor": "avc-w8-media-admission",
  "runs": {
    "C1.62": {
      "module": "eg1850_mas_0162a",
      "sha256": "cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b",
      "status": "PASS"
    },
    "C1.70": {
      "module": "eg1850_mas_01700",
      "sha256": "bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4",
      "status": "PASS"
    }
  },
  "scripts": ["scripts/check_w8_media.py","scripts/avc_w8_media.py","scripts/check_w8_upper.py","scripts/avc_w8_upper.py","scripts/check_w8_frame.py","scripts/avc_w8_frame.py","scripts/check_w8_lane.py","scripts/avc_w8_lane.py","scripts/check_w8_port.py","scripts/avc_w8_port.py","scripts/avc_w8_payload.py","scripts/avc_w8_irq.py","scripts/w8_ipcu_model.py","scripts/trace_resource50.py","scripts/check_w8_raw.py","scripts/avc_w8_prepared.py","scripts/avc_w8_companion.py","scripts/avc_w8_raw.py","scripts/avc_w8_holder.py","scripts/check_surface_producer.py","scripts/compare_hdmi_card.py","scripts/check_w8_admission.py","scripts/avc_w8_admit.py","scripts/avc_w8_wake.py","scripts/avc_w8_metadata.py","scripts/avc_w8_property.py","scripts/trace_card_controller.py","scripts/avc_w8_graph.py","scripts/avc_w8_lifetime.py","scripts/avc_w8_restart.py","scripts/avc_w8_refill.py","scripts/avc_w8_status.py","scripts/avc_w8_retire.py","scripts/avc_w8_mipu.py","scripts/avc_w8_owner.py","scripts/avc_w8_crop.py","scripts/check_pool_origin.py","scripts/movie_worker_resources.py","scripts/check_frontend_model_writer.py","scripts/movie_chroma_stock.py","scripts/avc_producer_stream.py","scripts/avc_producer_config.py","scripts/movie_iip_model.py","scripts/trace_mipu_image_wait.py","scripts/trace_frame_identity.py","scripts/check_avc_pixels.py","scripts/avc_pixel_model.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/check_movie_file.py","scripts/movie_file_backend.py","scripts/verify_movie_file.py","scripts/movie_mode2_upper.py","scripts/movie_mode2_work.py","scripts/movie_tail_inventory.py","scripts/check_avc_output.py","scripts/avc_output_source.py","scripts/check_movie_jpeg_consumer.py","scripts/movie_jpeg_consumer.py","scripts/check_movie_teardown.py","scripts/movie_mux_worker.py","scripts/check_avc_stop_pending.py","scripts/avc_stop_timer.py","scripts/trace_avc_service.py","scripts/analyze_frame_input.py","scripts/analyze_frame_producer.py","scripts/trace_card_avc.py","scripts/trace_card_wait.py","scripts/trace_card_format.py","scripts/trace_iip_completion.py","scripts/trace_mipu_registration.py","scripts/trace_mipu_wait.py"],
  "conditions": "Four cold captures and three separate group-0 checks per master. Native setup windows and worker turns, modeled CD and PCIe, no endpoint or lower OPEN.",
  "limits": "No attached volume, nonzero key 4, accepted cold AVC input, connected MOV, last release or camera evidence.",
  "nodes": [
    {"id":"condition.avc-w8-media-admission","label":"Partial boot and scheduled tasks. Modeled CD and link registers, no PCI function. Slot 1 left pending. Separate early property callers."},
    {"id":"object.avc-w8-media-bind","label":"Publish the UI context for the media callback","space":"runtime-code","addresses":{"C1.62":"0x10245896","C1.70":"0x102459D2"}},
    {"id":"object.avc-w8-media-put","label":"Copy a six-word command to the media queue","space":"runtime-code","addresses":{"C1.62":"0x10499238","C1.70":"0x1049A108"}},
    {"id":"object.avc-w8-media-take","label":"Media task after queue extraction","space":"runtime-code","addresses":{"C1.62":"0x10505798","C1.70":"0x105090F4"}},
    {"id":"object.avc-w8-media-task","label":"Driver result store before SET 2","space":"runtime-code","addresses":{"C1.62":"0x10484ABE","C1.70":"0x1048598E"}},
    {"id":"object.avc-w8-media-config","label":"PCI function config read, first at 2A80003C","space":"runtime-code","addresses":{"C1.62":"0x10517868","C1.70":"0x1051B1C4"}},
    {"id":"object.avc-w8-media-align","label":"Return 6 for unaligned config offset FF","space":"runtime-code","addresses":{"C1.62":"0x10517850","C1.70":"0x1051B1AC"}},
    {"id":"object.avc-w8-media-kind","label":"Kind 4 misses required kind 1","space":"runtime-code","addresses":{"C1.62":"0x10497A7A","C1.70":"0x1049894A"}},
    {"id":"object.avc-w8-media-error","label":"Compare attach result 043A0089 with 043A0080","space":"runtime-code","addresses":{"C1.62":"0x1050572C","C1.70":"0x10509088"}},
    {"id":"object.avc-w8-media-subscriber","label":"Slot subscriber receives 043A0023 or 043A002E","space":"runtime-code","addresses":{"C1.62":"0x1047668A","C1.70":"0x1047755E"}},
    {"id":"object.avc-w8-media-class","label":"Class from query output byte +1","space":"runtime-code","addresses":{"C1.62":"0x10476BAC","C1.70":"0x10477A80"}},
    {"id":"object.avc-w8-media-status2","label":"OR 2 for rejected slot information","space":"runtime-code","addresses":{"C1.62":"0x10458D24","C1.70":"0x10459BF8"}},
    {"id":"object.avc-w8-media-default","label":"Early caller explicitly writes key 4 zero","space":"runtime-code","addresses":{"C1.62":"0x1035C2B0","C1.70":"0x1035D208"}},
    {"id":"object.avc-w8-media-import","label":"Zero resource selector for group 0","space":"runtime-code","addresses":{"C1.62":"0x101025FA","C1.70":"0x1010262E"}},
    {"id":"claim.avc-w8-media-queue","label":"Presence changes the first packet, not its completion. Hold the driver or the worker after the reply: neither updates the slot. Absence runs removal instead.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-media-endpoint","label":"With modeled presence and no endpoint, FF capability pointer fails alignment. Reply 2, kind 4 and 043A0089 lead to 043A002E. A later successful information query still reports class 4.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-w8-media-ready","label":"Device presence or slot byte 1 suffices for upper OPEN. Instead the selected status becomes 2; 80000002 self-stops and AVC stays inactive.","evidence":["static","emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-w8-media-key","label":"The early default call explicitly writes key 4 zero. The next 12 selectors and the group-0 resource check do not change it.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-w8-media-endpoint","label":"Can a backed PCI function pass the native capability scan and produce usable slot information? Independently find a live key-4 update or selector override before 168C. No spliced lower OPEN.","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges": [
    ["claim.avc-w8-media-queue","depends_on","object.avc-w8-media-bind"],
    ["claim.avc-w8-media-queue","depends_on","object.avc-w8-media-put"],
    ["claim.avc-w8-media-queue","depends_on","object.avc-w8-media-take"],
    ["claim.avc-w8-media-queue","depends_on","object.avc-w8-media-task"],
    ["claim.avc-w8-media-queue","depends_on","claim.avc-w8-boot-medium"],
    ["claim.avc-w8-media-queue","limited_by","condition.avc-w8-media-admission"],
    ["claim.avc-w8-media-endpoint","depends_on","claim.avc-w8-media-queue"],
    ["claim.avc-w8-media-endpoint","depends_on","object.avc-w8-media-config"],
    ["claim.avc-w8-media-endpoint","depends_on","object.avc-w8-media-align"],
    ["claim.avc-w8-media-endpoint","depends_on","object.avc-w8-media-kind"],
    ["claim.avc-w8-media-endpoint","depends_on","object.avc-w8-media-error"],
    ["claim.avc-w8-media-endpoint","depends_on","object.avc-w8-media-subscriber"],
    ["claim.avc-w8-media-endpoint","depends_on","object.avc-w8-media-class"],
    ["claim.avc-w8-media-endpoint","limited_by","condition.avc-w8-media-admission"],
    ["claim.avc-w8-media-ready","depends_on","claim.avc-w8-media-endpoint"],
    ["claim.avc-w8-media-ready","depends_on","object.avc-w8-media-status2"],
    ["claim.avc-w8-media-ready","depends_on","claim.avc-w8-boot-notice"],
    ["claim.avc-w8-media-ready","limited_by","condition.avc-w8-media-admission"],
    ["claim.avc-w8-media-key","depends_on","object.avc-w8-media-default"],
    ["claim.avc-w8-media-key","depends_on","object.avc-w8-media-import"],
    ["claim.avc-w8-media-key","depends_on","claim.avc-w8-boot-ready"],
    ["claim.avc-w8-media-key","depends_on","claim.avc-w8-boot-sufficient"],
    ["claim.avc-w8-media-key","limited_by","condition.avc-w8-media-admission"],
    ["question.avc-w8-media-endpoint","depends_on","claim.avc-w8-media-queue"],
    ["question.avc-w8-media-endpoint","depends_on","claim.avc-w8-media-endpoint"],
    ["question.avc-w8-media-endpoint","depends_on","claim.avc-w8-media-ready"],
    ["question.avc-w8-media-endpoint","depends_on","claim.avc-w8-media-key"],
    ["question.avc-w8-media-endpoint","depends_on","claim.avc-w8-boot-owner"],
    ["question.avc-w8-media-endpoint","depends_on","claim.avc-w8-boot-repeat"],
    ["question.avc-w8-media-endpoint","depends_on","object.avc-w8-media-config"],
    ["question.avc-w8-media-endpoint","depends_on","object.avc-w8-media-align"],
    ["question.avc-w8-media-endpoint","depends_on","object.avc-w8-media-class"],
    ["question.avc-w8-media-endpoint","limited_by","condition.avc-w8-media-admission"],
    ["claim.avc-w8-media-queue","supports","question.avc-w8-media-admission"],
    ["claim.avc-w8-media-endpoint","supports","question.avc-w8-media-admission"],
    ["claim.avc-w8-media-key","supports","question.avc-w8-media-admission"]
  ]
}
```

</details>
