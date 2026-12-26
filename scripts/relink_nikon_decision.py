"""Layer read-only instruction witnesses onto the pinned stock-code guest observer."""
from pathlib import Path
import shutil
from unittest.mock import patch

from relink_nikon_producer import base, edit, instrument, MIPU, HDMI, SIF
from run_nikon_producer import ROUTE, OWNER, TASK
from run_nikon_lifecycle import WIDE

EXPECTED = 'aafa5d67a95b3efb44acf554972fadcb7909985d1e9de4d670710ad116437ebe'
EXTRA = ('target/arm/tcg/op_helper.c', 'target/arm/tcg/translate.c')
# Half-open Thumb ranges. Each lane has its own PC map.
WINDOWS = (
    ((0x103220a6, 0x103226d0), (0x103157fe, 0x1031584c),
     (0x1031628c, 0x1031632e), (0x10319536, 0x10319574), (0x103277bc, 0x10327896),
     (0x10321e20, 0x103220a6), (0x103d2f1e, 0x103d2f74), (0x103d3034, 0x103d305c),
     (0x103d3126, 0x103d3146), (0x103ce2f4, 0x103ce32e), (0x10315a2c, 0x10315cc8),
     (0x103d324e, 0x103d32f6), (0x103d2c52, 0x103d2cd0)),
    ((0x10321732, 0x10321a70), (0x10321bbc, 0x10321d5c), (0x10314e8a, 0x10314ed8),
     (0x10315918, 0x103159ba), (0x10318bc2, 0x10318c00), (0x10326e48, 0x10326f22),
     (0x103214ac, 0x10321732), (0x103d20a4, 0x103d20ae), (0x103cd4c4, 0x103cd4fe),
     (0x103150b8, 0x10315354)),
)
POINTS = (
    (0x10303bf4, 0x10303bf6, 0x10320e96, 0x10320eac, 0x10320efc, 0x10321f92,
     0x10355804, 0x10355808, 0x10355838, 0x1035584a, 0x10356398, 0x1035639a,
     0x103217f2, 0x1026b012, 0x103215bc, 0x1030676e, 0x1031fc2a, 0x10543e5e),
    (0x103033bc, 0x103033be, 0x103548c8, 0x103548cc, 0x103548fc, 0x1035490e,
     0x1035545c, 0x1035545e, 0x10320e7e, 0x1026aed6, 0x10305f36, 0x1031f2b6, 0x105402e6),
)
SNAP = ((0x103225f0, 0x103225f4, 0x10322664, 0x10322668),
        (0x10321c7c, 0x10321c80, 0x10321cf0, 0x10321cf4))


def calls():
    pieces = ['    const char *decision_lane = getenv("LAB_LANE");']
    for i, lane in enumerate(('170', '162')):
        points = set(POINTS[i]) | {p[i] for p in {**OWNER, **TASK, **ROUTE, **WIDE}.values()}
        tests = [f'(dc->pc_curr >= {a:#x} && dc->pc_curr < {b:#x})' for a, b in WINDOWS[i]]
        tests.extend(f'dc->pc_curr == {a:#x}' for a in sorted(points))
        condition = ' ||\n         '.join(tests)
        mask = (0x80000000, 0xc0000000)[i]
        pieces.append(f'''    if (decision_lane && !strcmp(decision_lane, "{lane}") &&
        ({condition})) {{
        gen_helper_nikon_lane(tcg_env, tcg_constant_i32({mask:#x}u | dc->pc_curr));
    }}''')
    return ('\n'.join(pieces)+'\n').encode()


SNAPSHOT = br'''static void decision_bytes(CPUState *cpu, uint32_t p, unsigned len)
{
    uint8_t bytes[0x2f90];
    if (p < 0xc0000000 || p > 0xcfffffffu - len || len > sizeof(bytes) ||
        cpu_memory_rw_debug(cpu, p, bytes, len, false)) {
        fputs(" -", stderr);
        return;
    }
    g_autofree char *hex = g_malloc(2*len+1);
    static const char digits[] = "0123456789abcdef";
    for (unsigned j = 0; j < len; j++) {
        hex[2*j] = digits[bytes[j] >> 4];
        hex[2*j+1] = digits[bytes[j] & 15];
    }
    hex[2*len] = 0;
    fprintf(stderr, " %s", hex);
}

'''


def sample():
    full = ' || '.join(f'site == {pc:#x}' for row in SNAP for pc in row)
    return br'''    if (site & 0x80000000u) {
        bool older = (site & 0x40000000u) != 0;
        uint32_t d = older ? 0xc18685f0 : 0xc1868a70;
        uint32_t ctl = older ? 0xc1864858 : 0xc1864cd0;
        uint32_t reg = older ? 0xc2375448 : 0xc23780c8;
        uint32_t stack[24] = {0};
        site &= 0x3fffffffu;
        if (r[13] >= 0xc0000000 && r[13] <= 0xcfffffa0) {
            if (cpu_memory_rw_debug(cpu, r[13], (uint8_t *)stack, sizeof(stack), false)) {
                fprintf(stderr, "DC36 fault %x\n", site);
            }
        }
        fprintf(stderr, "DC36 %x %x", site, cpu->cpu_index);
        for (i = 0; i < 15; i++) { fprintf(stderr, " %x", r[i]); }
        fprintf(stderr, " %x", cpsr_read(env));
        for (i = 0; i < 24; i++) { fprintf(stderr, " %x", le32_to_cpu(stack[i])); }
        fputc('\n', stderr);
        if (''' + full.encode() + br''') {
            uint32_t prior = RD(d + 0x88);
            fprintf(stderr, "CF36 %x %x %x", site, prior, r[7]);
            decision_bytes(cpu, d, 0x17c);
            decision_bytes(cpu, prior, 0x2f90);
            decision_bytes(cpu, r[7], 0x2f90);
            fputc('\n', stderr);
        }
        fprintf(stderr, "DH36 %x %x %x %x %x %x %x %x %x %x %x %x\n",
                site, RD(d), RD(d+4), RD(d+0x10), RD(d+0x88), RD(d+0x8c), RD(d+0x90),
                RD(ctl), RD(ctl+4), RD(reg+4), RD(reg), RD(older ? 0xc23b6214 : 0xc23b8e94));
        return;
    }
'''


def relink():
    instrument()
    for name in EXTRA:
        dst = base.OUT/name
        dst.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(Path('..')/name, dst)
    helper, translator = [base.OUT/p for p in EXTRA]
    head = b'void HELPER(nikon_lane)(CPUARMState *env, uint32_t site)'
    body = edit(helper.read_bytes(), head, SNAPSHOT+head)
    switch = b'    switch (site) {'
    helper.write_bytes(edit(body, switch, sample()+switch))
    site = b'    switch (dc->pc_curr) {\n    case 0x10274b4a: case 0x10274a0e:'
    translator.write_bytes(edit(translator.read_bytes(), site, calls()+site))
    with patch.multiple(base, FILES=(*base.FILES, MIPU, HDMI, SIF, *EXTRA), EXPECTED=EXPECTED):
        base.relink()


if __name__ == '__main__':
    relink()
