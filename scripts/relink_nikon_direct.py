"""Cold sham-HPD observer. Optional single F1 color input contrast in volatile RAM only."""
import sys
from unittest.mock import patch

import relink_nikon_mode10 as mode
import relink_nikon_producer as producer

EXPECTED = 'd4300d858e1b9c22f3f7a4bf5b4d4e0f12b4a0728244da2b4872536599dd1729'
MATRIX = '78e84d37154a31c0e59a561661ccecd27018b691a81122a35aa81a82a78a2864'
# Use the live frame/CFG links, never an address retained from another run.
# Emit the entire observed prefix twice so that the byte delta is independently checkable.
DIRECT = br'''
                if (!ref && site == (older ? 0x10320e7e : 0x103217f2) &&
                    cpu->cpu_index == 0 && r[8] == 10 && RD(frame) == 1 &&
                    (RD(frame+13)&255) == 10 && r[6] == linked &&
                    frame >= 0xc0000000 && frame < 0xcffff000 &&
                    linked >= 0xc0000000 && linked < 0xcfffc000) {
                    static bool seen;
                    const char *arm = getenv("LAB_DIRECT42");
                    uint8_t one = 1;
                    uint32_t src = older ? 0x119d7fe2 : 0x119f0932;
                    uint8_t preset[18];
                    bool ok = !cpu_memory_rw_debug(cpu, src, preset, sizeof(preset), false);
                    bool b = !g_strcmp0(arm, "B"), c = !g_strcmp0(arm, "C");
                    bool ready = !seen && !g_strcmp0(getenv("LAB_DDC"), "sham") &&
                        !getenv("LAB_EARLY_HPD") && (RD(linked+0x2ce5)&255) == 1 &&
                        !(RD(linked+0x46c) >> 16) && (RD(linked+0x50a) == 0x84888c80) &&
                        (!c || (ok && preset[1] == 128 && preset[2] == 128 && preset[3] == 128));
                    fprintf(stderr, "DR42 %x %x %x %c %d %d %x", site, frame, linked,
                            c ? 'C' : b ? 'B' : 'A', seen, ready, src);
                    decision_bytes(cpu, linked, 0x2f90);
                    seen = true;
                    int error = 0;
                    if (ready && (b || c)) {
                        error = cpu_memory_rw_debug(cpu, linked+0x46e, &one, 1, true);
                        if (!error && c) {
                            error = cpu_memory_rw_debug(cpu, linked+0x50b, preset+1, 3, true);
                        }
                    }
                    decision_bytes(cpu, linked, 0x2f90);
                    fprintf(stderr, " %d\n", error);
                }
'''


def build(matrix=False):
    probe = mode.routes.display.cadence.probe
    instrument = probe.instrument

    def sham():
        # Stage 34 unconditionally attaches a sink at 22 s, even for "sham".
        # Keep its row witnesses but restore the exact Stage 33 HDMI model.
        lifecycle = producer.previous.relink
        path = probe.base.OUT / probe.HDMI

        def remember():
            lifecycle()
            original.append(probe.base.pinned(
                path, 'fa4d4079d1fa9509619c5cc7d82fdb02bba13d29897d5295f55ef5ba260bd858'))

        original = []
        with patch.object(producer.previous, 'relink', remember):
            instrument()
        data, = original
        path.write_bytes(data)
        if matrix:
            bus = probe.base.OUT / producer.BUS
            at = b'(mr_offset % 0x40000) == 0x3900'
            bus.write_bytes(probe.edit(bus.read_bytes(), at, at+
                            b' || ((mr_offset % 0x40000) >= 0xb00 && (mr_offset % 0x40000) < 0xb78)'))

    anchor = b'                fprintf(stderr, "MC40 %s'
    samples = probe.edit(mode.samples('source'), b'site == 0x103217f2 || site == 0x10320e7e',
                         b'site == (older ? 0x10320e7e : 0x103217f2)')
    direct = DIRECT
    if matrix:
        # D only: same constructor input at each fresh mode-10 factory call.
        # Never a write to the MIPU, a descriptor, or an already rendered frame.
        direct = probe.edit(direct, b'RD(frame) == 1', b'(RD(frame) == 1 ||\n'
                            b'                    (!g_strcmp0(getenv("LAB_DIRECT42"), "D") && RD(frame) > 1))')
        direct = probe.edit(direct, b'bool ready = !seen', b'bool repeat = !g_strcmp0(arm, "D");\n'
                            b'                    bool ready = (!seen || repeat)')
        direct = probe.edit(direct, b"c ? 'C'", b"repeat ? 'D' : c ? 'C'")
        direct = probe.edit(direct, b'(b || c)', b'(b || c || repeat)')
    with patch.object(probe, 'instrument', sham), patch.dict(mode.EXPECTED, source=MATRIX if matrix else EXPECTED), \
            patch.object(mode, 'samples', return_value=probe.edit(samples, anchor, direct+anchor)):
        mode.build('source')


if __name__ == '__main__':
    if sys.argv[1:] not in ([], ['--matrix']):
        raise SystemExit('expected no arguments or --matrix')
    build(bool(sys.argv[1:]))
