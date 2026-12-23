"""RX cancellation witness and a bounded partial-transfer control."""
import sys
from unittest.mock import patch

import relink_nikon_drain as drain
import relink_nikon_pcm_markers as pcm
from relink_nikon_pcm_markers import AUDIO, base, pre, sub

EXPECTED = {'handoff': '4a13c79dca9fc6b90b6ef2f3bb7f40f738c5bf4b7dcf3b613af0380da62f28f3',
            'preroll': '3a5a0895fe2b35813f44861e5707b757a09b8544714067c6634e4b3cb24771c8'}
CANCEL = br'''
        if (d->rx && getenv("LAB_PCM")) {
            int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
            int64_t elapsed = MAX(0, now - d->start_ns);
            uint32_t frames = elapsed * AUDIO_RX_RATE / NANOSECONDS_PER_SECOND;
            bool partial = getenv("LAB_RX_PARTIAL") != NULL;
            if (frames > d->len / 4) {
                exit(1);
            }
            if (partial && frames) {
                pcm_source(d);
                if (address_space_write(s_hdmac->as, d->dst, MEMTXATTRS_UNSPECIFIED,
                                        d->data, frames * 4) != MEMTX_OK) {
                    exit(1);
                }
            }
            fprintf(stderr, "RC %lld %u %x %u %u %u %u\n", (long long)now,
                    d->first, d->dst, u->unit, n, frames, partial);
        }
'''


def relink(mode):
    with patch.object(base, 'relink'), patch.object(
            pcm, 'handoff', pcm.handoff if mode == 'handoff' else drain.relink):
        pcm.relink()
    path = base.OUT/AUDIO
    site = b'        Expeed6AudioDma *d = &a->dma[u->unit][n];\n\n        timer_del(d->t);'
    path.write_bytes(sub(path.read_bytes(), site, site+CANCEL))
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI, AUDIO),
                        EXPECTED=EXPECTED[mode]):
        base.relink()


if __name__ == '__main__':
    relink(sys.argv[1])
