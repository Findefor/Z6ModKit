"""Read-only probes added to the existing Linux REC observer, stage 33."""
import inspect
from unittest.mock import patch

import run_nikon_ddc as ddc
from run_w8_selector import SITES, CONFIRM

SITES33 = {
    'dispatch_in': (0x10632aba, 0x1063471e), 'builder': (0x106bf32a, 0x106c2046),
    'callback': (0x1042fa24, 0x1042eb3c), 'display_write': (0x104dfb06, 0x104dc216),
    'send': (0x10205162, 0x10205162), 'receive': (0x102050c8, 0x102050c8),
    'controller': (0x1042fa6e, 0x1042eb86), 'device': (0x1042f7e2, 0x1042e8fa),
    'can_connect': (0x1042fb92, 0x1042ecaa), 'notify': (0x1042fc22, 0x1042ed3a),
    'retry': (0x1042fb78, 0x1042ec90), 'retry_arm': (0x1043148c, 0x104305a4),
    'retry_call': (0x1043143c, 0x10430554), 'service': (0x103fd344, 0x103fc238),
    'inhibit_device': (0x10633d7a, 0x106359de), 'read_device': (0x10633d82, 0x106359e6),
    'setter': (0x1035651a, 0x103555de), 'resolve': (0x10356548, 0x1035560c),
    'resolved': (0x1035654c, 0x10355610), 'schedule': (0x10353c02, 0x10352cca),
    'judge': (0x10459a96, 0x10458bc2), 'phase': (0x10319978, 0x10319004),
    'copy_src': (0x1045a710, 0x1045983c), 'copy_dst': (0x1045a714, 0x10459840),
    'lower': (0x1045a880, 0x104599ac), 'opener': (0x10488bca, 0x10487cfa),
    **{k: (SITES[k], CONFIRM[k]) for k in ('update', 'check_gate', 'worklist', 'rule', 'done')},
}
WIDE = {
    'rgb_init': (0x10362802, 0x10361d2a), 'refresh': (0x102686b6, 0x1026857a),
    'mode_input': (0x10315a2c, 0x103150b8), 'job_input': (0x10264962, 0x10264826),
    'builder9': (0x102ba3de, 0x102ba02a),
}
CAUSE = {
    'emit': (0x1022813a, 0x102280f2),
    'row_state': (0x10246f34, 0x10246df8), 'connect_guard': (0x10246ee4, 0x10246da8),
    'connection_post': (0x104ad882, 0x106381ca), 'connection_bit': (0x1053ffd6, 0x1053c4c6),
    'connect_call': (0x10543d10, 0x10540198), 'event': (0x104acc6a, 0x106375b2),
    'post': (0x104abd0e, 0x10636656), 'take': (0x104ac158, 0x10636aa0),
    'start_call': (0x10541c60, 0x1053e150), 'stop_call': (0x10541d70, 0x1053e260),
    'scheduler_in': (0x103e8e34, 0x103ea580), 'scheduler_gate': (0x103e8e88, 0x103ea5d4),
    'transfer': (0x10353ae6, 0x10352bae), 'transferred': (0x10353aec, 0x10352bb4),
    'dirty_notify': (0x1026d19c, 0x1026d060),
}
MASK = {
    'mask_set': (0x1022d37c, 0x1022d2ac), 'mask_clear': (0x1022d36a, 0x1022d29a),
    'gate_skip': (0x103e8ef2, 0x103ea63e),
}
MOVIE = {
    'movie_edge': (0x103f59f8, 0x103f708c),
    'movie_store': (0x103f5a00, 0x103f7094),
}
RING = {
    'dirty_test': (0x103ee7e8, 0x103eff0c), 'dirty_push': (0x103ee7f4, 0x103eff18),
    'ring_store': (0x10228a90, 0x102289e8), 'ring_count': (0x10228aae, 0x10228a06),
    'ring_get': (0x10228b50, 0x10228aa8), 'ring_call': (0x10228b52, 0x10228aaa),
    'dirty_worker': (0x103ee302, 0x103efa26),
}
WATCH = ('0x16a5', '0x1688', '0x16bf', '0x3300')


def observe33(self, state, reg, mem, cpu, snapshot, cells):
    import struct
    i = int(snapshot == 0xc296b808)
    tag = self.tag
    r = [reg(n) for n in range(16)]
    state['regs'] = r
    state['phase'] = mem((0xc1868a70, 0xc18685f0)[i]+0x12, 1)
    state['snap'] = [mem(snapshot+off, 1) for off in (0x36, 0x3d, 0x3e, 0x3f)]

    def words(ptr, n):
        return list(struct.unpack('<%dI' % n, cpu.read_memory(ptr, 4*n)))

    if extended in ('2', '3', '4', '5'):
        state['mask'] = mem((0xc1869838, 0xc18693b8)[i])
    if extended in ('3', '4', '5'):
        state['movie'] = mem((0xc23e2bbc, 0xc23dff1c)[i], 1)
    if tag in ('dirty_push', 'ring_store', 'ring_count', 'ring_get', 'ring_call', 'dirty_worker'):
        ring = (0xc23e3344, 0xc23e06a0)[i]
        count, head, last = words(ring+0xb40, 3)
        pos = (head + count) % 80
        state['ring'] = [ring, count, head, last, mem(ring+36*pos)]
        if tag == 'ring_get':
            state['entry'] = mem(r[0])
    if tag == 'row_state':
        state['row'] = [mem(r[0]+0x108), mem(r[0]+0x114, 1), mem(r[0]+0x118)]
    if tag in ('post', 'take'):
        base = r[4 if tag == 'post' else 3]
        state['latch'] = [mem(base+r[0]*4+off) for off in (0, (0xbb4, 0xba4)[i])]
    if tag in ('event', 'row_state', 'start_call', 'stop_call', 'scheduler_in'):
        state['parent'] = words(r[13], 48)
    if tag in ('resolved', 'resolve', 'scheduler_in', 'scheduler_gate', 'phase',
               'schedule', 'transfer', 'transferred', 'worklist', 'dirty_notify') and extended:
        pool = (0xc1866cd4, 0xc186685c)[i]
        buf = (0xc23b761c, 0xc23b499c)[i]
        count = mem(pool+0x34)
        state['pending'] = words(buf, count) if 0 < count <= 515 else []
        state['n'] = count
        state['gate113'] = mem((0xc23c8b6c, 0xc23c5ecc)[i])
        if tag == 'dirty_notify':
            state['dirty'] = words(r[1], min(mem(r[1])+1, 1025))
        if tag == 'transferred':
            state['copylist'] = words(buf+0x80c, count) if 0 < count <= 515 else []
    if tag in ('display_write', 'callback', 'selector', 'handler'):
        obj = mem(0xc1808084)
        state['display'] = [obj, mem(obj+0x2d0), mem(obj+0x2d4, 1)]
    if tag in ('send', 'receive', 'controller'):
        state['packet'] = words(r[int(tag == 'send')], 7)
    if tag in ('can_connect', 'retry', 'service', 'device', 'read_device', 'inhibit_device'):
        dev = (0xc1818be0, 0xc1818980)[i]
        row = mem(dev+0x154)
        state['device'] = [row, mem(dev+0x36c), mem(row+0x34) if row else 0,
                           mem(row+0x108) if row else 0, mem(0xc1811e50), mem(0xc1811e60)]
    if tag in ('dispatch_in', 'builder', 'selector', 'update', 'can_connect',
               'inhibit_device', 'notify', 'service', 'profile', 'schedule'):
        state['stack'] = words(r[13], 192)
    if tag == 'update':
        state['candidate'] = mem(r[0]+0x44, 1)
    if tag == 'resolve':
        state['keys'] = words(r[1], r[0])
    if tag == 'worklist':
        n = mem(r[5]+0x38)
        state['list'] = words((0xc23b7e28, 0xc23b51a8)[i], n) if n else []
    if tag == 'rule':
        state['args'] = words(r[1], 6)
    if tag == 'done':
        cap, n, keys, values = words(r[9], 4)
        state['collector'] = [words(p, n) for p in (keys, values)] if 0 < n <= cap else []
    if tag in ('copy_src', 'copy_dst', 'mode_input'):
        addr = r[{'copy_src': 1, 'copy_dst': 8, 'mode_input': 0}[tag]]
        state['config'] = [mem(addr+o, 1) for o in (0, 1, 0x107, 0xac, 0x46c, 0x46e, 0x46f, 0x4d8)]
        if tag != 'mode_input':
            import hashlib
            state['copy'] = hashlib.sha256(cpu.read_memory(addr, 0x33e8)).hexdigest()
    if tag == 'opener':
        state['preset'] = [mem(r[0]+0x66+off, 1) for off in range(3)]


def source(extended):
    code = inspect.getsource(ddc.observe_ddc)
    marker = "                if self.tag.endswith('_message'):"
    if code.count(marker) != 1:
        raise ValueError('unexpected REC observer')
    if extended == '5':
        # Continuous tracing of this shared queue can perturb boot. Arm its extra
        # probes only at accepted START; the underlying PC map is unchanged.
        arm = "    for tag, pc in sites.items():"
        if code.count(arm) != 1:
            raise ValueError('unexpected breakpoint setup')
        code = code.replace(arm, "    deferred = %r\n" % (tuple(RING),) + arm +
                            "\n        if tag in deferred: continue")
        code = code.replace(marker, """                if self.tag == 'accepted':
                    for tag in deferred:
                        hook = Observe('*%#x' % sites[tag], gdb.BP_HARDWARE_BREAKPOINT, internal=True)
                        hook.tag = tag
""" + marker)
    code = code.replace(marker, '                observe33(self, state, reg, mem, cpu, snapshot, cells)\n'+marker)
    return 'extended = %r\n' % extended + inspect.getsource(observe33) + '\n' + code + """
    for name in ('0x16a5', '0x1688', '0x16bf', '0x3300'):
        hook = Observe('*(unsigned int*)%#x' % cells[name], gdb.BP_WATCHPOINT,
                       wp_class=gdb.WP_WRITE, internal=True)
        hook.tag = name
"""


def main():
    import os
    extra = {**SITES33, **(WIDE if os.getenv('LAB_START_TRACE') else {})}
    extended = os.getenv('LAB_CAUSE', '')
    if extended:
        extra.update(CAUSE)
    if extended in ('2', '3', '4', '5'):
        extra.update(MASK)
    if extended in ('3', '4', '5'):
        extra.update(MOVIE)
    if extended in ('4', '5'):
        extra.update(RING)
    original, observer = inspect.getsource, source(extended)
    with patch.dict(ddc.REC_SITES, extra), patch.object(ddc, 'LIVE', (*ddc.LIVE, 0x3300)), \
            patch.dict(ddc.SCHEDULES, reverse_long='v@20,r@35,r@42'), \
            patch.object(inspect, 'getsource', lambda fn: observer if fn is ddc.observe_ddc else original(fn)):
        ddc.main()


if __name__ == '__main__':
    main()
