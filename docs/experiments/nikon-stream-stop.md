<a id="nikon-stream-stop"></a>
# Which “4” came before the internal key?

**Scope.** Stock Nikon Z6 II EG1850 in the offline FHD 30000/1001
guest. Thumb runtime addresses in hex, C1.62 / C1.70 in that order.
Subtract load base 10020000 for master file offsets, not for RAM.
Odd callback pointers include the Thumb bit. The graph below pins
each master; extraction as in the [MIPU card](mipu-avc-frame-identity.md#inputs-and-method).
Hardware **NO-GO**.

## Prediction and controls

In [O](nikon-overlap.md) the CPU1 observation of 4 at 37.692122048 s
was followed by a CPU0 key [2,5] at 37.692150416 and STOP at
37.692604248. If the key only reports an already queued stage 4, the
two-byte 00 04 job or its queue copy should precede the key. If the
key is part of execution, follow the selected row's +118 branch and
test for a later successful post. If it is triggered internally, the
sender and original message should differ from a second REC button.
A return address shared by three invocations cannot distinguish these.

* O: N-Log, virtual HDMI up at 22 s, down at 36, keys at
  36.086 and 36.350, no further press. H1: wide Off, virtual HDMI
  at 36, buttons at 39 and 40, **not** H (39 and 42). Both use
  a 100 ms hold, a ready virtual card and end at 48 s.
* The [#90 control](nikon-exmcu-phase.md#nikon-exmcu-receiver) is the
  queue signature, **not** a clock or an RX from O. Replayed that
  check on the later [timer-grid](nikon-stage-grid.md) W31800 source
  archives: both PASS. The stage pointers 10319005 / 10319979 and
  payload 0400 reach C23D784C / C23DA4EC; STOP is 31.894411920 /
  31.894710576. Those guests used different HPD and key schedules.

<a id="stream-stop-owner"></a>
## Separate the three state holders

**Static.** The previous “decision” probe, 103EED8A / 103ED666,
compares the loaded movie-owner byte **C23DFF1C / C23E2BBC** to 1.
It does not select or store the dispatcher phase. The dispatcher
reads and writes **C18685F0 / C1868A70 +12**. The UI device has
yet another state: row **C18193B4 / C1819614**, +108 (word),
+114 (reason byte), +118 (word). The active row's +E0 method
is 10247233 / 1024736F. The same indirect call returns to
1020D23F / 1020D26D for both user and internal events.

The original 04180101 relay emits 04160015 with a byte argument.
The [bounded replay](avc-stop-pending.md#avc-w8-frame30) did not
establish the full UI branch. In the master, handler 103EF364 /
103EDC40 maps input 3 to stores of 3 at owner +D and +C. State 3
branches to 103EB4EE / 103E9DB8, where nonzero +C requests **owner**
state 4. The following notification with selector 3E passes the
address of owner+D. The UI subscriber 10204E3C receives 0410003E.
Its device handler subtracts 04100030; case E checks method +88
and, only on success, writes byte values 2 and 5 at SP+20 and +21.
The clear at 1020E61C / 1020E648 sets length 0x44. This **0x44-byte
(68 decimal) message** spans 17 words at SP+4, with command 05000000 at +10
and the two bytes at +1C. Payload 3, owner 4 and [2,5] are not
the same number encoded in three places.

<a id="stream-stop-queue"></a>
## From the key to the phase queue

**Static.** With the first virtual check returning zero, 10247292 /
102473CE reads +118. If zero, [2,5] can return without entering the
STOP handler. With nonzero +118, both [2,5] and [0,1] take the tail
to 10246EB6 / 10246FF2 with the second byte in R1. The handler
stores the reason at +114. For these reasons the one-byte argument
to 103F580A / 103F40E6 is **zero**, not 5. The function tests
dispatcher phase 3, reserves selector 28 and posts the owner worker
103F2EF7 / 103F17D3. That worker tries owner state 5 before requesting
10320303 / 10320C77 with byte zero. The CPU0 callback selects 4 at
10320318 / 10320C8C and posts 00 04 to the stage callback. Payload
bytes are little-endian 0400 at job+8, not the command length.

The owner ring (C23E06A0 / C23E3344, 80 slots of 36 bytes) and
the CPU0 work ring (C23D7274 / C23D9F14, 60 slots of 92 bytes)
are distinct. In the latter the copy entry is 10315906 / 1031627A,
success is R0=1 four bytes later, mask 1 signals the queue's flag,
and the indirect dispatch is 10314CB0 / 10315624. The stage-4
handler stores 4 at 10326526 / 10326E9A. STOP is the **entry**
1045AABC / 1045B990 with R0=0, not a result. It branches to the
flag service with mask 20. Neither the store nor the notification
is evidence of a closed MOV.

<a id="stream-stop-trace"></a>
## C1.62, original internal request

**Emulated, passive observation X.** The translated-code observer
retained O's START, three keys, owner comparisons, all stage entries,
STOP and MOV close as well as MOV SHA-256
dc6b3cdc4b3e7e9babde8ee631dfd5b64c2d74644b5dc6a51af9100423b505d0. XP ordinals below are from X, not times or
events borrowed from the original O. In this **same** guest:

1. CPU1 receives 43040109(3) from LR 1048834B at XP 7733 and sets
   1000. The ready/helper path leads to 04180101(3), XP 7826.
   Then 103EF364 and 103EB4F4 execute with owner 3. At 1020E62C
   R11=0410003E, R9=2, owner **4**, dispatcher still **3**.
2. CPU1 calls the copier with R0=C51C611C and R1=05000000; it
   returns C1F7D3A0 **before** 103EED7E, a separate owner callback
   with argument C23E10A0 at 37.692103360. Its 103EED8A
   comparison at 37.692122048 is not the first decision.
   At 37.692150416 CPU0 takes the key from C1F7D3A0+1C. The word
   is 0502. Object C18193B4+118 and the loaded R0 both equal **1**.
   Handler R1=5, then 103F580A and 103F5830 pass the request to
   the owner worker. At 103F2F22 the owner is 5, dispatcher 3.
3. CPU1 XP 7829–7833 requests and signals the single-byte 00 job.
   CPU0 XP 7834–7836 takes C23D7C40 and selects 4. XP 7837–7842
   shows the call, post, 5C-byte copy of the 00 04 job, successful
   return, flag 1 and dequeue at C23D7C9C. **No earlier 00 04**
   for this callback at the traced copy or dispatch sites after START.
   Stage entry is 37.692567488 with prior phase 3. Its 4 branch
   calls STOP at 37.692604248, now phase 4.
4. SC35 at 1020D342 tried to read from the command register and
   reported a diagnostic read fault. Its memory words are discarded;
   the register prefix, allocation result and key read are separate
   observations. XP samples the callback and first argument word at
   copy and dequeue, **not** the entire record. X does not sample the
   current task ID. The next arm tests the missing joins independently.

**Emulated.** The extra GDB arm T used O's ten initial input hashes.
START agreed at 36.675315032, with live 1688=1. The observer **changed**
the continuation: T reached phase 6 but not MOV close by 48 s. The
STOP path check passed; the file test failed. Do not copy times or
the successful MOV from O. T's virtual times in seconds:

| CPU / current task ID | Event | Time |
|---|---|---:|
| 1 / 010000CE | 10488346 calls the 43040109(3) receiver | 37.441206600 |
| 1 / 010000A0 | After upper mask 1000 and ready byte 3, 04180101(3) | 37.568639128 |
| 1 / 0100001D | 04160015's owner callback reads 3; owner 3 → 4 store site | 37.568853072 |
| 1 / 0100001D | 0410003E; guard returns 1; copy returns C1F7D3A0 | 37.569036144 → 37.569153336 |
| 0 / 0100001E | Same device record delivered; key [2,5] | 37.569219520 → 37.569225416 |
| 0 / 0100001E | +118 = 1; handler(5); reserve path entry | 37.569248328 → 37.569261784 |
| 1 / 0100001D | Owner worker on byte zero; owner 4 → 5 | 37.569412960 → 37.569445368 |
| 1 / 0100001D | Prepare copy succeeds, 15 earlier jobs ahead | 37.569607600 |
| 0 / 0100001B | Pull C23D7960; select 4 from input 0 | 37.601763504 → 37.601809784 |
| 0 / 0100001B | Post 00 04; copy succeeds | 37.601832888 → 37.601863176 |
| 0 / 0100001B | Pull C23D7A18; phase 4 store; STOP | 37.602138056 → 37.602153720 → 37.602155384 |

The key's object fields +108/+114/+118 were 6/0/1. Before and after
the device allocation, command and payload matched; queue linkage
and priority changed on delivery. The key used **that** allocation
+1C. For both owner calls the checker matches callback, argument
and ring position. For each CPU0 job it compares all 92 bytes through
return, signal and dispatch; the queue head, count and callback
context must agree. Earlier 00 04 at the same submission, copy or
dispatch sites from START would contradict the order. No such job
was observed. This does not exclude arbitrary other writers.

**Supported:** the key both reports an earlier internal decision and
executes the request for the later phase work. **Refuted:** it merely
reports an already enqueued phase 4. In T the internal key and the
*prepare* copy even precede the scheduled 37.600 packet, unlike the
subsequent dispatch. A late packet cannot originate that key in T.
This says nothing by itself about the wait or packet consumption in O.

<a id="stream-stop-paired"></a>
## C1.62, same owner path with the push moved to 38.100 (D)

**Emulated.** X and D used the same observer, initial inputs, HPD
and REC edges. Compare the observed RX, not the scheduled deadline.
Times are virtual seconds. XP positions give order only; adjacent
clock samples bound the successful prepare-copy return.

| Observation | X | D |
|---|---:|---:|
| START | 36.675315032 | 36.675315032 |
| RX | 37.600085696 | 38.100073512 |
| 103EED8A observes 4 before STOP | 37.692122048 | not seen |
| Internal key, phase still 3 | 37.692150416 | 37.668747728 |
| Prepare copy return | 37.692195600–37.692567488 | 37.668794256–37.678326288 |
| Unmatched successful copies at RX | 13 | 29 |
| Earlier jobs at prepare / stage-4 copy return | 0 / 0 | 15 / 13 |
| Phase-4 callback entry | 37.692567488 | 38.100990368 |
| STOP | 37.692604248 | 38.101015688 |
| Key → STOP | 0.453832 ms | 432.267960 ms |
| Guest close | 37.795125648 | none by 48 s |

D still executes 103EF364 → 103EB4F4 with owner 3. At 1020E62C
the owner is **4**, R11=0410003E and dispatcher phase 3. The copy
returned C1F7D3A0; the key used this guest's allocation+1C. Again
+118=1, handler reason 5, owner 5 at 103F2F22. There is no need to
impute a 103EED8A hit in D. **Refuted** for D: this push initiated
the key or the single-byte readiness job. Both precede RX. **Not
refuted** by that order: a pending wait can delay the CPU0 dispatch.

**Inferred from the ordered ring trace.** From each cold record boot
through STOP, replay only successful 92-byte copies, require matching
CPU, SP, saved registers and return, then check every dispatch against
the next slot, callback and first argument word. Reject overlapping
copies, any dispatch inside a copy, and a pending tail at STOP.
There were 869 / 880 dispatches. Both have 44 zero returns **before**
START with 60 jobs pending; none counts as an insertion. Unlike T
or the earlier grid, X/D have no direct ring-header probe. Counts
are outstanding successes at the observed sites, not hardware samples.

In X the 13 jobs outstanding at RX dispatch before 04180101(3).
In D, XP 7785–7786 copies the prepare job with 15 already ahead;
13 more follow it by RX. After RX the 15 dispatch, then prepare
(C23D7B88, XP 7870), choice 4 and stage copy (XP 7872, 7875).
All 13 intervening dispatches use 10321AD5. Only then does CPU0
take 00 04 at C23D8090 (XP 7891). The delay between key and STOP
is not time spent executing the key handler. STOP passed; the
guest reached phase 6 but did not close a MOV. No pixel conclusion.

<a id="stream-stop-manual"></a>
## H1 manual control

The archived C1.62 / C1.70 H1 keys were [0,1] and [0,1], with no
[2,5]. The second arrived in phase 3 at 40.000547744 / 40.000626936;
the callback with the dispatcher still in phase 3 ran at 40.000895840 /
40.001463864 and STOP in phase 4 at 40.000932696 / 40.001503624.
These cold controls distinguish the button path without using O's LR
as an identity test. Their records alone do **not** show +118.

**Static.** There is another source of command 05000000: 1020ECE6 /
1020ED2C and 1020ECEE / 1020ED34 put R4 and R7 into SP+20 and +21.
The case for R8=0A can replace the second byte with 6. The call at
1020EE5E / 1020EEA4 uses the same copier as the internal command,
but not the same caller. At 102A77F8 / 102A7BAC the size is **0x44
(68 bytes)**. The actual input at the copy site, not the static
alternative or the eventual key LR, identifies this message.

**Emulated.** Both new manual captures use **brief** (39/40),
not the archive’s H schedule (39/42). From the second press to receipt, bind
the full source, allocated record, device submission and delivery as
in T. At the copier CPU0 task 0100001F had R1=05000000, R7=1.
The stored pair was [0,1]. Task 0100001E handled that same allocation
+1C. With object +108/+114/+118 = 6/0/1, the active branch took
R1=1 to the handler. No prior 04180101, 0410003E, internal formation
or owner 4 store appeared in the active phase. CPU1 task 0100001D
took the owner work with byte 0 and went directly **3 → 5**.
CPU0 task 0100001B selected 4 after dispatching prepare. Both 92-byte
jobs match through successful copy, signal and dispatch; neither
control needed an internal key to reach that path.

| Extra GDB arm, virtual s or address | C1.62 | C1.70 |
|---|---:|---:|
| START | 39.331036400 | 39.331803576 |
| Allocated message | C1F7D290 | C1F7FD28 |
| Key | 40.000836616 | 40.000711384 |
| Owner 5 store | 40.001257112 | 40.001032448 |
| Prepare slot | C23D77F0 | C23DA434 |
| Select 4 | 40.001857504 | 40.001663696 |
| Stage copy return | 40.001981048 | 40.001826640 |
| Stage slot | C23D784C | C23DA490 |
| STOP | 40.002068616 | 40.001941680 |
| Guest close | 40.936450360 | 40.982824184 |

Both original H1 runs and both extra controls closed a MOV. The
instrumented runs differed in STOP and close times. C1.62 also
changed the MOV (6,608,136 → 6,627,422 bytes); C1.70 retained
the archived MOV SHA-256. The control is the *manual branch*,
not automatic N-Log shutdown on C1.70 or a hardware result.

**Follow-up.** T confirms intermediate data flow under a changed
schedule. In [passive E](nikon-stream-boundary.md#stream-relay) the
refill failure and [timer path](nikon-ready-source.md) act together:
1000 on the outer worker sets reason 5, then 10 invokes callback 6
and sends 4000 to the movie worker. The resulting 43040109 precedes
RX. This does not identify a kernel task from flag-wrapper values,
nor prove that every graph change causes an underrun. Release of
the CPU0 worker is not creation of the ready notification.

**Checks.** C1.62 X, D and T STOP paths PASS. C1.62 / C1.70 archived and
new brief H1, W31800 controls PASS. Private in-memory negative mutations: X
and D each rejected 16 changes to owner, allocation, +118, handler, selection and
both queue paths. Seven more per arm tested wrong owner observation,
RX position, deadline, digest, competing argument, slot and success
on a full ring. T rejected 21 changes including key, CPU, reserve,
relay, work byte, stage record and STOP tail. Each manual run rejected
15 key-to-STOP changes and 12 sender, payload and branch changes. No
guest input was modified. File closure and pixel provenance are separate questions.

## Reproduce

Base 6b7613e, pinned Python requirements. On the existing offline
[producer board](nikon-producer.md#producer-matrix) use observer ELF
f06b134e575180e53e8fb24ec1a679c39acb8ced64e258a45464b12e0ede71dc.
For X use the translated-code observer from
`relink_nikon_stream.py` (e34abab26f90e23914b0348879cb89f8f89d44d8a0365b967a384e38da11f60c)
and LAB_STREAM=wire instead. For D keep that ELF and observer,
set LAB_DUE=38100 instead of 37600. Use separate cold directories and
sibling logs. No custom reply file,
OPEN, pre-roll or changes to the dispatcher, inputs or graph. The
read-only extension records task pointers and IDs on existing key and
owner observations; extra breakpoints arm at accepted START. The CPU
comes from the emulator's paired TP stop, not the pointer value. A
sampled current TCB is not a continuous scheduler trace. T reads
the per-CPU TCB pointer from C2B27C74 / C2B2A934 + four times CPU,
then its ID at +8. For the extra BL/BLX sites a stop on the callee
can be the same CPU's step-7 record; normalize only the enumerated
caller/callee pairs for the binder. The original log is not changed.

```sh
# Private offline capture. Preserve the same board environment and log both streams.
# O: C1.62 drop nlog single_162; H1 per build: late off brief.
LAB_STREAM=stop LAB_DUE=37600 python3 /tools/run_nikon_stream.py capture \
  "$build" /master /vendor /out/replay --arm "$arm" --tone "$tone" \
  --observer rec --depth 10 --schedule "$schedule" --end-at 48
"$py" scripts/check_nikon_stream_stop.py "$build" "$guest" --control "$baseline"
"$py" -m unittest discover -s tests -p test_nikon_stream_stop.py
```

For the independent queue control, use
`check_nikon_stage_grid.observe(path, master, "W31800", "source")`
on each archived guest; then `check_nikon_exmcu_phase.Trace.job`
from its choose(0,4) through the matching indirect call, expected
CPU 0, stage callback + Thumb bit, argument 0400, size 2, LR
call+5. These controls are **not** the uninstrumented O archive.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-stream-stop",
  "label":"Distinguish movie owner 4, the UI request and CPU0 stage 4",
  "anchor":"nikon-stream-stop",
  "runs":{"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"},"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"}},
  "scripts":["scripts/check_nikon_stream_stop.py","scripts/nikon_stream_stop_probe.py","scripts/check_nikon_producer.py","scripts/check_nikon_lifecycle.py","scripts/check_nikon_exmcu_phase.py","scripts/nikon_exmcu_fifo.py","scripts/check_nikon_stage_grid.py","scripts/run_nikon_producer.py","scripts/run_nikon_lifecycle.py","scripts/run_nikon_ddc.py","scripts/run_nikon_stream.py","scripts/relink_nikon_stream.py"],
  "conditions":"Independent cold REC guests. N-Log HPD fall with two keys on C1.62 only, push at 37.6 or 38.1; manual wide-Off keys at 39 and 40 s on each build. Private W31800 controls replayed separately.",
  "limits":"Read-only observations on unchanged masters in a model. No physical timing, real sensor or encoder result. No causal join across boots.",
  "nodes":[
    {"id":"object.nikon-stream-stop-ui","label":"Conditional conversion of 0410003E into a key message","anchor":"stream-stop-owner","space":"runtime-code","addresses":{"C1.62":"0x1020E618","C1.70":"0x1020E644"}},
    {"id":"object.nikon-stream-stop-queue","label":"CPU0 stage work ring, distinct from owner FIFO","anchor":"stream-stop-queue","space":"runtime-ram","addresses":{"C1.62":"0xC23D7274","C1.70":"0xC23D9F14"}},
    {"id":"claim.nikon-stream-stop-owner","builds":["C1.62"],"label":"04160015(3) reaches the owner. The 3 to 4 movie transition and 0410003E lead to the internal UI key while the dispatcher is still in phase 3.","anchor":"stream-stop-trace","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-stream-stop-early","builds":["C1.62"],"label":"The observed 00 04 phase job was already queued before the internal key.","anchor":"stream-stop-trace","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-stream-stop-paired","builds":["C1.62"],"label":"With the push moved to 38.1, the owner requests prepare before RX. CPU0 dispatches prepare and only then requests phase 4 after RX.","anchor":"stream-stop-paired","evidence":["emulated","inferred"],"hypothesis":"supported"},
    {"id":"claim.nikon-stream-stop-manual","label":"Manual H1 sends [0,1] from CPU0, takes the active +118 branch and goes from owner 3 directly to 5 before the same phase-4 path.","anchor":"stream-stop-manual","evidence":["static","emulated"],"hypothesis":"supported"}
  ],
  "edges":[
    ["claim.nikon-stream-stop-owner","supports","question.nikon-overlap-stop"],
    ["claim.nikon-stream-stop-owner","depends_on","claim.nikon-overlap-start"],
    ["claim.nikon-stream-stop-owner","depends_on","claim.nikon-ready-sender"],
    ["claim.nikon-stream-stop-early","depends_on","claim.nikon-stream-stop-owner"],
    ["claim.nikon-stream-stop-paired","depends_on","claim.nikon-stream-stop-owner"],
    ["claim.nikon-stream-stop-paired","supports","question.nikon-overlap-stop"],
    ["claim.nikon-stream-stop-manual","depends_on","claim.nikon-stage-work"],
    ["exp.nikon-stream-stop","depends_on","claim.nikon-exmcu-stage4"],
    ["exp.nikon-stream-stop","depends_on","claim.nikon-stage-work"]
  ]
}
```
</details>
