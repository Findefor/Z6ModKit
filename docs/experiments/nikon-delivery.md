<a id="nikon-delivery"></a>
# Can a stock N-Log setup feed actual bytes to the modeled AVC inlet?

**C1.70 PASS · C1.62 verification PASS** for one conditional model IDR
per arm. **Not a successful user REC.** The stock code now selects the
RGB source and its own W8 and W1 objects, runs the completion worker,
and programs the same W1 pair the pinned AVC model reads. It neither
enables N-Log recording nor proves a physical DMA. Hardware NO-GO.

## Test and boundary

[Previously](nikon-route-scope.md) a static W8 and direct callback
produced matching commands without pixels. If that hid an incompatible
source, the real queue, worker, plane bytes or programmed pair should
diverge. If tone reaches the inlet, matching actual RAW should yield
different reads and decoded bytes even for N-Log vs HLG.

Each arm is a separate lower-service replay on **one CPU instance**
with an unmodified, hash-checked EG master (base 10020000h; runtime
Thumb addresses below, subtract the base for file offsets). Run the
effective HDMI 10 FHD STANDARD snapshot, serializer, resource 1A,
four-slot requests, MIPU and AUX tasks, IIP IRQs, node 77, encoder
service, one 15-sample group and guest MOV writer. This joins bounded
execution windows, **not** an unbroken boot. No cold pixel data enters
the replay. No phase, exposure or object is taken from a different
arm to complete a missing event.

* Supplied: modeled sink and properties, output request, calibration
  inputs, synthetic heap/backing and locks, lower OPEN (1,2,0), phase-3
  arm input, frame and graph construction windows, task turns, timer
  callbacks and storage service boundaries. The snapshot uses +AC=4,
  not the active recording state from the cold tests. No upper approval
  or whole scheduler. The frame eligibility branch is executed; an
  omitted release task is not evidence that an object lives this long
  in a boot. No retain, release suppression hook or address repair.
* Stock: saved STANDARD and output selection, serializer +1508/+1552
  (relative to CFG), modes 7/21/25 and job 9; per-arm config, acquisition,
  list copies, request/control stores and enqueue. The worker starts
  from its own parked context. No host call to the node-77 callback.
* Device behavior: the [fixed source](https://github.com/abaeyens/qemu-expeed/tree/663416a2eebf9ea67c6e4fd3bfe5e05606525975/qemu)
  and the repository's existing phase-Y, chroma and scheduled-row
  IIP controls. MIPU, IIP and H.264 arithmetic and synthetic timing
  are **not** original EXPEED execution. The retained LV shortcut is
  disconnected before IIP. The host checks a closed file, not a remux.

## From selector to bus

| Landmark | C1.70 | C1.62 |
|---|---|---|
| Refresh setup / frame routine | 1026464A / 102686B6 | 1026450E / 1026857A |
| RGB initialization / stop after producer | 10362802 / 103628F6 | 10361D2A / 10361E1E |
| RGB chooser / actual upload store | 1036DD70 / 1036EBD2 | 1036D574 / 1036E3D6 |
| N-Log first array | 11C164AE | 11BFDB1E |
| W8 queued BLX / callback with Thumb bit | 102CE544 / 102CD759 | 102CE190 / 102CD3A5 |
| Static copy (must not run) | 10264D76 | 10264C3A |
| Node 77 submit BL | 1026B232 | 1026B0F6 |

Observe handler +7/+8/+9 = 1/0/0 after the original setup. Stop the
frame preparation **after** the RGB producer; attempting a full return
on C1.70 reaches a missing auxiliary table (10362C44, read at 2).
Do not invent it. A separate original request slice points +35C at
CFG+93C and +360 at argument+21C. The worker invokes the chooser six
times from those records. All **618** aligned RGB stores, 205 halfwords
plus padding per window, agree with the buffer and the ROM. No host
table installation. Verify the register windows again before each tick.

Against independent [FE55](nikon-live-color.md) headers, compare 15
windows: RGGB gains/offsets, tone offset, two matrices, weights, six
RGB and four gain curves. N-Log and HLG each match their own 15/15.
Off matches 12/15: serialized +52=1 selects ordinary source 2 in
the three secondary windows instead of cold source 1. Do not claim a
full Off register match. The model uses the three primary windows.
RGGB Q8 884/512/512/684, pre −1008, post 300 and tone offset 270 are
common **inputs**, not reconstructed AE. Matrices and curves are
checked outputs. N-Log vs HLG differs in all six RGB and both Y2C
tables, **not** in either matrix or Y2Y gain. In the pin Y2C scales
Cb/Cr only. Thus luma distinguishes tone; chroma is not an RGB-only test.

Generate a chart with every RAW12 grey code and color patches at
runtime. FE exposure is 1.00 to 0.86 in hundredths, not the camera's
exposure law. Verify the complete packed FE writes against independent
packing and every ordered model transaction. The first job writes and
reads RAW, including a separate retained develop; tick one uses that
same generation. Later ticks change the FE key. Four mirrors carry
the same input; reads use mirror zero. There are 15 distinct actual RAW
hashes, **15/15 matched across all three arms per build**, and 15
distinct W1 Y hashes per arm. Every corresponding W8 and W1 plane
differs between arms. No future image is used to choose a source.

## Ownership and the two orders

The first four distinct acquired +94 objects are copied into both
MIPU and IIP requests via nonempty queues. At each assignment match
the actual +90 pop by pool, object, callback and 68h-byte destination;
check the frame, request, scheduled source, card slot and descriptor.
Same backing is **not** identity: objects 1 and 3 use FD861800 in this
fixture. The pin rewrites **both** W8 backings per tick. It never raises
the [MIPU refill bit](avc-stop-pending.md#avc-w8-refill): +8C stays
clear. After the first quartet, +90 continues but +70 accumulates
12 pending descriptors. Thus the later rows prove model byte flow
and IIP publication, **not** a new stock MIPU descriptor lease.
The first 12 assignments are the test; three more close one native GOP.
Four quartets are allocated and copied to IIP; the sixteenth entry is
not submitted, encoded, or counted as a read.

On each of 15 inputs the 3024-pitch W8 has 2014 active byte samples
per row; the pin leaves 1010 bytes untouched. IIP performs 1,080 Y and
540 C read/write pairs (3,240 transactions) into the acquired 1920-pitch
W1. Validate both complete active planes and poisoned padding. The
consumer reads a byte prefix, **not a demonstrated 12→8 conversion**.
The IIP status is 7BCh or every fourth tick 7FCh. The IRQ wakes the
parked worker with bit 02000000h; refills alternate 1/0/1. This is
separate from MIPU status 1000h and from the AVC bank notifications.

* Submits 1–5: zero register stores. At six: 178 stores including six
  indexed pairs. The first program matches across arms. Invert ordered
  +438/+43C stores against distinct actual W1 Y/C pairs; do not infer
  the mapping from POC. Observed **3,1,2,6,4,5,9,7,8,12,10,11**;
  closing tail **15,13,14**. The first 12 agree with the preregistered
  prediction. Input-bank IRQ statuses 11080h/21080h alternate at coded
  3/6/9/12/15. The next three pairs appear at starts 4/7/10, not on
  every output. The IRQ worker drains each result; this is not evidence
  of physical last use.
* At coded 1, model DMA reads assignment **3**, slot 20032DF8,
  descriptor +18h, Y CE673000 (2,073,600 bytes), C CE872E00
  (1,036,800). N-Log SHA-256 prefixes: RAW 380426a7aa21, Y
  b44e690376c0, C 3a76d5ee4bb1, VCL-bearing AU 2f1bd4cae7ec.
  The read observer runs inside the pinned device DMA. It sees only
  finished assignments. Check full hashes, unique nonoverlapping W1
  ranges, no CPU stores in the aperture and no other device transfers
  into those planes before read. W8 has already advanced; W1 has not.
  No claim of newest-RAW consumption.
* Parse the entire I_PCM IDR and 14 all-skip P slices. No other input
  read. Stock writer sample bytes reconstruct every AU. POC advances
  0,2,…,28 in coded order. DTS begins at −1001 ticks; CTTS repeats
  3003/0/0, edit starts at 1001, time base 1/30000. PTS sorting gives
  assignment ordinals 1…15, **not** 15 distinct images. Check all
  packets by ffprobe and all 15 decoded frames by FFmpeg. Each equals
  assignment 3 after planar chroma separation, one unique picture.

<a id="delivery-time"></a>
### Does PTS sorting describe the actual decoder sequence?

**No.** On all six files, ffprobe 4.4-tessus with
`-show_entries frame=pts,pkt_pts,pkt_pos,best_effort_timestamp,pict_type:packet=pts,dts,pos`
gives 15 unique packet positions. Decoded pkt_pos maps to coded samples
**1…15**, not PTS-sorted order. Every reported pts or pkt_pts agrees
with the corresponding packet (this build reports pkt_pts only).
Packet DTS starts −1001,0,1001 and is monotonic. Decoded packet PTS
starts **2002,0,1001**; best-effort starts **2002,1001,2002**. The
writer's reorder metadata does not match an IDR followed by P skips
with strictly increasing POC. Do not equate theoretical presentation
order with player behavior.

Strict FFmpeg 6.0 `-v error -xerror -i INPUT -map 0:v:0 -fps_mode passthrough -pix_fmt yuv420p -f framehash -hash sha256 pipe:1`
**FAIL 6/6**, non-monotone **output** DTS 2→1. This is not a failure
of input packet DTS. Add `-vf settb=1001/30000,setpts=N` for the
pixel-only output pipe as in the [byte validator](../../scripts/verify_movie_file.py):
15 hashes, one unique per file, **PASS 6/6**. No MOV rewrite. A pixel
PASS must not imply a native-timestamp PASS.

## Tonal survival, not a camera calibration

Values below are identical on both builds. At unity exposure, take
one Y per Bayer cell for grey inputs 0…4095. The plateau columns are
the first code differing from the low endpoint and the first code of
the final high plateau; they do not prove physical clipping. No negative
steps. IDR #3 uses 0.98, not unity; its original chart index is not
the effective FE code. The file hashes below are SHA-256 prefixes.

| Arm | Y range / distinct | Plateau boundaries | IDR range / distinct | MOV / decoded image |
|---|---|---|---|---|
| Off | 0–255 / 256 | 250 / 3630 | 0–255 / 256 | ca37505d4e12 / c33f3ddc9bbd |
| N-Log | 32–250 / 200 | 249 / 3958 | 32–250 / 200 | 2d7b6bc5d9ca / 6911598d18e1 |
| HLG | 1–253 / 205 | 248 / 3628 | 1–253 / 205 | a8d966e1f58f / 20a43e1755cf |

At black 252 plus 8/16/32/64/128/256/512/1024/2048, N-Log unity
Y is 60/70/85/105/129/154/180/206/233. The last five steps give
24/25/26/26/27 codes per doubling. At the same chart indices the
decoded IDR gives 60/70/84/104/128/154/179/206/232. Useful log-like
separation survives in **eight-bit model luma**, with many collisions.
[Nikon v1.0.0 §2](https://download.nikonimglib.com/archive4/WWuOR00CGNjC04dNyIW74y9tBN58/N-Log_Specification_%28En%2901.pdf)
uses a cube-root toe then 150 ln(x)+619; the high branch has
150 ln(2)/4 ≈ 26 codes per stop after a nominal divide by four.
For 18% × 2^EV, EV −5…+4, that reference rounded to eight bits is
38/43/50/61/75/93/116/142/168/194. This is a scale comparison, not
an official 8-bit encoding, reflectance fit or colorimetric match.

## Reproduction and attempts to falsify

Use the [stock masters](mipu-avc-frame-identity.md#inputs-and-method),
the local model pin above, compiler, FFmpeg and the matching
[private FE55 captures](nikon-live-color.md). Prefixes below precede
off, nlog and hlg directories. Omit --out for a temporary replay;
otherwise use a new private directory. Only 6000h header bytes per
capture are read and hash-checked. No external capture is required
for the public tests.

~~~sh
.venv/bin/python scripts/check_nikon_delivery.py C1.70 "$M170" "$LIVE/live170" --out work/check170
.venv/bin/python scripts/check_nikon_delivery.py C1.62 "$M162" "$LIVE/live162" --out work/check162
.venv/bin/python -m unittest discover -s tests -p test_nikon_delivery.py
~~~

Both builds: withhold the first IIP tick after the unrelated START
IRQ → worker still parked, no callback. Omit phase arm → W1 written
and worker reaches callback but no submit. Leave lower service closed
→ both planes written, submit returns zero. All leave the queue empty.
On the private reports reject 25 mutations per build: for each plane,
wrong generation with equal bytes, a last-byte overlap, missing read
and same-address Off or HLG read (10); substitute previous RAW in
each HLG row, wrapping at row 1 (15). These are evidence controls,
not writes to real frames. The public tests also cover an observer
masquerading as a read, incomplete transfers and aliased slots.

See the [independent rotation](nikon-codec-order.md),
[nonexclusive command field](nikon-iip-nibble.md) and
[separate guest state](nikon-rec-state.md). What defers the
effective profile until after STOP? A longer
run with this encoder cannot establish more than IDR-only consumption
within the group. Retain the [boot lifetime](nikon-fence.md) and
[strict ordering](nikon-command-order.md) gates.

<details>
<summary>Evidence graph</summary>

<!-- research-graph -->
```json
{
  "id":"exp.nikon-delivery",
  "label":"Conditional FHD30 native color setup and node 77 through a measured W1 model IDR",
  "anchor":"nikon-delivery",
  "runs":{"C1.70":{"module":"eg1850_mas_01700","sha256":"bb83613121f843d65101da936d942acdc513d86dbd3abc26259d0d870d03f5d4","status":"PASS"},"C1.62":{"module":"eg1850_mas_0162a","sha256":"cc0ca6e2584bc28f7cf3ebf7771b3e6222a377d72c52019ac1535b5d2154679b","status":"PASS"}},
  "scripts":["scripts/check_nikon_delivery.py","scripts/check_nikon_route_scope.py","scripts/check_nikon_rgb_route.py","scripts/avc_producer_config.py","scripts/avc_producer_stream.py","scripts/avc_w8_owner.py","scripts/avc_w8_mipu.py","scripts/check_nikon_tone.py","scripts/check_nikon_mipu.py","scripts/check_nikon_ramp.py","scripts/check_nikon_wide.py","scripts/check_avc_pixels.py","scripts/avc_pixel_planes.py","scripts/avc_pixel_request.py","scripts/avc_pixel_model.py","scripts/movie_iip_model.py","scripts/verify_movie_file.py","scripts/check_nlog_tables.py"],
  "conditions":"Separate lower HDMI 10 Off, N-Log and HLG sessions, same analytical scene, equal measured inputs per assignment, explicit OPEN, phase, task and hardware stimuli.",
  "limits":"No upper REC. First four descriptors join both queues; no MIPU refill. Both W8 backings refreshed by the model. Only IDR reads. Physical precision, compatibility and lifetime open.",
  "nodes":[
    {"id":"object.nikon-delivery-refresh","label":"Frame refresh entry in the RGB production slice","space":"runtime-code","addresses":{"C1.70":"0x102686B6","C1.62":"0x1026857A"}},
    {"id":"claim.nikon-delivery-setup","label":"The original refresh and worker paths deliver all six N-Log ROM windows to MIPU and queued objects to job 9 without a static source.","evidence":["static","emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-delivery-order","label":"The first 12 acquired pairs reach indexed commands in 312 645 978 12-10-11 order, not a measured read order.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-delivery-read","label":"The existing model reads assignment 3 Y and C and the closed guest MOV decodes to that image. Matched RAW gives distinct Off, N-Log and HLG reads.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"claim.nikon-delivery-all","label":"Each of the 15 indexed pairs is actually read by the pinned H.264 model.","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-delivery-time","label":"The model IDR and P skips decode in PTS-sorted order under the guest writer timing.","anchor":"delivery-time","evidence":["emulated"],"hypothesis":"refuted"},
    {"id":"claim.nikon-delivery-tone","label":"A monotone 200-level N-Log model grey sweep survives into the eight-bit IDR with near-constant highlight increments per stop.","evidence":["emulated"],"hypothesis":"supported"},
    {"id":"condition.nikon-delivery-slice","label":"Explicit lower service and phase; no complete REC, release scheduling or physical codec; model mirrors W8 and consumes just one W1 pair."},
    {"id":"question.nikon-delivery-boot","label":"Can an admitted boot keep this tone and deliver a live native pair before its first overwrite?","evidence":["unverified"],"hypothesis":"open"}
  ],
  "edges":[
    ["exp.nikon-delivery","depends_on","claim.nikon-route-quartet"],
    ["exp.nikon-delivery","depends_on","claim.nikon-live-color-raw"],
    ["exp.nikon-delivery","depends_on","claim.nikon-mipu"],
    ["exp.nikon-delivery","depends_on","claim.avc-w8-event"],
    ["claim.nikon-delivery-setup","depends_on","object.nikon-delivery-refresh"],
    ["claim.nikon-delivery-setup","limited_by","condition.nikon-delivery-slice"],
    ["claim.nikon-delivery-order","depends_on","claim.nikon-codec-rotation"],
    ["claim.nikon-delivery-order","depends_on","claim.nikon-route-commands"],
    ["claim.nikon-delivery-order","depends_on","claim.nikon-delivery-setup"],
    ["claim.nikon-delivery-read","depends_on","claim.nikon-delivery-order"],
    ["claim.nikon-delivery-read","limited_by","condition.nikon-delivery-slice"],
    ["claim.nikon-delivery-all","depends_on","claim.nikon-delivery-read"],
    ["claim.nikon-delivery-time","depends_on","claim.nikon-delivery-order"],
    ["claim.nikon-delivery-time","depends_on","claim.nikon-delivery-all"],
    ["claim.nikon-delivery-tone","depends_on","claim.nikon-ramp"],
    ["claim.nikon-delivery-tone","depends_on","claim.nikon-delivery-read"],
    ["question.nikon-delivery-boot","depends_on","claim.nikon-rec-state-overlap"],
    ["question.nikon-delivery-boot","depends_on","question.nikon-rec-state-worker"],
    ["question.nikon-delivery-boot","depends_on","question.nikon-iip-nibble-quantization"],
    ["question.nikon-delivery-boot","depends_on","claim.nikon-fence-release"],
    ["question.nikon-delivery-boot","depends_on","claim.nikon-delivery-read"]
  ]
}
```

</details>
