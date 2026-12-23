# Live recording: external comparison, 2026-12-23 UTC

Read-only discovery, **not** a dependency update. Cross-checked the repositories in
[the earlier register](external.json) plus repository searches for EXPEED 6,
Nikon Z6II video, Nikon Z7II, Nikon Z30 N-log and qemu-expeed forks. First
30 results/query; sampled default heads, up to 50 branches and eight recent
PRs and issue-feed items per selected repository (includes PRs). No claim
of exhaustiveness. Deltas refer to default branches against that register,
not to the executable pin. Links identify the exact revisions. Related
devices, code paths and issue reports below are candidates, not Z6 II results.

| Reference / branch | License at review | Transfer test and limit |
|---|---|---|
| [abaeyens/qemu-expeed](https://github.com/abaeyens/qemu-expeed/tree/a1c3a4c17bb431e17543b1fd88cc19e0c400c82d) · main <br> <code>a1c3a4c17bb431e17543b1fd88cc19e0c400c82d</code> | GPL-2.0 | +1 vs register, button documentation. Keep 663416a2; compare sensor and IIP hashes before any A/B. |
| [JKWTCN/z7ii-extensions](https://github.com/JKWTCN/z7ii-extensions/blob/b613dc27e658a320467a0c33f255585796117fdb/docs/flexible-color.md) · main <br> <code>b613dc27e658a320467a0c33f255585796117fdb</code> | MIT | +22. Z7 II Flexible Color photo presets/preview: separate selected state from applied tables; require Z6 II movie pixels before transfer. |
| [WonderLantern/wonder-lantern-z30](https://github.com/WonderLantern/wonder-lantern-z30/blob/697a78ae84cd15fad2ec020029276a05dbf788d1/docs/nlog-z6-comparison.md) · main <br> <code>697a78ae84cd15fad2ec020029276a05dbf788d1</code> | MIT for this document; exceptions in LICENSE | +43. Z6/Z30 negative comparisons and changed interpretation: sample at START as well as preview; require Z6 II ROM + current output, not flags or a reported third-party result. |
| [xioi/z6iifw_patch](https://github.com/xioi/z6iifw_patch/blob/61fdd6b95af4cf676ce8ad9d8e99bc5cc344f5b8/docs/raw-video.md) · master <br> <code>61fdd6b95af4cf676ce8ad9d8e99bc5cc344f5b8</code> | MIT | +113. ZRV v13 frame ordinals and exposure metadata are useful controls, not evidence for the Nikon AVC input. Bind FE time, exposure and plane hashes separately. |
| [Miku-Z/z30-direct-isp-tool](https://github.com/Miku-Z/z30-direct-isp-tool/tree/dde61cdd8f3927fcf007986efe76509c3c25cd0f) · main <br> <code>dde61cdd8f3927fcf007986efe76509c3c25cd0f</code> | MIT root; check per-file terms | +1. White-box Flexible Color candidate only. Would need matched RAW and independently measured Z6 II movie matrices. |
| [FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg/blob/dfcf3ed575c58cecdbe01bdc9c3f96dc5d77c734/libavcodec/libx264.c) · master <br> <code>dfcf3ed575c58cecdbe01bdc9c3f96dc5d77c734</code> | LGPL-2.1+ base; GPL build with x264 | Verify pixel descriptor depth and I420 high-depth handoff, not just container labels. Check SPS and decoded planes on the actual pinned encoder. |
| [mirror/x264](https://github.com/mirror/x264/blob/c24e06c2e184345ceb33eb20a15d1024d9fd3497/x264.h) · master <br> <code>c24e06c2e184345ceb33eb20a15d1024d9fd3497</code> | GPL-2.0 | High-depth CSP flag and plane strides: compare exact input words to lossless samples. Mirror, not evidence of latest upstream. |
| [lemenkov/libyuv](https://github.com/lemenkov/libyuv/blob/cb0dd29dd2203c27fa91d87dadee38106deb2c6f/docs/formats.md) · main <br> <code>cb0dd29dd2203c27fa91d87dadee38106deb2c6f</code> | BSD-3-Clause | I010 vs P010: distinguish planar low bits from interleaved high bits; neither identifies physical W8 packing. Mirror. |
| [Mitsugoshi/z7ii-qemu](https://github.com/Mitsugoshi/z7ii-qemu/tree/4128705d02c0a875604f001c2edd9259d68080c5) · main <br> <code>4128705d02c0a875604f001c2edd9259d68080c5</code> | GPL-2.0 | Related menu/boot model. A menu is not an output witness; compare Z6 II callback timing first. |
| [the-rectifier/qemu-expeed](https://github.com/the-rectifier/qemu-expeed/tree/dc88190b2b84f0f064856fba57a38ce4240ce70c) · dev <br> <code>dc88190b2b84f0f064856fba57a38ce4240ce70c</code> | GPL-2.0 | Local build alternative, not substituted for the pinned guest. Would need identical cold-guest ledgers. |
| [Miku-Z/z30-direct-isp-exp](https://github.com/Miku-Z/z30-direct-isp-exp/tree/4b1127b907610ec8b6d74f490b9f460b4db55368) · main <br> <code>4b1127b907610ec8b6d74f490b9f460b4db55368</code> | no license identified | Archived ISP comparisons: investigate rounding on same-RAW controls; no code imported. |
| [nightglasses/z7ii-qemu](https://github.com/nightglasses/z7ii-qemu/tree/baa8aa78e7d36dcec20c7c08b8c6b092840eafce) · main <br> <code>baa8aa78e7d36dcec20c7c08b8c6b092840eafce</code> | no license identified | Related model only. Require a Z6 II paired replay; no camera or protocol work. |

Branch/issue checks: WonderLantern [experimental](https://github.com/WonderLantern/wonder-lantern-z30/tree/d7bfb2dc60e3892d7b792d513c4ee6f6a4d3ef57)
is distinct from main. [Issue 103](https://github.com/WonderLantern/wonder-lantern-z30/issues/103)
suggests testing boundaries rather than uniform patches alone. Z7 II
[PR 35](https://github.com/JKWTCN/z7ii-extensions/pull/35) concerns packaging/tooling;
xioi [PR 6](https://github.com/xioi/z6iifw_patch/pull/6) concerns EI timing.
Neither substitutes for a current-RAW-to-sample witness. No newer admission
or guest MOV proof was established from the screened material.

Nikon's [Z 7II / Z 6II guide, p. 7](https://download.nikonimglib.com/archive4/ukAb9004pw1h04T6YWl79NI89Y45/Z7IIZ6II_TG_N-Log_En%28Gr%2901.pdf#page=7)
and [HDMI manual](https://onlinemanual.nikonimglib.com/z7II_z6II/en/11_connecting_to_computers_and_hdmi_devices_02.html)
document external N-Log, not internal card capture. The
[transfer specification and existing comparison](../experiments/nikon-color-fidelity.md)
are distinct from the emulator's register-derived color. Nikon copyright;
no vendor data redistributed. Software control: [FFmpeg wrapper](https://ffmpeg.org/doxygen/trunk/libx264_8c_source.html);
the revision in the table is a review reference, not the version in the guest.
No new model or codec version entered the experiment.
