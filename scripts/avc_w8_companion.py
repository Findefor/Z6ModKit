"""Read-only observer of the mode-6 companion pool (not RAW or W8)."""

from contextlib import contextmanager
from typing import NamedTuple

from unicorn.arm_const import UC_ARM_REG_LR as LR

from check_pool_origin import contents
from trace_mipu_wait import R0, R1, R2, R4, R5, code_hooks, registers, word


LISTS = {0x10: 'rotation', 0x30: 'keyed', 0x50: 'staged', 0x70: 'history',
         0x90: 'pending', 0x130: 'secondary'}


class Sites(NamedTuple):
    pool: int
    constructor: int
    register: int
    reserve: int
    backing: int
    release: int
    append: int
    pop: int
    refresh: int
    copy: int
    refill: int
    type8: int
    single_gate: int
    single_read: int
    acquire: int
    assignment: int
    attach: int
    builder: int
    empty: int
    count: int
    copy_pending: int
    history: int
    copy_history: int
    dispose: int
    clear: int
    drain: tuple
    teardown: int


SITES = {
    'C1.62': Sites(0xc235bc30, 0x102cc806, 0x102cd0ca, 0x103077b4, 0x10307852,
                   0x103077fa, 0x1034b04a,
                   0x1034b174, 0x102cd070, 0x102cd064, 0x102ce02a, 0x1026527a, 0x10269a18, 0x10269a2c,
                   0x102ce0f8, 0x1026431a, 0x102643e8, 0x10264e96,
                   0x10264f0e, 0x10264f18, 0x102ce16e, 0x102ce0b6, 0x102ce0ec,
                   0x10266d22, 0x10266e76, (0x102cddbe, 0x102cde12, 0x102cde4a), 0x102cdcb2),
    'C1.70': Sites(0xc235e870, 0x102ccbba, 0x102cd47e, 0x10307fec, 0x1030808a,
                   0x10308032, 0x1034bf6e,
                   0x1034c098, 0x102cd424, 0x102cd418, 0x102ce3de, 0x102653b6, 0x10269b54, 0x10269b68,
                   0x102ce4ac, 0x10264456, 0x10264524, 0x10264fd2,
                   0x1026504a, 0x10265054, 0x102ce522, 0x102ce46a, 0x102ce4a0,
                   0x10266e5e, 0x10266fb2, (0x102ce172, 0x102ce1c6, 0x102ce1fe), 0x102ce066),
}


class Companion:
    def __init__(self, trace, build):
        self.trace = trace
        self.s = SITES[build]
        self.events = []
        self.addresses = {self.s.pool+offset: name for offset, name in LISTS.items()}
        self.sites = {name: getattr(self.s, name) for name in (
            'constructor', 'register', 'reserve', 'backing', 'release',
            'append', 'pop', 'refresh', 'copy',
            'refill', 'type8', 'single_gate', 'single_read', 'acquire', 'assignment',
            'attach', 'builder', 'empty',
            'count', 'copy_pending', 'history', 'copy_history', 'dispose', 'clear', 'teardown')}
        self.sites.update(zip(('drain_staged_history', 'drain_pending', 'drain_secondary'), self.s.drain))
        self.labels = {site: label for label, site in self.sites.items()}

    def describe(self, address):
        t = self.trace
        allocation, index, cached_base, transient = t.unpack(address+4, '4I')
        return dict(address=address, allocation=allocation, index=index, cached_base=cached_base,
                    transient=transient, span=t.unpack(allocation, '2I') if allocation else None,
                    metadata=t.unpack(address+0x14, '4HI'))

    def snapshot(self):
        """Use at a stable boundary, not mid-list mutation."""
        t, pool = self.trace, self.s.pool
        queues = {name: contents(t, addr) for addr, name in self.addresses.items()}
        kinds, lock, refresh, copy = t.unpack(pool, '4I')
        # +0x10 is not a disjoint free list: rotating entries can also appear
        # in pending/history and at frame+AC. Do not deduplicate references.
        descriptors = sorted({item for items in queues.values() for item in items if item})
        return dict(pool=pool, kinds=kinds, lock=lock, callbacks=(refresh, copy),
                    reserved_nodes={name: word(t, addr+0xc) for addr, name in self.addresses.items()},
                    queues=queues, descriptors=[self.describe(item) for item in descriptors])

    def report(self, frame):
        t = self.trace
        descriptor = word(t, frame+0xac)
        return dict(sites=self.sites, state=self.snapshot(), events=self.events.copy(),
                    frame=dict(address=frame, id=word(t, frame),
                               owner_mask=t.unpack(frame+0xc, 'B')[0], raw=word(t, frame+0x68),
                               raw_pool=word(t, frame+0x12c), w8=word(t, frame+0x94),
                               attachment=self.describe(descriptor) if descriptor else None))

    def observe(self, cpu, pc, width, unused):
        t, pool = self.trace, self.s.pool
        name = self.labels[pc]
        a, b, c = registers(cpu, R0, R1, R2)
        caller = cpu.reg_read(LR) & ~1
        details = {}
        if name in ('append', 'pop'):
            if a not in self.addresses:
                return
            members = contents(t, a)
            item = b if name == 'append' else (members[0] if members else 0)
            details = dict(queue=self.addresses[a], before=members, descriptor=item)
            if name == 'append' and a == pool+0x10 and item:
                details['object'] = self.describe(item)
        elif name == 'register':
            if c != pool:
                return
            details = dict(count=word(t, a+0xc), storage_entry=t.unpack(a, '4I'))
        elif name == 'backing':
            # This routine populates a companion backing record. The
            # original registration/refresh call sites distinguish it from
            # uses of the same constructor outside the pool.
            if caller not in (self.s.register+0x42, self.s.refresh+0x1e, self.s.refresh+0x48):
                return
        elif name == 'copy_history':
            if cpu.reg_read(R4) != pool:
                return
            details = dict(descriptor=self.describe(a), destination=b)
        elif name in ('refresh', 'copy'):
            # Only the registered pool's callback edges, not unrelated use
            # of the descriptor-copy routine.
            if name == 'refresh' and caller not in (self.s.refill+0x22, self.s.acquire+0x48):
                return
            if name == 'copy':
                if caller not in (self.s.copy_pending+0x24, self.s.history+0x38):
                    return
                details = dict(source=self.describe(a), destination=b, words=t.unpack(a, '8I'))
        elif name in ('refill', 'acquire', 'history', 'copy_pending'):
            if b != pool:
                return
        elif name == 'reserve':
            details = dict(config=a, requested=b, resource_id=0x19)
        elif name == 'release':
            details = dict(resource_id=0x19)
        elif name in ('constructor', 'teardown') or name.startswith('drain_'):
            if a != pool:
                return
        elif name in ('empty', 'count'):
            frame, needed = registers(cpu, R4, R5)
            details = dict(frame=frame, needed=needed, pending=contents(t, pool+0x90))
        elif name in ('single_gate', 'single_read'):
            arg = a if name == 'single_gate' else cpu.reg_read(R4)
            frame = word(t, arg+0xc)
            details = dict(argument=arg, frame=frame, skip=word(t, arg+4),
                           arg74=t.unpack(arg+0x74, 'B')[0],
                           descriptor=word(t, frame+0xac) if frame else 0)
        elif name in ('attach', 'clear'):
            frame = cpu.reg_read(R4)
            details = dict(frame=frame, before=word(t, frame+0xac),
                           after=a if name == 'attach' else cpu.reg_read(R5))
        else:
            details = dict(frame=a, mode=t.unpack(a+0xd, 'B')[0], descriptor=word(t, a+0xac))
        # Sequence identifies an observation, not a Nikon generation or image.
        self.events.append(dict(seq=len(self.events)+1, op=name, pc=pc, return_pc=caller,
                                regs=(a, b, c), **details))


@contextmanager
def observe_companion(trace, build):
    observer = Companion(trace, build)
    with code_hooks(trace, dict.fromkeys(observer.labels, observer.observe)):
        yield observer
