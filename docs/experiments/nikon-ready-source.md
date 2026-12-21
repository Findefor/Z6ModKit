<a id="nikon-ready-source"></a>
# From the movie notice sender to the delayed bit-40 service

**C1.70 PASS; C1.62 decisive regression PASS** for the measured
chain, not for closure in every run. Twelve independent cold guests;
no lower OPEN, extra pause, firmware edit or new reply. Hardware NO-GO.
Parent [matched grid](nikon-stage-grid.md) 567faaf0. Runtime hex addresses
in C1.70 / C1.62 order, master load base 10020000. Evidence: **static**
dispatch and flag operations plus **emulated** execution, not hardware.

## Independent review: identity on the wait path

**Correction to 7396eb67.** The previous checker accepted a synthetic
relocation of the table and flag (+1000 hex, 134A0→144A0) at wake,
ready, both, park or immediate hit. It also accepted a changed table
count. The per-site index check alone was insufficient. Now compare
(base, count, R4, full ID) across the test, kernel result, actually
taken branch and both sides of set/clear where R4 denotes the object;
keep the TCB, setter, stack, GP and return checks. PASS on all six
original waits/source pairs: both full JSON reports byte-identical.
Ten more F25 mutations (sender, tail, setter, response and wake per
build) all rejected. A new object with identical observed identity
between samples remains invisible. The [T-Kernel flag API](https://www.tron.org/wp-content/themes/dp-magjam/pdf/t-kernel_2.0/html_en/synchronzation_and_communication_functions.html)
provides terminology only; the observed test, return and explicit clear
below are Nikon evidence, not an inference from the API.

Across the six guests masks 100+200 account for **81.57–85.26%** of
the certified nested WAIT interiors, not the whole STOP. In both D
and F25 on both builds, ROM8 sees 6→6 **before** either call. Thus
execution of those long waits cannot explain that first failed
transition; their duration is a separate question.

## Who sends 43040109/3?

Prediction: a later sender should move the first helper entry. **Refuted**
for C, D and F25 (31.825). #90's source is the registered **recipient**.
The common path below precedes the difference. Times are RR interval
starts in ms after 31 s, not exact instruction times. Line order breaks
ties. RR identifiers are per guest, not a way to join two guests.

* In the CPU0 dispatch, R4=10 decimal, R5=C1D50150/C1D4D6D0,
  R6=1, R2=1048841F/1048754F, LR=1037383F/10373043 at the flag setter.
  The timer BLX R2 and [tick callback](mipu-avc-frame-identity.md)
  tail path set bit 10 of 0100016F/0100016D. Bind by setter stack,
  object, kernel mutation, sleeping TCB and first actual installation.
  CPU1 outer TCB C2C1FDD8 raises 4000 at callback LR 104888F1/10487A21
  on 0100016E/0100016C, waking movie TCB C2C1FD00 (010000CE).
  The CPU0 current task at a timer callback is **not** necessarily its
  logical origin.
* Movie tests bit 14 in R5 (4000), state byte 1. **10489216/10488346**
  calls 10580B0A/1057B32A with (0,43040109,3). Registered entry
  lookup, tail BX IP at 10580B36/1057B356, recipient 104924F0/10491620
  (43040109,3), same task, SP and original return 1048921B/1048834B.
  It posts 1000 to 01000114. Upper task C2C1D630 (010000A0) consumes
  1000 at 1045AAFA/10459C26 and calls helper 1045C4EE/1045B61A.
* 170 RR 15446→15447→15455→15455→15457: timer 704.425,
  outer 704.456, send/recipient 704.637, store 704.637, consume/helper
  704.737. 162 RR 15462→15467→15471→15475→15475: 704.645,
  704.735, 704.872, 704.935, 704.935. First handoff 0→1; sender to
  recipient is a tail call, not a vCPU switch. SIF/IIP bracket this
  chain at 681.609/714.966, AVC sync 161/162 at 686.336/719.693
  or 688.046/721.403. **No** intervening TP for those kinds. No
  particular frame or interrupt asserted as the cause from a shared rate.

## Where the delay enters

Upper helper waits on 010001A8 bit 2; movie separately delays with
argument 100, resumes, sends 43040108, then enters 10390C62/1038FF4E.
It raises bit **40** of 010001A5 and waits for **10** on 010001A6.
The A5 service branch tests 40 at 103908BE/1038FBAA, sets A6.10 at
103908D6/1038FBC2 (LR 103908DB/1038FBC7). Do not confuse these two
objects, or A6.10 with the timer's earlier 10.

* **C:** delivery task C2C208D0 is already parked on A6.80 inside 42.
  All six waits and deliver precede servicing 40, observed as loop mask
  **1C0**. Movie's wait really parks: call-to-return 53.651–53.689 ms
  (170), 52.840–52.863 (162), overlapping delivery, **not** additive.
* **D/F25:** same task is waiting on A5 mask 1FF; 40 wakes it and is
  handled as **40** before extraction. On 170 the responder sets 10
  before movie tests it: immediate kernel success, no park. On 162
  it sets 10 after movie parks: short real wait, 0.075–0.150 ms for
  call-to-return. The short case is **not** always an instant hit.
* Next movie wait on 01000172/01000170 bit 2 is satisfied by
  C2C1FEB0. Movie then issues 43040101 and signals A8.2 at LR
  104890E7/10488217. Helper exits at 1045C306/1045B432, then value 3,
  ready copy, dequeue and actual CPU0 prepare. Do not equate return
  with publication, or assign the whole interval to runnable CPU1.

| Build/arm | A6.10 test / store | next return | exit / ready 3 | copy / prepare |
|---|---|---:|---|---|
|170 C|801.437 / 854.987|885.137|885.374 / 885.374|894.537 / 894.687|
|170 D|801.437 / 801.387|833.237|833.337 / 833.337|833.737 / 900.587|
|170 F25|801.437 / 801.387|833.437|833.437 / 833.437|833.937 / 834.060|
|162 C|801.382 / 854.185|884.235|884.235 / 884.235|894.335 / 894.385|
|162 D|801.435 / 801.485|833.135|833.235 / 833.235|833.635 / 900.685|
|162 F25|801.435 / 801.485|833.235|833.235 / 833.235|833.735 / 833.885|

## Six waits within one removal → deliver

All 36: TCB C2C208D0 ID 010000DC; flag C2C3ACA8 **010001A6**.
Table slot 1A6, upper tag 0100. Creation builds 01000000 | field<<16
| slot (10110EB8/10110E84); field=0, not a proven monotonic generation
counter. Bind the observed instance by full ID, backing and continuous
sampled queue/TCB identity; invisible deletion/recreation with the same
ID not excluded. All six setters CPU0 C2C1F568 ID 010000C5.
Distinct caller LRs (not inferred by nearest TCB; F25/170 mask 200
has an intervening 8000 setter on the same TCB and a different SP):

| mask | wait LR 170 / 162 | setter LR 170 / 162 |
|---|---|---|
|80|10390249 / 1038F535|1038D6D5 / 1038C9C1|
|20|1039049F / 1038F78B|1038D487 / 1038C773|
|400|103903D3 / 1038F6BF|1038D59F / 1038C88B|
|100|10390367 / 1038F653|1038D53F / 1038C82B|
|200|103902CB / 1038F5B7|1038D0D3 / 1038C3BF|
|40|103906E3 / 1038F9CF|1038D4D1 / 1038C7BD|

1035D398/1035C440: timeout −1, OR=1 (not AND), no automatic clear.
Test at 10111608/101115D4; success path 10111640/1011160C can skip
park 101116A4/10111670. Each nested wait actually parks, state 2;
bits 0 → mask via OR, result slot written on wake, state 1, scheduler
install 1011E80C/1011E7D8, kernel result 0, wrapper returns 1;
**separate** clear via inverted mask returns bits to 0.
The check exports every call, full flags, task, setter, stack-associated
result, WAIT/READY/RUN brackets and non-overlapping budget.

| ms, enclosing window | WAIT | READY | RUN | residual |
|---|---:|---:|---:|---:|
|170 C 54.050|53.262504|0.068736|0.012512|0.706248|
|170 D 54.050|53.027616|0.087504|0.011864|0.923016|
|170 F25 55.350|54.587512|0.100000|0|0.662488|
|162 C 53.550|52.562576|0.121864|0.000008|0.865552|
|162 D 54.975|53.792616|0.150000|0.056568|0.975816|
|162 F25 55.450|54.537504|0.100008|0.062512|0.749976|

Window = first RR start at removal through last RR end at deliver.
WAIT counts only from end of confirmed park slice to start of wake
slice; READY only from end of ready slice to start of first install
slice. RUN counts whole vCPU slices inside an installed task context
(not exclusive task instructions; interrupts possible). Residual
includes edges, execution on the other CPU and unassigned time.
Zero lower bound does not mean no execution. Masks 100 and 200
dominate blocking. Next: identify the actual completion events at
their two setters and the separate exit-to-copy delay.

## Mandatory failed predictor

| Build/arm | removal | deliver / receive | callback 12 | stage 6 / ROM8 | close by 48 |
|---|---:|---|---:|---|---|
|170 C|800.887|854.887 / 854.887|854.887|895.587 / 895.587|32.014237512 s|
|170 D|900.887|954.887 / 954.887|954.887|901.322 / 901.322|FAIL|
|170 F25|825.787|881.087 / 881.087|881.187|834.687 / 834.687|FAIL|
|162 C|800.585|854.085 / 854.085|854.085|895.285 / 895.285|32.013366176 s|
|162 D|901.060|955.985 / 955.985|956.060|901.185 / 901.185|FAIL|
|162 F25|825.685|881.085 / 881.085|881.160|834.685 / 834.685|FAIL|

C: event 11 hex 9→6, 0C 6→8, 10 8→9, 08 9→14 (states decimal).
D/F25: 11 9→6, **08 6→6**, only later 0C 6→8. F25 in both builds:
resume 825.187/825.185 precedes ready copy, yet ROM8 occurs inside
wait 80. Legacy #90 **FAIL** (changed readiness order) retained as a
regression, not an outcome filter. C/D legacy PASS. Independent completion
checks PASS. Only C: MOV structure PASS 150 coded /149 shown, PCM PASS
240240 stereo samples at 48 kHz. D and F25: **close FAIL through 48 s;
MOV and PCM BLOCKED**. Counted AVC ends absent also for C.

## Replay

[Parent setup](nikon-stage-grid.md), same offline #66 read-only build,
same two and five-slot grids. Rebuild source only with
`python3 /tools/relink_nikon_exmcu.py source` (ELF SHA-256
`4ff0c6785265fd55b390a6aa8895ce8245fec1da9f70deb752b36daf8d854bbe`).
Use run_nikon_stage_grid.py once for each arm C/D/31825 and level
waits/source, fresh output per guest, prefixes w/s as in parent.
Compare the same arm only. For each build:

```sh
python3 scripts/check_nikon_ready_source.py "$build" "$root" "$master" > "$private_report"
python3 -m unittest discover -s tests -p test_nikon_ready_source.py
```

All six new parent controls reproduce the old projected logs. All
six pairs match timers, RR boundaries/exits, original trace, GP,
media, DDC and event files. RK and totals are read-only, no new
stop. No observation from a control fills a measured gap.

<!-- research-graph -->
```json
{
  "id": "exp.nikon-ready-source",
  "label": "From the movie notice sender to the delayed bit-40 service",
  "anchor": "nikon-ready-source",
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
    "scripts/check_nikon_ready_source.py",
    "scripts/check_nikon_stage_grid.py",
    "scripts/check_nikon_exmcu_phase.py",
    "scripts/run_nikon_stage_grid.py",
    "scripts/relink_nikon_exmcu.py",
    "scripts/check_nikon_hold_origin.py"
  ],
  "conditions": "Paired cold C/D/31825, 48 s; original early movie traffic, unchanged guest and RR grid.",
  "limits": "RR bounds not instruction timing. No unique physical frame, hardware, allocation epoch or recovery inference.",
  "nodes": [
    {
      "id": "claim.nikon-ready-identity",
      "label": "Six original pairs survive backing and count continuity checks; in D and F25 both long waits begin after ROM8 sees 6 to 6.",
      "hypothesis": "supported",
      "evidence": ["emulated"]
    },
    {
      "id": "claim.nikon-ready-sender",
      "label": "The BL notice sender is in the movie task, not the registered recipient; entry stays common across C/D/F25.",
      "hypothesis": "supported",
      "evidence": [
        "static",
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-ready-delay",
      "label": "A5.40 arrives during the first nested A6 wait in C; delivery services it after 42 rather than before removal.",
      "hypothesis": "supported",
      "evidence": [
        "static",
        "emulated"
      ]
    },
    {
      "id": "claim.nikon-ready-instant",
      "label": "Early A6.10 responses in D and F25 imply an immediate success in both builds.",
      "hypothesis": "refuted",
      "evidence": [
        "emulated"
      ]
    },
    {
      "id": "question.nikon-ready-setters",
      "label": "What causes the two long setter completions and the separate exit-to-copy delay?",
      "hypothesis": "open",
      "evidence": [
        "unverified"
      ]
    }
  ],
  "edges": [
    ["claim.nikon-ready-identity", "depends_on", "claim.nikon-ready-delay"],
    [
      "exp.nikon-ready-source",
      "depends_on",
      "exp.nikon-stage-grid"
    ],
    [
      "claim.nikon-ready-sender",
      "depends_on",
      "question.nikon-stage-source"
    ],
    [
      "claim.nikon-ready-delay",
      "depends_on",
      "claim.nikon-delivery-waits"
    ],
    [
      "claim.nikon-ready-instant",
      "depends_on",
      "claim.nikon-ready-delay"
    ],
    [
      "question.nikon-ready-setters",
      "depends_on",
      "claim.nikon-ready-delay"
    ]
  ]
}
```
