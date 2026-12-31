"""Passively tag the existing evaluations; no extra call to the path solver."""
from unittest.mock import patch

import relink_nikon_menu as menu

IIP = 'hw/arm/expeed6_iip.c'
PIN = 'a0f98412d7c6a057aeb049375538e0d5136d306eae587b3f3ffe995df7981c21'
# This is an independent executable, not the stage 45 reference.
EXPECTED = '1e8530ce6be8dc71d75224c321b7c2f50e7b26de6f2ec03835dd85ba420069b6'

COUNTERS = r"""
static struct {
    uint64_t base[2], next[2], count[2], failed;
    uint32_t step[2], width;
} probe47;
#define NS47 ((long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL))
static void observe47(uint64_t a, size_t n, MemTxResult status)
{
    if (!probe47.width) {
        return;
    }
    unsigned k = probe47.base[1] && a >= probe47.base[1];
    if (status != MEMTX_OK || a != probe47.next[k] || n != probe47.width) {
        ++probe47.failed;
    }
    ++probe47.count[k];
    probe47.next[k] = a + probe47.step[k];
}
"""
RUN = r"""
static int run47(IipEval *ev, unsigned out, IipOutPath *p)
{
    memset(&probe47, 0, sizeof(probe47));
    probe47.base[0] = probe47.next[0] = p->dst.y;
    probe47.base[1] = probe47.next[1] = p->dst.c;
    probe47.step[0] = p->dst.ypitch;
    probe47.step[1] = p->dst.cpitch;
    probe47.width = p->dst.w;
    int rc = iip_out_run(ev, out, p);
    fprintf(stderr, "R47 run %lld %u %d %d %x %x %u %u %u %u %u %u %u %s\n",
            NS47, out, p->win, rc, (unsigned)probe47.base[0], (unsigned)probe47.base[1],
            probe47.width, p->dst.h, probe47.step[0], probe47.step[1],
            (unsigned)probe47.count[0], (unsigned)probe47.count[1],
            (unsigned)probe47.failed, p->path);
    probe47.width = 0;
    return rc;
}
"""
ROW = r"""
    fprintf(stderr, "R47 take %lld %d %u %d %x %x %x %u", NS47, ch,
            (unsigned)s->lv_frames[ch], only_enc, (unsigned)((row-s->reg)*4),
            a, b, have ? d.gen : 0);
    for (unsigned i = 0; i < 16; ++i) {
        fprintf(stderr, " %x", row[i]);
    }
    fputc('\n', stderr);
    if (!only_enc) {
        for (unsigned i = 1; i <= 8; ++i) {
            fprintf(stderr, "R47 win %u %u %x %x %u %u %u %u\n", i,
                    IIP_GETI(s->reg, WIN_EN, i), IIP_GETI(s->reg, WIN_ADDR0, i),
                    IIP_GETI(s->reg, WIN_ADDR1, i), IIP_GETI(s->reg, WIN_PITCH0, i),
                    IIP_GETI(s->reg, WIN_PITCH1, i), IIP_GETI(s->reg, WIN_W, i),
                    IIP_GETI(s->reg, WIN_H, i));
        }
    }
"""
TRACE = r"""
        if (units[out]) {
            fprintf(stderr, "R47 path %u %d %d %d %d %s\n", out, traced[k],
                    path[k].win, path[k].src_win, path[k].stream,
                    traced[k] ? path[k].path : iip_eval_why(ev));
        }
"""
CHANNEL = r"""
        fprintf(stderr, "R47 channel %lld %d %u %u %u %x %x\n", NS47, ch,
                (unsigned)s->lv_frames[ch], IIP_GETI(s->reg, CH_START, ch),
                IIP_GETI(s->reg, IN_MODE, ch), IIP_GETI(s->reg, CH_MASK_A, ch),
                IIP_GETI(s->reg, CH_MASK_B, ch));
"""
IRQ = r"""
    fprintf(stderr, "R47 irq %lld %x %x %x %x %x %d\n", NS47, bits, outs,
            IIP_GET(s->reg, IRQ_EN_UNITS), s->status[1], s->status[2], s->level);
"""
STORE = r"""
        if (off >= IIP_RING_REG && off < IIP_RING_REG + 2 * IIP_RING_STRIDE) {
            fprintf(stderr, "R47 set %lld %x %u %x\n", NS47, (unsigned)off, size,
                    s->reg[off/4]);
        }
"""


def instrument(src):
    start = src.index('static void iip_lv_outputs(')
    stop = src.index('static void expeed6_iip_lv_frame(', start)
    live = src[start:stop]
    assert live.count('iip_out_run(ev, out, &p)') == 3
    live = live.replace('    IipOutPath path[', ROW + '    IipOutPath path[')
    src = src[:start] + RUN + live.replace('iip_out_run(ev, out, &p)',
                                           'run47(ev, out, &p)') + src[stop:]
    for key, before, after in (
        ('static void iip_mem_write(', COUNTERS, ''),
        ('MemTxResult status = address_space_write(opaque, addr, MEMTXATTRS_UNSPECIFIED, buf, len);',
         '', '\n        observe47(addr, len, status);'),
        ('traced[k] = units[out] ? !iip_out_trace(ev, out, &path[k]) : 0;', '', TRACE),
        ('if (sample.turn) {\n                fprintf(stderr, "JR hit',
         'fprintf(stderr, "R47 hit %u %u %x\\n", out, n, buf);\n            ', ''),
        ('        bits |= 0x114u << ch;', CHANNEL, ''),
        ('    timer_mod(s->lv_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + expeed6_fe_frame_ns', IRQ, ''),
        ('        s->reg[off / 4] = val;', '', STORE),
    ):
        if src.count(key) != 1:
            raise ValueError((key, src.count(key)))
        src = src.replace(key, before + key + after)
    return src


def build():
    base = menu.session.direct.producer.base
    link = base.relink

    def trace():
        path = base.OUT/IIP
        src = base.pinned(path, PIN).decode()
        path.write_text(instrument(src))
        with patch.object(base, 'EXPECTED', EXPECTED):
            link()

    with patch.object(base, 'relink', trace):
        menu.build()


if __name__ == '__main__':
    build()
