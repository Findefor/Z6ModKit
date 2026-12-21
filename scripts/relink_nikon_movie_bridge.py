"""Diagnostic-only #95 input mux. No guest code or RAM modifications."""
import subprocess

import relink_nikon_native_avc as codec
from relink_nikon_native_avc import inputs

EXPECTED = '3b190b3874893fe5fbca426ac4c36e255884c687d915ba2432aa24c0eb9c87dd'
CALL = b'        lab_intra(frame, s->frames, au, offsets);'
BRIDGE = br'''        /* Keep #95's local DI observation. The encoder instead consumes
         * one measured source W1 from the read-only diagnostic input.
         * There is no DI fallback and neither guest supplies the other's clock. */
        g_autofree char *plan = NULL;
        gsize length;
        if (!g_file_get_contents("/feed/index.bin", &plan, &length, NULL) ||
            length != 32 + 81 || s->frames >= 81) {
            error_report("missing or exhausted W1 plan");
            exit(1);
        }
        g_autofree char *identity = g_compute_checksum_for_data(
                G_CHECKSUM_SHA256, (const uint8_t *)plan, length);
        unsigned dev = (uint8_t)plan[32 + s->frames];
        g_autofree char *name = g_strdup_printf("/feed/w1-%u.bin", dev);
        g_autofree char *pixels = NULL;
        if (!dev || !g_file_get_contents(name, &pixels, &length, NULL) ||
            length != 1920 * 1620) {
            error_report("missing or short W1");
            exit(1);
        }
        g_autofree char *hash_in = g_compute_checksum_for_data(
                G_CHECKSUM_SHA256, (const uint8_t *)pixels, length);
        fprintf(stderr, "BR %lld %u %s %u %s\n",
                (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL),
                s->frames, identity, dev, hash_in);
        lab_intra((const uint8_t *)pixels, s->frames, au, offsets);'''


def relink():
    inputs.prepare()
    data = inputs.pinned('/patch/nikon-native-avc.patch', codec.PATCH)
    subprocess.run(['patch', '-p1', '-F0'], cwd=inputs.OUT, input=data, check=True)
    path = inputs.OUT/'hw/arm/expeed6_h264.c'
    src = inputs.pinned(path, 'f12a8d844e6ebda23b3f39aacd8faa6e8848479a2a7bc64b873a872841a1b929')
    if src.count(CALL) != 1:
        raise ValueError('ambiguous codec input')
    path.write_bytes(src.replace(CALL, BRIDGE))
    inputs.EXPECTED = EXPECTED
    inputs.relink()


if __name__ == '__main__':
    relink()
