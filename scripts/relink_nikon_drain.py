"""Read back #99's modeled AVC output DMA without changing guest control flow."""

from unittest.mock import patch

import relink_nikon_preroll as pre
from relink_nikon_w1_series import base


EXPECTED = '26553154c74465f8550f25c5d5c53252feff9ba531258799e4d7375b961659ef'
H264 = 'hw/arm/expeed6_h264.c'
ORIGINAL = 'ef5ad1c44529e9049e3073d540ac89ec6ccda877d694c745d862fbadd4ce5c8f'
PUT = b'''static void expeed6_h264_put(Expeed6H264State *s, uint32_t addr, const void *buf, uint32_t len)
{
    if (expeed6_dma_guard_ok(addr, len, "the H.264 model")) {
        address_space_write(s->as, addr, MEMTXATTRS_UNSPECIFIED, buf, len);
    }
}
'''
PROBE = br'''/* Diagnostic for the pinned single-instance pre-roll guest. All samples
 * use the same DMA address space; no extra guest write or branch depends on
 * the observer. Preserve only three frames for the W1C/ending observations. */
#define DRAIN_WRITES 6
typedef struct {
    uint32_t addr, len;
    int write_result;
    char kind;
    uint8_t *expected;
} DrainWrite;

typedef struct {
    unsigned frame, count;
    DrainWrite writes[DRAIN_WRITES];
} DrainFrame;

static DrainFrame drain_recent[3];

static void drain_read(Expeed6H264State *s, char phase, unsigned frame,
                       unsigned index, const DrainWrite *entry)
{
    g_autofree uint8_t *actual = NULL;
    int read_result = -1;
    bool equal = false;
    if (entry->write_result != -1) {
        actual = g_malloc(entry->len);
        read_result = address_space_read(s->as, entry->addr, MEMTXATTRS_UNSPECIFIED,
                                         actual, entry->len);
        equal = read_result == MEMTX_OK && !memcmp(actual, entry->expected, entry->len);
    }
    g_autofree char *signature = entry->kind == 'D'
        ? g_strdup_printf("%08x%08x", ldl_le_p(entry->expected), ldl_le_p(entry->expected + 4))
        : g_compute_checksum_for_data(G_CHECKSUM_SHA256, entry->expected, entry->len);
    fprintf(stderr, "DR %c %lld %u %u %c %08x %u %d %d %u %s\n", phase,
            (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), frame, index, entry->kind,
            entry->addr, entry->len, entry->write_result, read_result, equal, signature);
}

static void drain_sample(Expeed6H264State *s, char phase)
{
    if (s->frames < 3 || s->frames % 3) {
        fprintf(stderr, "DR invalid %u\n", s->frames);
        return;
    }
    for (unsigned frame = s->frames - 3; frame < s->frames; frame++) {
        const DrainFrame *row = &drain_recent[frame % 3];
        if (row->frame != frame || !row->count) {
            fprintf(stderr, "DR invalid %u\n", frame);
            return;
        }
        for (unsigned i = 0; i < row->count; i++) {
            drain_read(s, phase, frame, i, &row->writes[i]);
        }
    }
}

static void expeed6_h264_put(Expeed6H264State *s, char kind, uint32_t addr,
                            const void *buf, uint32_t len)
{
    int write_result = -1;
    if (expeed6_dma_guard_ok(addr, len, "the H.264 model")) {
        write_result = address_space_write(s->as, addr, MEMTXATTRS_UNSPECIFIED, buf, len);
    }
    DrainFrame *row = &drain_recent[s->frames % 3];
    if (row->frame != s->frames) {
        for (unsigned i = 0; i < row->count; i++) {
            g_free(row->writes[i].expected);
        }
        row->frame = s->frames;
        row->count = 0;
    }
    if (row->count == DRAIN_WRITES || !len || (kind == 'D' && len != 8)) {
        fprintf(stderr, "DR invalid %u\n", s->frames);
        return;
    }
    unsigned index = row->count++;
    DrainWrite *entry = &row->writes[index];
    *entry = (DrainWrite){addr, len, write_result, kind, g_memdup2(buf, len)};
    drain_read(s, 'W', s->frames, index, entry);
}
'''


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError('ambiguous AVC observer insertion')
    return source.replace(old, new, 1)


def relink():
    with patch.object(base, 'relink'):
        pre.relink()
    target = base.OUT/H264
    source = base.pinned(target, ORIGINAL)
    source = replace_once(source, PUT, PROBE)
    for original, kind in ((b'a, au->data, first', b'B'),
                           (b'bank[next], au->data + first, au->len - first', b'B'),
                           (b'ring[s->ring_b] + s->ring_off, rec, sizeof(rec)', b'D')):
        source = replace_once(source, b'expeed6_h264_put(s, '+original,
                              b"expeed6_h264_put(s, '"+kind+b"', "+original)
    source = replace_once(source, b'    if (s->ending) {\n',
                          b"    if (s->ending) {\n        drain_sample(s, 'T');\n")
    source = replace_once(source, b'            if (s->status & val & 0x30000) {\n',
                          b"            if (s->status & val & 0x30000) {\n                drain_sample(s, 'A');\n")
    target.write_bytes(source)
    with patch.multiple(base, FILES=(*base.FILES, pre.series.live.MIPU, pre.HDMI), EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
