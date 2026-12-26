"""Offline stock-code observer. Match 22 s insertion, hold or remove at 36 s."""
from pathlib import Path
from unittest.mock import patch

import relink_nikon_lifecycle as previous
from relink_nikon_lifecycle import base

EXPECTED = 'f06b134e575180e53e8fb24ec1a679c39acb8ced64e258a45464b12e0ede71dc'
SIF = 'hw/arm/expeed6_sif.c'
BUS = 'accel/tcg/cputlb.c'
MIPU = previous.reverse.series.live.MIPU
HDMI = previous.reverse.HDMI


def edit(data, old, new):
    if data.count(old) != 1:
        raise ValueError('unexpected producer probe site: '+repr(old))
    return data.replace(old, new)


def instrument():
    with patch.object(base, 'relink'):
        previous.relink()
    path = base.OUT / HDMI
    data = base.pinned(path, 'fa4d4079d1fa9509619c5cc7d82fdb02bba13d29897d5295f55ef5ba260bd858')
    data = edit(data, b'getenv("LAB_EARLY_HPD") ? 22000 : 36000);',
                b'22000);\n        timer_mod(timer_new_ms(QEMU_CLOCK_VIRTUAL, lab_edge, s), 36000);')
    data = edit(data, b's->high = !timed || !strcmp(arm, "drop");', b's->high = !timed;')
    path.write_bytes(edit(data, b's->high = !strcmp(getenv("LAB_DDC"), "late");',
                         b's->high = qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) < 36000 || '
                         b'!strcmp(getenv("LAB_DDC"), "late");'))
    data = base.pinned(Path('..') / SIF, 'b716ff8f427cd3007224033b85583d8fc676f83759cf25db1c3b40c72ae38cf9')
    render = b'    fe_render(&s_scene, &j, made);'
    data = edit(data, render, render+br'''
    fprintf(stderr, "FA34 %lld %u %u\n", (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL),
            j.out_w, j.out_h);''')
    at = b'    s->reg[SIF_STATUS0 / 4] |= SIF_FRAME_MASK;'
    (base.OUT / SIF).write_bytes(edit(data, at, br'''    fprintf(stderr, "SF34 %lld %d %d %d\n",
            (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), held, s->units_stopped, s->fe_stopped);
''' + at))
    path = base.OUT / MIPU
    data = base.pinned(path, 'ef11a6ca1b7cfec766e0cd881be22fc6e3bc1c22be2019272a692a3d7723a186')
    for at, what, args in (
            (b'    bool drain = s->halt_drain[ch];', 'run', 's->halt_drain[ch], s->streaming[ch]'),
            (b'    if (s->stream_halt[ch]) {', 'tick', 's->stream_halt[ch], !!s->dev_job[ch]'),
            (b'    s->streaming[ch] = false;', 'end', 's->halt_drain[ch], !!s->dev_job[ch]')):
        line = ('    fprintf(stderr, "MP34 %lld '+what+' %d %d %d\\n", '
                '(long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), ch, '+args+');\n')
        data = edit(data, at, line.encode()+at)
    at = b'    g_free(buf);\n    return true;'
    path.write_bytes(edit(data, at, br'''    fprintf(stderr, "FE34 %lld %u %u %u %u\n",
            (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL),
            generation, j.out_w, j.out_h, generation ? fe_bytes.mask : 0);
''' + at))
    # Reuse the pinned PC-unwind observer, not the translation-block start.
    path = base.OUT / BUS
    data = base.pinned(path, '1c31bfc70f0c88a470f2bcc99a2cebe7d9431a3c63fbed6faff8b451f03510b9')
    a = data.index(b'    if (getenv("LAB_ROW_PC")')
    b = data.index(b'        uint64_t data[', a)
    c = data.index(b'    BQL_LOCK_GUARD();', b)
    probe = br'''    if (getenv("LAB_ROW_PC") && size == 4 &&
        ((!g_strcmp0(mr->name, "expeed6.mipu") &&
          ((mr_offset % 0x40000) <= 0x24 || (mr_offset % 0x40000) == 0x84 ||
           (mr_offset % 0x40000) == 0x3900)) ||
         (!g_strcmp0(mr->name, "expeed6.sif") &&
          (mr_offset == 0xa8 || mr_offset == 0x5504 || mr_offset == 0x800c ||
           mr_offset == 0x8060 || mr_offset == 0x8100 || mr_offset == 0x952c)))) {
''' + edit(data[b:c], b'"RP %lld %x %08x %08x",',
           b'"IO34 %s %d %lld %x %08x %08x", mr->name, cpu->cpu_index,')
    path.write_bytes(data[:a]+probe+data[a:])


def relink():
    instrument()
    with patch.multiple(base, FILES=(*base.FILES, MIPU, HDMI, SIF), EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
