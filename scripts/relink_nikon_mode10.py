"""Add passive mode 10 color and dispatcher witnesses to the Stage 39 cold observer."""
import sys
from unittest.mock import patch

import relink_nikon_routes as routes

PHASE = (0x1031624c, 0x1031627a, 0x1031627e, 0x10315624, 0x10319988, 0x103199a2, 0x103199a4,
         0x103195ae, 0x103195b2, 0x103199cc, 0x103199ce, 0x10320c70)
COLOR = ((0x102d4bdc, 0x103628a8, 0x103628b0, 0x103628b4, 0x10266012),
         (0x102d4828, 0x10361dd0, 0x10361dd8, 0x10361ddc, 0x10265ed6))
MANAGER = ((), (0x103d211a, 0x103d2210, 0x103d2220, 0x103d22fe, 0x103d230c, 0x103d24ba))
POINTS = tuple(tuple(p-0x974*i for p in PHASE)+COLOR[i]+MANAGER[i] for i in range(2))
EXPECTED = {'source': 'fc8f821c9612f7bc29e79b8e53e47402a2c077e29bb485b531f1d7a25baab009', 'source32': '29422f85e2f9b386d11b59ab0ebdf677941969ec2a0d63b1a3f1f8a8d05b6676'}

# No extra debugger stops, guest calls, writes or clock reads. The existing
# TP and DDC ledgers bracket the new registers and RAM reads.
SAMPLES = br'''
        {
            uint32_t cb = older ? 0x10319005 : 0x10319979;
            uint32_t gate = older ? 0xc1864344 : 0xc18647bc;
            if (site == 0x1031627a || site == 0x10315906) {
                if (stack[0] == cb) {
                    fprintf(stderr, "PH40 put %x %x %x %x %x\n", r[0], r[1], r[2], RD(r[1]+8), RD(r[13]+0x6c));
                }
            } else if (site == 0x10315624 || site == 0x10314cb0) {
                if (r[1] == cb) {
                    fprintf(stderr, "PH40 get %x %x %x %x\n", r[0], r[1], RD(r[0]+8), RD(d+0x10));
                }
            } else if (site == 0x102686b6 || site == 0x1026857a ||
                       site == 0x103217f2 || site == 0x10320e7e) {
                bool ref = site == 0x102686b6 || site == 0x1026857a;
                uint32_t frame = ref ? RD(r[0]+12) : r[4];
                uint32_t linked = RD(frame+0x144);
                fprintf(stderr, "MC40 %s %x %x %x %x %x %x %x %x %x %x %x %x",
                        ref ? "refresh" : "factory", frame, RD(frame), RD(frame+13)&255,
                        linked, RD(linked+0xac), RD(linked+0x46c), RD(linked+0x1508)&255,
                        RD(linked+0x1552)&255, RD(gate+7), RD(frame+0x270),
                        ref ? RD(r[0]+4) : 0, RD(d+0x10));
                decision_bytes(cpu, linked+0x4f0, 0x20);
                fputc('\n', stderr);
            } else if (site == 0x102d4bdc || site == 0x102d4828) {
                fprintf(stderr, "MC40 job %x %x %x %x %x %x",
                        r[4], RD(r[4]+0x148), RD(r[4]), RD(RD(r[4])+0x7e)&255,
                        RD(r[4]+0xd4), RD(r[5]+0x18));
                decision_bytes(cpu, RD(r[4]+0x148), 0x14);
                fputc('\n', stderr);
            } else if (site == 0x103628b4 || site == 0x10361ddc) {
                uint32_t s = RD(r[4]+0x28);
                fprintf(stderr, "MC40 rgb %x %x %x %x %x %x %x",
                        r[4], s, RD(s+8)&255, RD(s+0x52)&255, RD(r[4]+0x14),
                        RD(r[4]+0x18), RD(r[4]+0x3dc4));
                decision_bytes(cpu, r[4]+0x3da0, 64);
                fputc('\n', stderr);
            }
        }
'''


# 103217F2 is a comparator instruction on the older build, not a frame.
# Preserve the exact C1.70 observers; use the build-specific factory only on C1.62.
EXPECTED['source162'] = 'fc3b71895c71e7d019e80d727dafe53397a5a8248ab0fdc1dcd1817c898e9d60'


def samples(arm):
    if arm == 'source162':
        return routes.display.cadence.probe.edit(
            SAMPLES, b'site == 0x103217f2 || site == 0x10320e7e', b'older && site == 0x10320e7e')
    return SAMPLES


def build(arm):
    probe = routes.display.cadence.probe
    points = tuple(a+b for a, b in zip(probe.POINTS, POINTS))
    sample = probe.edit(probe.sample(), b'        return;', samples(arm)+b'        return;')
    mode = 'source' if arm == 'source162' else arm
    with patch.multiple(probe, POINTS=points, sample=lambda: sample), \
            patch.dict(routes.HASH, {mode: EXPECTED[arm]}):
        routes.build(mode)


if __name__ == '__main__':
    build(sys.argv[1])
