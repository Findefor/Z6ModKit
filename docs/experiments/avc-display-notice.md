# The HDMI subscriber changes 3300, not the profile by itself

17 December 2026 · Z6 II · offline · [prior display slices](avc-profile-state.md#state-method) ·
[observations](avc-display-notice.json).

<a id="notice-question"></a>
## Question and prediction

Does the real subscriber of `42061200` schedule the N-Log rule? If its
changed property is sufficient in this model, the resolver should put
the rule on the worklist **before** a separate record-builder call.
If that property also suffices to select the direct path, the builder
should not reach the fallback. Withhold delivery while keeping the
display edge to separate those effects.

**Both predictions are refuted in these slices.** The handler submits
`3300=1`. The changed packet gives an empty pass. The later builder
now runs a second check, which returns zero. The same fallback as
before can change `1688` even with the notification still queued.
The builder is still called by the host. There is no continuous movie
or evidence of active MIPU banks, N-Log pixels or internal recording.

<a id="notice-method"></a>
## Method and controls

Base `85a9318` plus this change. [Extraction](mipu-avc-frame-identity.md#inputs-and-method).
Stock little-endian ARM/Thumb masters at `10020000`. Addresses are
runtime hex; only the CRT offsets below are file offsets. SHA-256
is checked before execution. Python 3.9.6, Unicorn 2.1.4, macOS arm64.

| Build / master | Bytes / CRT offset | SHA-256 | Nine contrasts |
| --- | --- | --- | --- |
| C1.70 eg1850_mas_01700 | 38,750,138 / `2381C14` | `bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4` | PASS |
| C1.62 eg1850_mas_0162a | 38,637,882 / `23691D4` | `cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b` | PASS, confirmation |

[Original harness](../../scripts/trace_avc_profile_state.py) with
[subscriber extension](../../scripts/trace_display_notice.py). Same
hashed image, first CRT copy, initially zero remaining RAM, lock,
allocation, sleep, resource, display pin and EDID models as the prior
card. Same modeled key 4, status 2, service mask 7, depth and request
inputs. No host write to the subscriber slot, `+2D4`, `3300`, secondary
status, builder output or effective properties. No firmware, board or
controller-table edit. For each case a second clean CPU with the same
instruction probes, but no memory probes, must agree on the timeline,
non-hook results and SHA-256 of all three modeled writable regions.

**Host boundaries, in execution order:**

1. After display initialization, bind the original DeviceState object
   using [the prior bind fragment](avc-stop-pending.md#avc-w8-media-admission),
   execute its first row constructor and original reset selection of
   row zero. Stop before entering that row's task. No complete UI boot.
2. Resolve controller 4 through its ROM getter. Call only that member
   of startup broadcasts 1 and 5 with synthetic 28-byte command records.
   Stop the first after the channel constructor, before microphone and
   speaker subscriptions. Run 5 through registration. Supply individual
   synchronous commands `47` (BatteryErrorBodySyncHook), `4A`
   (ChangeWakeUpSyncHook), `11` (AppFirstStartCompleteSyncHook) through
   the original dispatcher. These are isolated system-controller inputs,
   not an inferred user mode or the full set of companion broadcasts.
3. Run the prior monitor and deliver its original `4206101E` message.
   The registered callback now runs inside the display handler. At the
   queue endpoint record the **new** 28-byte packet. Unless withheld,
   call the stock receiver on that same pointer with all words checked.
   No RTOS timing is modeled. Two further lock/unlock pairs are inert.
4. The post-write endpoint `10100EE0` remains stubbed. Before it, at
   `10100632`, capture the actual one-entry batch. After delivery, pass
   that packet's count and key pointer to the original dependency resolver
   and call the scheduler once. This diagnostic joins the packet directly
   to the resolver; it does **not** implement the normal notification
   fan-out. Sample state before calling the prior `+44` fragment, update
   and scheduler separately. No narrow processor call in this experiment.

<a id="notice-path"></a>
## Subscriber, device and property

`static`, `emulated` · **Supported on both masters.** The callback
translates an asserted/removed report into controller commands `2C/2D`
(Connect/DisconnectDefaultDevice), argument zero. The command rows
select controller 4 alone. Its first device descriptor names HDMI.

| Landmark | C1.70 | C1.62 |
| --- | --- | --- |
| Bind / first constructor call fragment / reset selection / stop | `102017DC / 1020D444 / 1020D4E4 / 1020D3A4` | `102017DC / 1020D416 / 1020D4B6 / 1020D376` |
| Controller / command arrays | `118B5584 / 118B5650` | `1189CCCC / 1189CD98` |
| Controller 4 handler / registration / callback | `1042FA6E / 104DFC08 / 1042FA24` | `1042EB86 / 104DC318 / 1042EB3C` |
| Sync input / queue / receiver | `1020F8E2 / C209FA58 / 102050C8` | `1020F89A / C209CE18 / 102050C8` |
| Guard / state byte store | `1042FAF8 / 1042F7E2` | `1042EC10 / 1042E8FA` |
| Device check / service lookup | `1029AD16 / 1029A95C` | `1029AAEA / 1029A730` |
| Submit 1 / submit 0 / live `3300` | `1042FC22 / 1042FCF4 / C256142C` | `1042ED3A / 1042EE0C / C255E780` |
| Second byte read / RAM | `103F4586 / C23E2BBC` | `103F5CAA / C23DFF1C` |

Before registration `obj+2D0` is null, `+2D4=2`. Command 5 registers
the Thumb pointer, with no immediate report. The later guard observes
battery state 1, wake state 1 or 3, app-complete word 1, controller
enable 1 and display object byte `+1=1` in the admitted cases.
The HDMI state byte advances `0→1→2→3→4` on connect and `4→6→7→1`
on disconnect. The property writes at `10101A8E` are `0→1→0`;
the startup zero-over-zero is separate. Merely seeing `+2D4=1` does
not imply either the controller transition or the write.

**Important default:** the device check receives index 4. In this
partial boot the service root at `C1811E50` is zero. Its lookup
returns zero and the original check retains its default **one**.
This is not evidence that an initialized device service would admit
the same input. It was not replaced by a success stub.

<a id="notice-contrast"></a>
## Separate the two passes

`emulated` · Independent starts, differing from `connected` only as
shown. Default inputs: `47(0),4A(1),11(0)`, four high samples,
prior class-1 EDID, `126D=0,126E=1`. The penultimate column is the
number of entries in the diagnostic **3300-only** pass (— if no
packet), then in the **separately invoked** builder pass.

| Case | Difference | `+2D4` | `3300` | Pass sizes | Final `1688` |
| --- | --- | --- | --- | --- | --- |
| connected | none | 1 | 1 | 0 / 19 | 1 |
| wake3 | `4A(3)` | 1 | 1 | 0 / 19 | 1 |
| queued | withhold controller delivery | 1 | 0 | — / 19 | 1 |
| early | omit `11` | 1 | 0 | — / 19 | 1 |
| battery | `47(1)` | 1 | 0 | — / 19 | 1 |
| wake2 | `4A(2)` | 1 | 0 | — / 19 | 1 |
| depth1 | `126D=1` | 1 | 1 | 0 / 0 | 0 |
| no_request | `126E=0` | 1 | 1 | 0 / 19 | 0 |
| short | only three high samples | 2 | 0 | — / 0 | 0 |

With `3300=1`, the builder actually reads the secondary byte shown
above. It is zero throughout the observed interval, with no write
observed. The second test returns zero; the direct call is not taken.
With `3300=0` this read is skipped. Both reach the same fallback with
argument 3. Only a later gate change adds `40000113` here. Repeating
the high input gives no new packet or rule. In the first six cases
removal returns the profile to zero after the separate builder;
only the first two have a reverse `3300` packet. Its pass too is empty.

<a id="notice-limits"></a>
## Limits and replay

`unverified` · Find the initialized device-service backing and producer
of the secondary byte. Follow the actual post-write consumer and record
builder trigger on the same job. The absence of that link here is not
a negative result about a complete boot. The [pixel and movie criteria](avc-profile-state.md#state-limits)
and hardware NO-GO are unchanged.

```sh
python3 -B scripts/check_display_notice.py
python3 -B -m unittest discover -s tests -p test_display_notice.py
python3 -B scripts/check_display_notice.py --master-170 "$master170" --master-162 "$master162"
python3 -B scripts/check_avc_profile_state.py --master-170 "$master170" --master-162 "$master162" --guests "$out"
```

Omit either master for public observations of that build. Use `--json`
to print checked observations. [Checker](../../scripts/check_display_notice.py)
and [negative controls](../../tests/test_display_notice.py). Prior shared
harness regression: PASS on both masters and on the two existing C1.70
guest traces; host exits remain FAIL after the endpoint. No new board run.

<details>
<summary>Evidence graph — display subscriber and the second test</summary>

<!-- research-graph -->
```json
{
  "id":"exp.avc-display-notice",
  "label":"Stock HDMI subscriber and a separate 3300-only dependency pass",
  "anchor":"notice-question",
  "runs":{
    "C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},
    "C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}
  },
  "scripts":["scripts/check_display_notice.py","scripts/trace_display_notice.py","scripts/check_avc_profile_state.py","scripts/trace_avc_profile_state.py","scripts/check_w8_selector.py","scripts/check_w8_selector_input.py","scripts/run_w8_selector.py","scripts/run_w8_selector_input.py","scripts/run_w8_full_movie.py"],
  "conditions":"Synthetic startup and synchronous commands, display input, queue turns and explicit packet/record joins. Stock reset row zero, null device service.",
  "limits":"No real task scheduling, initialized device-service response, automatic record trigger, live bank, pixel or hardware inference.",
  "nodes":[
    {"id":"condition.avc-display-joins","label":"A null service yields default admission. The host forwards the actual packet to the resolver and separately starts the builder.","anchor":"notice-method"},
    {"id":"object.avc-display-subscriber","label":"Stock 42061200 callback registered by Initialize2nd","anchor":"notice-path","space":"runtime-code","addresses":{"C1.70":"0x1042FA24","C1.62":"0x1042EB3C"}},
    {"id":"object.avc-display-second","label":"Second builder test after 3300=1","anchor":"notice-path","space":"runtime-ram","addresses":{"C1.70":"0xC23E2BBC","C1.62":"0xC23DFF1C"}},
    {"id":"claim.avc-display-notice","label":"The registered subscriber queues 2C/2D. Under the tested guard and default service response the HDMI controller changes 3300 to 1 then 0.","anchor":"notice-path","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.avc-display-alone","label":"The actual 3300 packet alone queues the profile rule in the isolated resolver pass.","anchor":"notice-contrast","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.avc-display-fallback","label":"With 3300=1 the second byte is read as zero and execution still reaches fallback. With 3300=0 the read is skipped.","anchor":"notice-contrast","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"question.avc-display-service","label":"Which initialized service, byte producer and real consumer connect this report to a builder turn?","anchor":"notice-limits","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.avc-display-notice","depends_on","exp.avc-profile-state"],
    ["claim.avc-display-notice","depends_on","question.avc-profile-continuous"],
    ["claim.avc-display-notice","depends_on","object.avc-display-subscriber"],
    ["claim.avc-display-notice","limited_by","condition.avc-display-joins"],
    ["claim.avc-display-alone","depends_on","claim.avc-display-notice"],
    ["claim.avc-display-alone","limited_by","condition.avc-display-joins"],
    ["claim.avc-display-fallback","depends_on","object.avc-display-second"],
    ["claim.avc-display-fallback","depends_on","claim.avc-display-notice"],
    ["question.avc-display-service","depends_on","claim.avc-display-fallback"],
    ["question.avc-display-service","depends_on","claim.avc-display-alone"]
  ]
}
```

</details>
