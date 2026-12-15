"""Replay the route-0 display descriptor holder, separately from capture admission."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1

from analyze_frame_producer import BASE, BUILDS, CFG, OBJ, PIXELS, STACK, Trace
from check_avc_output import encode
from compare_hdmi_card import SITES


class HolderSites(NamedTuple):
    lookup: int
    root: int
    lock: int
    unlock: int
    callback: int
    image_context: int
    history: int
    retire: int

ROUTES = {
    'C1.62': HolderSites(0x103e2fc4, 0xc1d66d5c, 0x1035c268, 0x1035c262,
                         0x10264590, 0xc1864344, 0xc235b490, 0x103e3c28),
    'C1.70': HolderSites(0x103e3df4, 0xc1d697dc, 0x1035d1c0, 0x1035d1ba,
                         0x102646cc, 0xc18647bc, 0xc235e0d0, 0x103e4a58),
}


def holder(master: bytes, build: str) -> dict:
    """Use stock pack, enqueue, pop and callback; supply surfaces and task turns.

    Trace provides its clear/copy shims. This replay also bypasses locks and
    records the lower display call without driving a display device.
    No pixel memory is mapped, and no capture frame is supplied to the holder.
    """
    digest = sha256(master).hexdigest()
    if digest != BUILDS[build][0]:
        raise ValueError(f'not the stock {build} EG master: {digest}')
    sites = SITES[build]
    route = ROUTES[build]
    root, context = route.root, route.image_context
    t = Trace(master, BUILDS[build][1])
    cpu = t.cpu
    start = root & ~0xfff
    cpu.mem_map(start, (root+0x720-start+0xfff) & ~0xfff)
    for address in (context, route.history):
        cpu.mem_map(address & ~0xfff, 0x1000)
    t.run(route.lookup, 0)
    assert cpu.reg_read(UC_ARM_REG_R0) == root
    t.run(route.lookup, 1)
    assert cpu.reg_read(UC_ARM_REG_R0) == root + 0x720
    t.put(root+0xc, 'I', 8)  # capacity, read/write cursor initially zero
    t.put(root+0x5d8, 'B', 1)  # display route enabled
    t.put(root+0x5e4, 'I', 1)
    t.put(root+0x5fc, 'I', CFG+0x600)
    t.put(CFG+0x600, '2I', 8, 0xff)  # all eight selector positions admit a packet
    t.put(root+0x610, 'B', 1)  # enqueue's first-packet path
    t.put(context+0x20, 'I', 6)  # output address history capacity
    t.put(CFG+0xb4, '4H', 0, 0, 720, 404)  # display rectangle

    consume = sites.serialize - 0x126
    field = root+0x714
    display, events = [], []

    def observe(cpu, pc, _width, _unused):
        r0, r1 = cpu.reg_read(UC_ARM_REG_R0), cpu.reg_read(UC_ARM_REG_R1)
        if pc == route.callback:
            events.append((r0, t.unpack(r1, '2I'), t.unpack(field, '3I'),
                           t.unpack(context+0x64, 'I')[0]))
            return
        if pc == sites.dispatch:
            display.append((r0, t.unpack(r1+0xf4, '2I')))
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for address in (route.lock, route.unlock, route.callback, sites.dispatch):
        cpu.hook_add(UC_HOOK_CODE, observe, begin=address, end=address)

    t.run(consume, 0, 0)
    empty = t.unpack(field, '3I')
    assert empty == (0, 0, 0) and not events and not display

    holds = []
    slots = [root+0xf8+0x88*i for i in range(4)]
    for i, slot in enumerate(slots):
        y = PIXELS + 0x100000*i
        chroma = y + 0x80000
        t.put(OBJ, '2B', 2, 0)
        t.put(OBJ+4, '6H', 720, 720, 720, 404, 720, 404)
        t.put(OBJ+0x14, '2I', y, chroma)
        t.put(STACK, '2I', 0, 0)
        t.run(sites.pack, 0, CFG, CFG+0xb4, OBJ)
        queue_entry = root + 0x10 + 4*i
        assert t.unpack(queue_entry, 'I') == (slot,)
        assert t.unpack(slot+0x18, '2I') == (y, chroma)
        assert t.unpack(slot+0x84, 'I') == (route.callback | 1,)
        assert t.unpack(root+0x74, 'I') == (i+1,)
        t.run(consume, 0, 0)
        assert t.unpack(queue_entry, 'I') == (0,)
        assert display[-1] == (0, (y, chroma))
        assert events[-1][0:2] == (0x430f0005, (y, 0))
        assert not events[-1][2][0]  # callback runs before +714 is published
        holds.append(t.unpack(field, '3I'))
        expected = tuple(slots[max(0, i-2):i+1][::-1]) + (0, 0)
        assert holds[-1] == expected[:3]

    assert [row[0] for row in events] == [0x430f0005]*3 + [0x430f0009, 0x430f0005]
    assert events[-2][1:] == ((PIXELS, 0), (0, slots[2], slots[1]), 3)
    assert [row[-1] for row in events] == [0, 1, 2, 3, 3]
    assert t.unpack(context+0x64, 'I') == (4,)

    # The display-event worker can retire the oldest held descriptor without
    # rotating the other slots. Stop before its separate queue state checks.
    t.run(route.retire, 0, stop=route.retire+0x5c)
    retired = (slots[3], slots[2], 0)
    assert t.unpack(field, '3I') == retired
    assert events[-1] == (0x430f0009, (PIXELS+0x100000, 0), retired, 4)
    event_count = len(events)
    t.run(route.retire, 0, stop=route.retire+0x5c)
    assert len(events) == event_count and t.unpack(field, '3I') == retired

    # Rotation precedes the queue check. A nonzero fallback slot is not fresh.
    t.run(consume, 0, 0)
    without_new_packet = t.unpack(field, '3I')
    assert without_new_packet == (0, slots[3], slots[2])
    assert len(events) == event_count and len(display) == len(slots)

    return dict(status='PASS', build=build, sha256=digest, load_base=BASE, root=root,
                empty=empty, slots=slots, holds=holds, display=display, events=events,
                after_retire=retired, without_new_packet=without_new_packet)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('master', type=Path)
    args = parser.parse_args()
    print(json.dumps(encode(holder(args.master.read_bytes(), args.build)), indent=2))


if __name__ == '__main__':
    main()
