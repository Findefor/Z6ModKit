"""Generate passive pre-instruction EV37 probes. Single-thread TCG; no guest calls or clocks."""

# Runtime addresses, C1.70 discovery then C1.62 replication. ARM kernel points
# are emitted in arm_tr_translate_insn, never in the Thumb translator.
THUMB = {
    'pin': (0x10481cbc, 0x10480dec), 'sample': (0x10471c38, 0x10470d64),
    'stable': (0x10471c4a, 0x10470d76), 'edge': (0x10471c98, 0x10470dc4),
    'produce': (0x104db28c, 0x104d799c), 'report_send': (0x104db27a, 0x104d798a),
    'report_rx': (0x104dac72, 0x104d7382), 'report': (0x104dfb4a, 0x104dc25a),
    'state': (0x104dfb06, 0x104dc216), 'callback': (0x1042fa24, 0x1042eb3c),
    'command': (0x1042fa3a, 0x1042eb52), 'send': (0x10205162, 0x10205162),
    'receive': (0x102050c8, 0x102050c8), 'controller': (0x1042fa6e, 0x1042eb86),
    'channel': (0x1042f91e, 0x1042ea36), 'transition': (0x1042f7e2, 0x1042e8fa),
    'row_write': (0x10246f34, 0x10246df8), 'row_read': (0x10246f16, 0x10246dda),
    'guard': (0x1042fc8c, 0x1042eda4), 'retry_arm': (0x1043148c, 0x104305a4),
    'retry_clear': (0x104314ba, 0x104305d2), 'timer': (0x10431426, 0x1043053e),
    'mask_set': (0x1022d37c, 0x1022d2ac), 'mask_clear': (0x1022d36a, 0x1022d29a),
    'disconnect': (0x1042f97e, 0x1042ea96), 'action': (0x1042fcf2, 0x1042ee0a),
    'up': (0x1042fc2a, 0x1042ed42), 'down': (0x1042fcfc, 0x1042ee14),
    'down_done': (0x1042fd00, 0x1042ee18), 'status': (0x1042fc1c, 0x1042ed34),
    'notify': (0x104ad842, 0x1063818a), 'post': (0x104ad942, 0x1063828a),
    'retry': (0x1042fb78, 0x1042ec90), 'slot': (0x1043143c, 0x10430554),
    'signal': (0x106372dc, 0x1063b804), 'wait': (0x1054004a, 0x1053c53a),
    'wake': (0x1054004e, 0x1053c53e), 'clear': (0x10540058, 0x1053c548),
    'worker': (0x1053fe24, 0x1053c314), 'event9': (0x1053ff90, 0x1053c480),
    'after9': (0x1053ff94, 0x1053c484), 'test': (0x1053ffcc, 0x1053c4bc),
    'event6': (0x1053ffd6, 0x1053c4c6), 'after6': (0x1053ffda, 0x1053c4ca),
    'vector': (0x106e0f24, 0x106e2b98), 'handler': (0x10543c1a, 0x105400a2),
    'skip': (0x10543d3a, 0x105401c2), 'defer': (0x10543c44, 0x105400cc),
    'repost': (0x10543c52, 0x105400da), 'continue': (0x10543c56, 0x105400de),
    'setter': (0x10623298, 0x10623748), 'write': (0x106232b4, 0x10623764),
    'build': (0x10543d10, 0x10540198), 'built': (0x10543d14, 0x1054019c),
    'movie': (0x104acc6a, 0x106375b2), 'latch': (0x104abd0e, 0x10636656),
    'take': (0x104ac158, 0x10636aa0), 'start': (0x10541c60, 0x1053e150),
    'started': (0x10541c64, 0x1053e154), 'stop': (0x10541d70, 0x1053e260),
    'stopped': (0x10541d74, 0x1053e264), 'exit': (0x10540066, 0x1053c556),
}
ARM = {
    'enqueue': (0x101126c4, 0x10112690), 'handoff': (0x10112718, 0x101126e4),
    'sent': (0x10112720, 0x101126ec), 'pop': (0x101129c8, 0x10112994),
    'set': (0x101111c4, 0x10111190), 'deliver': (0x10111218, 0x101111e4),
    'reset': (0x101113f4, 0x101113c0), 'ready': (0x10111640, 0x1011160c),
    'park': (0x10111678, 0x10111644), 'svc': (0x101076c8, 0x10107694),
    'resume': (0x101076cc, 0x10107698),
}
SITES = {**THUMB, **ARM}
RAM = {
    'app': (0xc181d9e4, 0xc181d784), 'signal': (0xc181c584, 0xc181c324),
    'monitor': (0xc1d02074, 0xc1cff5f4), 'queue': (0xc209fa58, 0xc209ce18),
    'pool': (0xc18aec38, 0xc18ac1b8), 'current': (0xc2b2a934, 0xc2b27c74),
    'channel': (0xc20986a0, 0xc2095a60), 'slot': (0xc209892c, 0xc2095cec),
    'phase': (0xc1868a82, 0xc1868602), 'mask': (0xc1869838, 0xc18693b8),
    'device': (0xc1818be0, 0xc1818980), 'latch': (0xc201bea0, 0xc20192c4), 'live': (0xc256142c, 0xc255e780),
    'log': (0xc253daa8, 0xc253ae00),
}
FIELDS = ('pc cpu ' + ' '.join('r%d' % n for n in range(15)) +
          ' task phase live log d7 mode vector start stop mask slot retry arg channel'
          ' signal handle flag bits waiter queue mailbox box head pending pkt code data value'
          ' display subscriber state flag_id caller extra row method index108').split()


def calls(points):
    out = ['    const char *ev37_lane = getenv("LAB_LANE");']
    for i, lane in enumerate(('170', '162')):
        out.append(f'    if (ev37_lane && !strcmp(ev37_lane, "{lane}")) {{')
        out.append('        switch (dc->pc_curr) {')
        out.extend(f'        case {pair[i]:#x}:' for pair in points.values())
        out.extend(['            gen_helper_nikon_lane(tcg_env, tcg_constant_i32(0x20000000u | dc->pc_curr));',
                    '            break;', '        }', '    }'])
    return ('\n'.join(out)+'\n').encode()


def arm_calls():
    return calls(ARM)


def probes():
    # Keep both the API object and kernel object. The first pointer in the
    # signal object leads to a handle, *not* directly to the kernel flags.
    code = r'''    if ((site & 0xf0000000u) == 0x30000000u) {
        const bool old37 = !strcmp(getenv("LAB_LANE"), "162");
        static uint32_t worker37, top37;
        site &= 0x1fffffffu;
        @addresses
        #define EV_RAM(x) ((uint32_t)(x) >= 0xc0000000u && (uint32_t)(x) < 0xcffffff0u)
        #define EV_READ(x) (EV_RAM(x) ? RD(x) : 0u)
        /* R4 points just above the two saved words at the ARM SVC veneer.
         * Reject unrelated SVCs before sampling RAM. Check actual TCB too. */
        if ((@is_svc || @is_resume) && (!top37 || top37-r[4] > 0x8000)) { return; }
        uint32_t task37 = RD(current37 + 4*cpu->cpu_index);
        uint32_t caller37 = 0, extra37 = 0, pkt37 = 0, queue37 = 0;
        uint32_t signalptr37 = RD(signal37);
        uint32_t handle37 = EV_READ(signalptr37);
        uint32_t flag37 = (handle37 & 65535) ?
            RD(pool37+4) + 32*((handle37 & 65535)-1) : 0;
        switch (site) {
        @wait
            worker37 = task37; top37 = r[13];
            break;
        @svc @resume
            if (!worker37 || task37 != worker37 || !EV_RAM(r[11])) { return; }
            caller37 = EV_READ(r[4]-8);
            extra37 = EV_READ(r[11]+4);
            /* Keep one-argument sleeps as well as object waits. */
            if (extra37 == 0x802a0100u) { return; }
            break;
        @set @deliver @reset @ready @park
            if (r[4] != flag37 || !flag37) { return; }
            break;
        @enqueue @handoff @sent @pop
            pkt37 = (@is_pop) ? b : r[5];
            if (!EV_RAM(pkt37)) { return; }
            if (RD(pkt37+16) == 0x4206101e) { queue37 = monitor37; }
            else if (RD(pkt37+16) == 0x2c || RD(pkt37+16) == 0x2d) { queue37 = queuebase37; }
            else { return; }
            if (!EV_RAM(r[4]) || RD(r[4]+8) != RD(queue37+32)) { return; }
            break;
        @report_send @send
            pkt37 = b; queue37 = a;
            if (@is_send && RD(pkt37+16) != 0x2c && RD(pkt37+16) != 0x2d) { return; }
            break;
        @report_rx @report
            pkt37 = a; queue37 = monitor37;
            if (!EV_RAM(a) || RD(a+16) != 0x4206101e) { return; }
            break;
        @receive @controller
            pkt37 = a; queue37 = queuebase37;
            if (RD(a+16) != 0x2c && RD(a+16) != 0x2d) { return; }
            break;
        @signal
            if (a != signal37) { return; }
            break;
        @vector
            if (r[14] != @lr6 && r[14] != @lr9) { return; }
            break;
        @latch @take
            if (a != 3 && a != 5) { return; }
            break;
        @movie
            if (a != 0x0410003c && a != 0x0410003f) { return; }
            break;
        @mask_set @mask_clear
            if (a != 0x80) { return; }
            break;
        @sample
            extra37 = RD(r[4]+48);
            break;
        @write @setter
            caller37 = (@is_write) ? EV_READ(r[13]+4) : r[14];
            break;
        }
        uint32_t mail37 = queue37 ? RD(queue37+32) : 0;
        uint32_t box37 = (mail37 & 65535) ?
            RD(pool37+44) + 36*((mail37 & 65535)-1) : 0;
        uint32_t row37 = RD(device37+0x154);
        uint32_t obj37 = RD(0xc1808084);
        uint32_t mode37 = RD(app37+108) & 255;
        uint32_t data37 = pkt37 ? RD(pkt37+20) : 0;
        uint32_t values37[] = {
            task37, RD(phase37)&255, RD(live37), RD(log37), RD(app37+215)&255,
            mode37, RD(app37+112+4*mode37), RD(latch37+12), RD(latch37+20),
            RD(mask37), RD(slot37), RD(slot37+4), RD(slot37+8), RD(channel37+33)&255,
            signalptr37, handle37, flag37, EV_READ(flag37+20), EV_READ(flag37),
            queue37, mail37, box37, EV_READ(box37), EV_READ(box37+20), pkt37,
            pkt37 ? RD(pkt37+16) : 0, data37, EV_READ(data37),
            obj37, EV_READ(obj37+0x2d0), EV_READ(obj37+0x2d4)&255,
            EV_READ(flag37+8), caller37, extra37,
            row37, EV_READ(row37+0x38), EV_READ(row37+0x108)
        };
        fprintf(stderr, "EV37 %x %x", site, cpu->cpu_index);
        for (i = 0; i < 15; i++) { fprintf(stderr, " %x", r[i]); }
        for (i = 0; i < ARRAY_SIZE(values37); i++) { fprintf(stderr, " %x", values37[i]); }
        fputc('\n', stderr);
        #undef EV_READ
        #undef EV_RAM
        return;
    }
'''
    addresses = [f'uint32_t {name if name != "queue" else "queuebase"}37 = old37 ? {q:#x} : {p:#x};'
                 for name, (p, q) in RAM.items()]
    code = code.replace('@addresses', '\n        '.join(addresses))
    for label in ('pop', 'send', 'write', 'svc', 'resume'):
        code = code.replace('@is_'+label, '('+' || '.join(f'site == {pc:#x}' for pc in sorted(set(SITES[label])))+')')
    for label in ('6', '9'):
        p, q = SITES['event'+label]
        code = code.replace('@lr'+label, f'(old37 ? {q+5:#x} : {p+5:#x})')
    for name in sorted(SITES, key=len, reverse=True):
        code = code.replace('@'+name, ' '.join(f'case {pc:#x}:' for pc in sorted(set(SITES[name]))))
    if '@' in code:
        raise ValueError('unresolved display probe')
    return calls(THUMB), code.encode()
