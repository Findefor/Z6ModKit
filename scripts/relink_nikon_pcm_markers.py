"""Optional clocked RX markers in the pinned 8-bit handoff control."""
from pathlib import Path
from unittest.mock import patch

from relink_nikon_handoff import base, pre, relink as handoff, sub

AUDIO = 'hw/arm/expeed6_audio.c'
SOURCE = 'a3eee26cded14d25fe72ae3ff36b92f878241cf52e5871dc9532fd5ab9815e5c'
EXPECTED = '426dd35a96fe36a6c8ea6e09426e3fa406ea6554bb440c4e87670cd69b0d870a'
MARKERS = br"""
/* The guest observes only the original RX transfer. Log virtual timing,
 * not host time, and draw only on RAW events already seen at completion. */
void pcm_raw(int64_t ns);
static int64_t raw_times[4096];
static unsigned raw_count;
static uint32_t pcm_next;

void pcm_raw(int64_t ns)
{
    if (getenv("LAB_PCM")) {
        if (raw_count >= ARRAY_SIZE(raw_times)) {
            exit(1);
        }
        raw_times[raw_count++] = ns;
    }
}

static void pcm_source(Expeed6AudioDma *d)
{
    unsigned count = d->len / 4;
    if (d->len % 4 || pcm_next + count >= (1u << 28)) {
        exit(1);
    }
    for (unsigned j = 0; j < count; j++) {
        unsigned index = d->first + j;
        stw_le_p(d->data + 4*j, index & 0x3fff);
        stw_le_p(d->data + 4*j + 2, index >> 14);
    }
    for (unsigned i = raw_count; i; i--) {
        int64_t delta = raw_times[i-1] - d->start_ns;
        if (delta < 0) {
            break;
        }
        int64_t j = delta * AUDIO_RX_RATE / NANOSECONDS_PER_SECOND;
        if (j < count) {
            d->data[4*j + 3] |= 0x40;
        }
    }
}
"""


def relink():
    with patch.object(base, 'relink'):
        handoff()
    mip = base.OUT/pre.series.live.MIPU
    site = br'        fprintf(stderr, "TP %lld raw %lld\n",'
    mip_data = sub(mip.read_bytes(), b'#define MIPU_BASE',
                   b'extern void pcm_raw(int64_t);\n#define MIPU_BASE')
    mip.write_bytes(sub(mip_data, site, br"""        pcm_raw(qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
""" + site))
    data = base.pinned(Path('..')/AUDIO, SOURCE)
    site = b'    bool active;'
    data = sub(data, site, b'    int64_t start_ns;\n    uint32_t first;\n' + site)
    site = b'static void audio_dma_done(void *opaque)'
    data = sub(data, site, MARKERS + site)
    site = b'    *busy = end;'
    data = sub(data, site, br"""    if (rx && getenv("LAB_PCM")) {
        d->start_ns = start;
        d->first = pcm_next;
        pcm_next += len / 4;
        fprintf(stderr, "RX arm %u %u %lld %lld %lld %x %u %u\n",
                d->first, len, (long long)now, (long long)start, (long long)end,
                dst, u->unit, n);
    }
""" + site)
    site = b'        /* no microphone in emulator so capture is silent */'
    site += b'\n        address_space_write(s_hdmac->as, d->dst, MEMTXATTRS_UNSPECIFIED, d->data, d->len);'
    data = sub(data, site, br"""        if (getenv("LAB_PCM")) {
            pcm_source(d);
        }
        MemTxResult status = address_space_write(s_hdmac->as, d->dst,
                MEMTXATTRS_UNSPECIFIED, d->data, d->len);
        if (getenv("LAB_PCM")) {
            g_autofree char *hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256,
                    d->data, d->len);
            fprintf(stderr, "RX done %u %lld %x %d %s\n", d->first,
                    (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), d->dst, status, hash);
        }""")
    (base.OUT/AUDIO).write_bytes(data)
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI, AUDIO),
                        EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
