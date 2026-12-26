"""Read-only tracker of the stock FHD route across the falling HPD edge."""
import inspect
import os
from unittest.mock import patch

import run_nikon_lifecycle as life
from run_nikon_lifecycle import ddc

ROUTE = {
    'stream_init': (0x102bd486, 0x102bd0d2), 'stream_end': (0x102befe4, 0x102bec30),
    'stream_publish': (0x102bf070, 0x102becbc), 'stream_builder': (0x102bcbd0, 0x102bc81c),
    'refill_gate': (0x1026a456, 0x1026a31a),
    'submit34': (0x1026b232, 0x1026b0f6),
}
KEYS = dict(resume='v@20,r@39,r@42', brief='v@20,r@39,r@40', cross='v@20,r@36.086,r@42',
            edge='v@20,r@36.087,r@42', retry_edge='v@20,r@36.087,r@42,r@45',
            history='v@20,r@35,r@39,r@41.96',
            double_170='v@20,r@36.082,r@36.35,r@41', double_162='v@20,r@36.086,r@36.35,r@41',
            single_162='v@20,r@36.086,r@36.35', near_170='v@20,r@36.083,r@36.35',
            boundary_170='v@20,r@36.084,r@36.35,r@41', same_pair='v@20,r@36.086,r@36.35')
EXTRA = {**life.SITES33, **life.WIDE, **ROUTE, **ddc.W8_SITES}
OWNER = {
    'cancel_put': (0x1036ad8a, 0x1036a58e), 'cancel_get': (0x1038793c, 0x10386c28),
    'match34': (0x102e706c, 0x102e6d60), 'drain34': (0x102e7084, 0x102e6d78),
    'irq34': (0x102e719a, 0x102e6e8e), 'start34': (0x102e7234, 0x102e6f28),
    'dispatch34': (0x102e7c78, 0x102e796c), 'config34': (0x102e750e, 0x102e7202),
    'tables34': (0x102e823a, 0x102e7f2e),
}
TASK = {
    'post34': (0x103d2ed4, 0x103d20a4), 'take34': (0x103cf0ac, 0x103ce27c),
    'mode34': (0x103ce324, 0x103cd4f4), 'teardown34': (0x10266118, 0x10265fdc),
    'cancel34': (0x102c18de, 0x102c152a), 'notify34': (0x102e7210, 0x102e6f04),
}


def observe34(state, reg, mem, cpu, snapshot, cells, tag):
    import struct

    def words(ptr, n):
        return list(struct.unpack('<%dI' % n, cpu.read_memory(ptr, 4*n)))

    if tag in ('cancel_put', 'cancel_get', 'match34', 'drain34', 'start34', 'dispatch34'):
        state['owner_stack'] = words(reg(13), 80 if tag == 'cancel_put' else 12)
    if tag in ('start34', 'dispatch34'):
        state['command34'] = words(reg(int(tag == 'start34')), 7)
    if tag == 'tables34' and reg(1):
        state['sources34'] = words(reg(1), 6)
    i = int(snapshot == 0xc296b808)
    if tag in ('post34', 'take34', 'mode34', 'teardown34', 'cancel34'):
        ctl = (0xc1864cd0, 0xc1864858)[i]
        state['task34'] = [mem(ctl+k, 1) for k in (1, 2, 4, 5)]
        state['flags34'] = words((0xc18647bc, 0xc1864344)[i]+0x10, 5)
        state['task_stack'] = words(reg(13), 32)
    if tag == 'tables34' and reg(1):
        import hashlib
        state['planes34'] = [hashlib.sha256(cpu.read_memory(a, 410)).hexdigest() if a else None
                             for a in state['sources34']]
    if tag == 'refresh':
        frame = mem(reg(0)+0xc)
        cfg = mem(frame+0x144)
        state['frame34'] = [frame, mem(frame), mem(frame+0xd, 1), mem(frame+0x30),
                            mem(frame+0x34), mem(frame+0x270), cfg, mem(cfg+0xac),
                            mem(cfg+0x46c), mem(cfg+0x4d8, 1)]
    if tag == 'submit34':
        state['packet34'] = [mem(reg(0)+k) for k in (0, 4, 8)]+[mem(reg(4)+0xa8), mem(reg(4)+0x34)]
    if tag.startswith('stream_') or tag == 'refill_gate':
        state['registered9'] = mem((0xc23780c8, 0xc2375448)[i]+4)
        if tag == 'refill_gate':
            state['refill'] = [mem(reg(5)+0x10), mem(reg(6)+0xd, 1), mem(reg(6)+0x144)]


def source():
    code = life.source('')
    marker = "                if self.tag.endswith('_message'):"
    if code.count(marker) != 1:
        raise ValueError('unexpected probe hook')
    call = '                observe34(state, reg, mem, cpu, snapshot, cells, self.tag)\n'
    return inspect.getsource(observe34)+'\n'+code.replace(marker, call+marker)


def main():
    original, observer = inspect.getsource, source()
    sites = {**EXTRA, **(OWNER if os.getenv('LAB_OWNER34') else {})}
    if os.getenv('LAB_TASK34'):
        sites.update(TASK)
    with patch.dict(ddc.REC_SITES, sites), patch.object(ddc, 'LIVE', (*ddc.LIVE, 0x3300)), \
            patch.dict(ddc.SCHEDULES, KEYS), patch.dict(ddc.LONG_KEYS, KEYS), \
            patch.object(inspect, 'getsource', lambda fn: observer if fn is ddc.observe_ddc else original(fn)):
        ddc.main()


if __name__ == '__main__':
    main()
