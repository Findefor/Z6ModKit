"""Read-only Stage 35 additions to run_nikon_producer. Runtime Thumb PCs (170, 162)."""

SITES = {
    'merge35': (0x103225ea, 0x10321c76),
    'restore35': (0x10322658, 0x10321ce4),
    'changed35': (0x103226a8, 0x10321d34),
    'factory35': (0x103217f2, 0x10320e7e),
    'node77_35': (0x1026b012, 0x1026aed6),
}


def observe_cfg(state, reg, mem, cpu, snapshot, cells, tag):
    i = int(snapshot == 0xc296b808)
    d = (0xc1868a70, 0xc18685f0)[i]

    def fields(p):
        return [p, mem(p+0xac), mem(p+0x46c)] if p else [0, None, None]

    if tag in ('merge35', 'restore35', 'changed35', 'mode_input'):
        history = d+0x80
        state['history35'] = [history, mem(history+0xc), mem(history+0x10)] + fields(mem(history+8))
        state['control35'] = [mem(d+j, 1) for j in (3, 4, 0xd, 0x1b, 0x1c, 0x29)]
        state['new35'] = fields(reg(0 if tag == 'mode_input' else 7))
        state['tone35'] = mem((0xc23c26d4, 0xc23bfa34)[i]+0x234, 1)
    if tag == 'factory35':
        frame = reg(4)
        state['factory35'] = [frame, mem(frame), mem(frame+0xd, 1)] + fields(mem(frame+0x144))
    if tag == 'node77_35':
        work = reg(0)
        frame = mem(work+0xc)
        state['node35'] = [frame, mem(frame), mem(frame+0xd, 1), mem(frame+0x30),
                           mem(frame+0x34), mem(work+4), mem(work+0x74, 1)]


# Optional passive TCG witnesses for C1.62, enabled in a separate build only.
# Keep nonclocked rows ordered relative to the existing lane and TP markers.
CSITES35 = (0x10321c76, 0x10321918, 0x10321ce4, 0x10321d34, 0x10320e7e,
            0x1026aed6, 0x1026b0a4, 0x10267a74, 0x1026939a, 0x10269538,
            0x10269814, 0x10269b04, 0x10269bb8, 0x10269de8, 0x10269f1a,
            0x1026a294, 0x1026a8e4, 0x1026a9c2, 0x1026afbe)
CBODY35 = br'''
    if (site == 0x10320e7e) {
        uint32_t f35 = r[4], c35 = RD(f35 + 0x144);
        fprintf(stderr, "CG35 frame %x %x %x %x %x %x %x %x\n",
                cpu->cpu_index, f35, RD(f35), RD(f35+0xd) & 255,
                c35, r[6], RD(c35+0xac), RD(c35+0x46c));
    } else if (site >= 0x10320000) {
        uint32_t d35 = 0xc18685f0, h35 = d35+0x80;
        uint32_t new35 = (site == 0x10321918) ? r[4] : r[7];
        uint32_t old35 = RD(h35+8);
        if (new35 >= 0x80000000 && old35 >= 0x80000000) {
            fprintf(stderr, "CG35 cfg %x %x %x %x %x %x %x %x %x %x %x %x %x %x %x %x %x %x %x %x\n",
                    cpu->cpu_index, site, r[0], r[1], r[4], r[5], r[8],
                    RD(d35+3) & 65535, RD(d35+0xd) & 255, RD(d35+0x1b) & 65535,
                    RD(d35+0x29) & 255, RD(h35+0xc), RD(h35+0x10),
                    old35, RD(old35+0xac), RD(old35+0x46c),
                    new35, RD(new35+0xac), RD(new35+0x46c), RD(0xc23bfc68) & 255);
        }
    } else {
        uint32_t w35 = (site == 0x1026aed6 || site == 0x1026b0a4) ? r[0] :
            (site == 0x10269814 || site == 0x10269f1a || site == 0x1026a8e4) ? r[5] :
            (site == 0x1026afbe) ? r[6] : r[4];
        if (w35 >= 0x80000000) {
            uint32_t f35 = RD(w35 + 0xc);
            if (f35 >= 0x80000000) {
                fprintf(stderr, "CG35 work %x %x %x %x %x %x %x %x %x %x %x %x %x\n",
                        cpu->cpu_index, site, w35, RD(w35+4), RD(w35+0x74) & 255,
                        f35, RD(f35), RD(f35+0xd) & 255, RD(f35+0x30), RD(f35+0x34),
                        r[0], r[6], RD(r[13]));
            }
        }
    }
'''
