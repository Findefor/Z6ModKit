"""In-memory diagnostic pre-roll. Drop only modeled HPD; never set a guest decision."""
from pathlib import Path
import subprocess
from unittest.mock import patch

import relink_nikon_w1_series as series
import relink_nikon_native_avc as codec
from relink_nikon_w1_series import base

HDMI = 'hw/arm/expeed6_hdmi.c'
EXPECTED = '4d02b9ccd991ba8e298c662a13f6a97c190822e7f2d4de83f16af5765f6c3d81'
SAVE = br'''                        if (sample.generation >= 46 && sample.generation <= 126 &&
                            sample.current == 5343106 && sample.outside == 164696 &&
                            !sample.changed && !sample.stale && !sample.unknown && !sample.failed &&
                            !sample.other && !sample.w3 && !sample.w4 && !rc && !t.bad &&
                            t.ny == 2073600 && t.nc == 1036800) {
                            unsigned slot = sample.generation - 46;
                            if (lab_preroll[slot]) {
                                error_report("repeated pre-roll generation");
                                exit(1);
                            }
                            lab_preroll[slot] = g_memdup2(t.capture, 1920 * 1620);
                            fprintf(stderr, "PR save %lld %u\n",
                                (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), sample.generation);
                        }
'''
LOAD = br'''    if (s->frames >= 81 || !lab_preroll[0]) {
        error_report("pre-roll empty or exhausted");
        exit(1);
    }
    unsigned ix = s->frames;
    while (!lab_preroll[ix]) {
        ix--;
    }
    const uint8_t *frame = lab_preroll[ix];
    g_autofree char *pr = g_compute_checksum_for_data(G_CHECKSUM_SHA256, frame, 1920 * 1620);
    fprintf(stderr, "PR load %lld %u %u %s\n",
            (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), s->frames, ix + 46, pr);
'''


def relink():
    with patch.object(base, 'relink'):
        series.relink()
    hdmi = base.pinned(Path('..')/HDMI, '956fb1a39d5c5977a06594511e4ffcdb3c68134492b7f43c4d8d8e709c746a8e')
    edge = b'        timer_mod(timer_new_ms(QEMU_CLOCK_VIRTUAL, lab_edge, s), 22000);'
    (base.OUT/HDMI).write_bytes(hdmi.replace(edge, edge+b'\n'+edge.replace(b'22000', b'36000'))
        .replace(b's->high = !strcmp(getenv("LAB_DDC"), "late");',
                 b's->high = qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) < 36000;'))
    data = base.pinned('/patch/nikon-native-avc.patch', codec.PATCH)
    subprocess.run(['patch', '-p1', '-F0'], cwd=base.OUT, input=data, check=True)
    iip = base.OUT/'hw/arm/expeed6_iip.c'
    src = iip.read_bytes()
    at = src.index(b'static bool px_selected')
    src = src[:at]+b'uint8_t *lab_preroll[81];\n'+src[at:]
    pos = src.index(b'                        fprintf(stderr, "VF taps')
    iip.write_bytes(src[:pos]+SAVE+src[pos:])
    h264 = base.OUT/'hw/arm/expeed6_h264.c'
    src = base.pinned(h264, 'f12a8d844e6ebda23b3f39aacd8faa6e8848479a2a7bc64b873a872841a1b929')
    i = src.index(b'    g_autofree uint8_t *frame = NULL;')
    j = src.index(b'    g_autoptr(GByteArray) au', i)
    h264.write_bytes(src[:i]+b'    extern uint8_t *lab_preroll[81];\n'+LOAD+src[j:])
    mip = base.OUT/series.live.MIPU
    mip.write_bytes(mip.read_bytes().replace(b'&& g <= 128', b'&& g <= 500'))
    with patch.multiple(base, FILES=(*base.FILES, series.live.MIPU, HDMI), EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
