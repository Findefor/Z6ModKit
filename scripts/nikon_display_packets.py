"""Passive refill and result witnesses, independent of the display observer."""
from run_nikon_drain_stage import TAGS, finalization

INNER = {'pop': 0x104a386a, 'reuse': 0x104a3894, 'encode': 0x104a3916,
         'mask': 0x104a404a, 'test': 0x104a4190, 'failed': 0x104a41f8,
         'copied': 0x104a3de0, 'offer': 0x104a423a}


def sites(i):
    return {**{k: pc+(0 if i else 0xed0) for k, pc in INNER.items()},
            **{k: finalization.SITES[k][i] for k in TAGS}}


def probes():
    """Emit real runtime PCs. Canonical labels only select the layout of a read."""
    tr = ['    const char *packet_lane = getenv("LAB_LANE");']
    for i, lane in enumerate(('170', '162')):
        pcs = list(sites(i).values()) + [(0x1035c98c, 0x1035ba38)[i]]
        if len(set(pcs)) != len(pcs):
            raise ValueError('duplicate observer PC')
        tr.append(f'    if (packet_lane && !strcmp(packet_lane, "{lane}")) {{')
        tr.append('        switch (dc->pc_curr) {')
        tr.extend(f'        case {pc:#x}:' for pc in sorted(pcs))
        tag = (0x60000000, 0x40000000)[i]
        tr.append(f'            gen_helper_nikon_lane(tcg_env, tcg_constant_i32({tag:#x}u | dc->pc_curr));')
        tr.append('            break;\n        }\n    }')
    labels = '\n'.join(f'            case {pc:#x}: label = {sites(1)[name]:#x}; break;'
                       for name, pc in sites(0).items())
    sample = br'''    if ((site & 0xc0000000u) == 0x40000000u) {
        bool newer = (site & 0x20000000u) != 0;
        uint32_t shift = newer ? 0x2a80 : 0;
        uint32_t words = 0;
        p = 0;
        site &= 0x1fffffffu;
        uint32_t label = site;
        if (site == 0x1035ba38 || site == 0x1035c98c) {
            if (a && b && a == RD(0xc1808d54)) {
                fprintf(stderr, "IF35 %x %x %x %x %x\n", cpu->cpu_index, a, b, r[13], r[14]);
            }
            return;
        }
        if (newer) {
            switch (site) {
''' + labels.encode() + br'''
            }
        }
        if (label >= 0x104a3000 && label < 0x104a5000) {
            fprintf(stderr, "IN35 %x %x %x %x %x %x %x %x %x %x\n", site,
                    RD(0xc1808d50)&255, RD(0xc1808d54),
                    RD(0xc1d3f4d0+shift), RD(0xc1d3f4d4+shift), RD(0xc1d4ac98+shift),
                    RD(0xc1d3f488+shift), RD(0xc1d3f48c+shift),
                    RD(0xc1d3f490+shift), RD(0xc1d3f494+shift));
        }
        switch (label) {
        case 0x104a386a: p = r[13]+0x30; words = 5; break;
        case 0x104a3894: case 0x104a3916: p = r[13]+4; words = 9; break;
        case 0x104a3de0:
            p = r[7]+8+196*r[4]; words = 1+3*MIN(RD(p), 4u); break;
        case 0x104a3d74:
            if ((RD(b) & 255) == 4) {
                p = RD(b+4); words = 1+3*MIN(RD(p), 4u);
            } else {
                p = b; words = 2;
            }
            break;
        case 0x104a3a6e: p = b; words = 1+3*MIN(RD(b), 4u); break;
        case 0x10487c0a:
            if (a == 0x420c0003u) { p = b; words = 2+4*MIN(RD(b+0x3c8), 60u); }
            break;
        case 0x104a79d8: p = r[2]+4; words = 2+4*MIN(RD(p+0x3c8), 60u); break;
        case 0x104a7060: p = r[3]; words = 6*MIN(r[2], 60u); break;
        case 0x104de528: p = b; words = 6; break;
        }
        uint32_t ctl = newer ? 0xc1864cd0 : 0xc1864858;
        fprintf(stderr, "SC35 %x %x %x %x 0 0", site, cpu->cpu_index, RD(ctl), RD(ctl+4));
        for (i = 0; i < 15; i++) { fprintf(stderr, " %x", r[i]); }
        fprintf(stderr, " %x %x", p, words);
        for (i = 0; i < words; i++) { fprintf(stderr, " %x", RD(p+4*i)); }
        fputc('\n', stderr);
        if (label == 0x104a3d74 && words > 2) {
            uint32_t len = RD(p+(words-2)*4);
            uint32_t addr = RD(p+(words-1)*4);
            if (len > 4 && len <= 6000000 && addr >= 0xf0000000 && addr <= UINT32_MAX-len) {
                g_autofree uint8_t *slice = g_malloc(len-4);
                if (!cpu_memory_rw_debug(cpu, addr+4, slice, len-4, false)) {
                    g_autofree char *hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256, slice, len-4);
                    fprintf(stderr, "VC35 %x %x %s\n", addr, len, hash);
                }
            }
        }
        return;
    }
'''
    return ('\n'.join(tr)+'\n').encode(), sample
