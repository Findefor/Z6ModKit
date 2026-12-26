"""Layer the passive #90 packet / instruction counters onto the #108 observer."""
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

from relink_nikon_producer import base, edit, instrument, MIPU, SIF, HDMI
from run_nikon_producer import OWNER, TASK
from run_nikon_drain_stage import finalization, TAGS

EX = ('hw/arm/expeed6_sio.c', 'hw/arm/z6ii.c', 'hw/arm/z6ii_exmcu.c',
      'target/arm/tcg/op_helper.c', 'target/arm/tcg/translate.c')
EXPECTED = 'e34abab26f90e23914b0348879cb89f8f89d44d8a0365b967a384e38da11f60c'
INNER = '74cc297736d84f9f4dc4d1cbf824dfb89553a2b0ad0a67b12382d896ed9dbf8e'
OUTER = '6b77d057848d71f70e6f2b3f2f052ae4e606cdb1a0c78673967021fe5a1ec6d5'


def extra(section):
    return b''.join(line[1:] for line in section.splitlines(keepends=True)
                    if line.startswith(b'+') and not line.startswith(b'+++'))


def probes(inner=False, outer=False):
    """C1.62 only. No stops, injected calls, guest writes or clock reads in translated code."""
    from nikon_stream_cfg_probe import CSITES35, CBODY35
    controller = {a[1] for a in {**OWNER, **TASK}.values()}
    writer = {finalization.SITES[tag][1] for tag in TAGS}
    # Owner notification, UI send, key and branch into stop work. The
    # independent GDB arm supplies task and queue snapshots at these PCs.
    stop = {0x103ef364, 0x103eb4f4, 0x1020e62c, 0x1020d342, 0x1020d346,
            0x10247232, 0x10247296, 0x10246eb6, 0x103f580a, 0x103f5830, 0x103f2f22}
    sites = set(CSITES35) | controller | writer | stop
    if inner:
        sites.update((0x104a404a, 0x104a40b4, 0x104a4190, 0x104a41f8, 0x104a3de0,
                      0x104a3dc6, 0x104a3de8, 0x104a386a, 0x104a3894, 0x104a3916,
                      0x104a3990, 0x104a3da8, 0x104a3a0a, 0x104a3b14, 0x104a423a,
                      0x10266108, 0x10266126, 0x1026a8bc, 0x1026a8c0, 0x1026a8dc, 0x103ce270))
    if outer:
        sites.update((0x10487c36, 0x104878c6, 0x10487b68, 0x104879ee, 0x104879f8,
                      0x10487a1e, 0x10488006, 0x10488026, 0x1048804a, 0x10488134,
                      0x10488346, 0x104a41f4, 0x104a4208, 0x10487cf2))
    calls = b''.join(b'        case 0x%x:\n' % pc for pc in sorted(sites))
    translate = b'    if (delay_build && !strcmp(delay_build, "162")) {\n        switch (dc->pc_curr) {\n'
    translate += calls + b'''            gen_helper_nikon_lane(tcg_env, tcg_constant_i32(0x80000000u | dc->pc_curr));
            break;
        }
    }
'''
    cfg = b''.join(b'        case 0x%x:\n' % pc for pc in CSITES35)
    body = br'''    if (site & 0x80000000u) {
        site &= 0x7fffffffu;
        switch (site) {
''' + cfg + b'        {\n' + CBODY35 + br'''
            return;
        }
        }
        uint32_t ptr35 = 0, words35 = 0;
        switch (site) {
        case 0x104a3d74: /* result: a kind and a pointer to NAL records */
            if ((RD(b) & 255) == 4) {
                ptr35 = RD(b+4);
                words35 = 1+3*MIN(RD(ptr35), 4u);
            } else {
                ptr35 = b; words35 = 2;
            }
            break;
        case 0x104a3a6e: ptr35 = b; words35 = 1+3*MIN(RD(b), 4u); break;
        case 0x10487c0a:
            if (a == 0x420c0003u) { ptr35 = b; words35 = 2+4*MIN(RD(b+0x3c8), 60u); }
            break;
        case 0x104a79d8:
            ptr35 = r[2]+4; words35 = 2+4*MIN(RD(ptr35+0x3c8), 60u); break;
        case 0x104a7060: ptr35 = r[3]; words35 = 6*MIN(r[2], 60u); break;
        case 0x104de528: ptr35 = b; words35 = 6; break;
        case 0x10247232: ptr35 = b; words35 = 1; break;
        case 0x10247296: ptr35 = r[5]+0x118; words35 = 1; break;
        case 0x1020d342: ptr35 = b; words35 = 3; break;
        case 0x1036a58e: ptr35 = r[13]; words35 = 26; break;
        case 0x102e6d60: case 0x102e6d78: ptr35 = r[13]; words35 = 3; break;
        case 0x103d20a4: ptr35 = r[13]; words35 = 21; break;
        }
        fprintf(stderr, "SC35 %x %x %x %x %x %x", site, cpu->cpu_index,
                RD(0xc1864858), RD(0xc186485c), RD(0xc23dff1c), RD(0xc1868602)&255);
        for (i = 0; i < 15; i++) { fprintf(stderr, " %x", r[i]); }
        fprintf(stderr, " %x %x", ptr35, words35);
        for (i = 0; i < words35; i++) { fprintf(stderr, " %x", RD(ptr35+4*i)); }
        fputc('\n', stderr);
        if (site == 0x104a3d74 && words35 > 2) {
            uint32_t n35 = RD(ptr35+(words35-2)*4);
            uint32_t p35 = RD(ptr35+(words35-1)*4);
            if (n35 > 4 && n35 <= 6000000 && p35 >= 0xf0000000 && p35 <= UINT32_MAX-n35) {
                g_autofree uint8_t *slice35 = g_malloc(n35-4);
                if (!cpu_memory_rw_debug(cpu, p35+4, slice35, n35-4, false)) {
                    g_autofree char *hash35 = g_compute_checksum_for_data(G_CHECKSUM_SHA256, slice35, n35-4);
                    fprintf(stderr, "VC35 %x %x %s\n", p35, n35, hash35);
                }
            }
        }
        return;
    }
'''
    if inner:
        # At UI-copy entry r1 is a scalar. The older X arm's low-address
        # guard rejects that optional sample; no payload uses its words.
        body = edit(body, b'0x1020d342: ptr35 = b;', b'0x1020d342: ptr35 = a;')
        body = edit(body, b'        uint32_t ptr35 = 0, words35 = 0;', br'''
        if (site >= 0x104a3000 && site < 0x104a5000) {
            fprintf(stderr, "IN35 %x %x %x %x %x %x %x %x %x %x\n",
                    site, RD(0xc1808d50)&255, RD(0xc1808d54),
                    RD(0xc1d3f4d0), RD(0xc1d3f4d4), RD(0xc1d4ac98),
                    RD(0xc1d3f488), RD(0xc1d3f48c), RD(0xc1d3f490), RD(0xc1d3f494));
        }
        uint32_t ptr35 = 0, words35 = 0;''')
        body = edit(body, b'        case 0x104a3a6e:', br'''        case 0x104a386a:
            ptr35 = r[13]+0x30; words35 = 5; break;
        case 0x104a3894: case 0x104a3916:
            ptr35 = r[13]+4; words35 = 9; break;
        case 0x104a3de0:
            ptr35 = r[7]+8+196*r[4]; words35 = 1+3*MIN(RD(ptr35), 4u); break;
        case 0x10266126: case 0x1026a8bc:
            ptr35 = a; words35 = 1; break;
        case 0x1026a8c0:
        case 0x1026a8dc: ptr35 = r[13]+0x430; words35 = 1; break;
        case 0x104a3a6e:''')
    if outer:
        body = edit(body, b'        uint32_t ptr35 = 0, words35 = 0;', br'''
        if (site >= 0x10487000 && site < 0x10489000) {
            fprintf(stderr, "OT35 %x %x %x %x %x %x\n", site, RD(0xc181177c),
                    RD(0xc1811780), RD(0xc1811798), RD(0xc1f56358), RD(0xc1f565c8));
        }
        uint32_t ptr35 = 0, words35 = 0;''')
    return translate, body


def relink(inner=False, outer=False):
    instrument()
    out = base.OUT
    # Give the two channel gate writes the same PC-unwind witness as the ring.
    bus = out/'accel/tcg/cputlb.c'
    bus.write_bytes(edit(bus.read_bytes(), b'mr_offset >= 0x2200 && mr_offset < 0x2400 &&',
                         b'((mr_offset >= 0x2200 && mr_offset < 0x2400) || '
                         b'mr_offset == 0x2000 || mr_offset == 0x2608) &&'))
    iip = out/'hw/arm/expeed6_iip.c'
    gate = b'        if (!IIP_GETI(s->reg, CH_START, ch) || !IIP_GETI(s->reg, IN_MODE, ch)) {'
    iip.write_bytes(edit(iip.read_bytes(), gate, br'''        if (ch == 0) {
            fprintf(stderr, "HD gate %lld %u %u %u\n",
                    (long long)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL),
                    s->lv_frames[ch], IIP_GETI(s->reg, CH_START, ch),
                    IIP_GETI(s->reg, IN_MODE, ch));
        }
''' + gate))
    for unit in EX:
        (out/unit).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(Path('..')/unit, out/unit)
    data = base.pinned('/patch/nikon-exmcu-phase.patch',
                       'e60df20ad5b1b9e7d304a6edf22fce94df3e539b095e6e02ecefc5555bbd5a4e')
    # Keep #108's encoder unmodified. #90 HC totals are not available here.
    packets = data[data.index(b'--- a/hw/arm/expeed6_sio.c'):data.index(b'--- a/target/')]
    packets = edit(packets, b'+extern unsigned hc_arm, hc_sync, hc_cmd, hc_end;', b'+')
    hc, = [l for l in packets.splitlines() if l.startswith(b'+    fprintf(stderr, "HC total')]
    subprocess.run(['patch', '--batch', '-p1', '-F0'], cwd=out, check=True,
                   input=edit(packets, hc, b'+'))
    # Reuse the two additions, not the unrelated lane-delay instrumentation.
    helper, translate = data[data.index(b'--- a/target/'):].split(b'--- a/target/arm/tcg/translate.c')
    path = out/EX[3]
    head = b'void HELPER(nikon_lane)(CPUARMState *env, uint32_t site)'
    body = edit(path.read_bytes(), head, b'unsigned xp_count;\n'+head)
    calls, sample = probes(inner, outer)
    if inner:
        sample += br'''    if (site == 0x1035ba38 && b && a == RD(0xc1808d54) && a) {
        fprintf(stderr, "IF35 %x %x %x %x %x\n",
                cpu->cpu_index, a, b, r[13], r[14]);
    }
'''
    if outer:
        sample += br'''    if (site == 0x1035ba38 && (a == 0xc1f56358 || a == 0xc1f565c8)) {
        fprintf(stderr, "OF35 %x %x %x %x %x\n", cpu->cpu_index, a, b, r[13], r[14]);
    }
'''
    insert = b'    switch (site) {'
    path.write_bytes(edit(body, insert, sample+edit(extra(helper), b'unsigned xp_count;\n', b'')+insert))
    path = out/EX[4]
    insert = b'    switch (dc->pc_curr) {\n    case 0x10274b4a: case 0x10274a0e:'
    path.write_bytes(edit(path.read_bytes(), insert,
                          b'    const char *delay_build = getenv("LAB_LANE");\n'+calls+extra(translate)+insert))
    expected = OUTER if outer else INNER if inner else EXPECTED
    with patch.multiple(base, FILES=(*base.FILES, MIPU, HDMI, SIF, *EX), EXPECTED=expected):
        base.relink()


if __name__ == '__main__':
    if sys.argv[1:] not in ([], ['--inner'], ['--outer']):
        raise SystemExit('usage: relink_nikon_stream.py [--inner|--outer]')
    relink(bool(sys.argv[1:]), '--outer' in sys.argv)
