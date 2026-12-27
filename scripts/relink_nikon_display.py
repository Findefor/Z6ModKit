"""Read-only display, state change and publication witnesses on the cadence observer."""
from unittest.mock import patch

import nikon_display_events as events
import nikon_display_packets as packets
import relink_nikon_cadence as cadence

EXPECTED = '644328271cda0595b41c49b17335784e75b1dc4f4323935fcec38393d781dd54'
# Worker, early output switch, current/next output mode, lane RPC and VIC lookup.
# These are independently decoded EG1850 Thumb ranges, not offsets in a file.
WINDOWS = (
    ((0x10543c1a, 0x10543e76), (0x1054297e, 0x10542aae),
     (0x1063489e, 0x10634928), (0x10634faa, 0x10635062),
     (0x10636256, 0x106363bc), (0x103f04c2, 0x103f04e2),
     (0x1031fc2a, 0x1031fc7c), (0x10356350, 0x1035639c),
     (0x1063a38e, 0x1063a3b4)),
    ((0x105400a2, 0x105402fe), (0x1053ee06, 0x1053ef36),
     (0x10638e2e, 0x10638eb8), (0x10639530, 0x106395e8),
     (0x1063a77e, 0x1063a8e4), (0x103f1be6, 0x103f1c06),
     (0x1031f2b6, 0x1031f308), (0x10355414, 0x10355460),
     (0x1063e8b6, 0x1063e8dc)),
)


def relink():
    probe = cadence.probe
    thumb, data = packets.probes()
    dispatch, app = events.probes()
    arm = events.arm_calls()
    calls, edit = probe.calls, probe.edit
    # Keep the cadence snapshots unchanged. The two new helper namespaces
    # must be decoded before the high bit is stripped by the old observer.
    def insert(buf, old, new):
        if old.startswith(b'    switch (dc->pc_curr)'):
            pos = b'    if (!emu_spin_yield_insn_at(dc, pc, insn)) {'
            buf = edit(buf, pos, arm+pos)
        if old == b'    switch (site) {':
            new = data+app+new
        return edit(buf, old, new)
    intervals = tuple(a+b for a, b in zip(WINDOWS, cadence.WINDOWS))
    with patch.multiple(cadence, EXPECTED=EXPECTED, WINDOWS=intervals), \
         patch.multiple(probe, edit=insert, calls=lambda: thumb+dispatch+calls()):
        cadence.relink()


if __name__ == '__main__':
    relink()
