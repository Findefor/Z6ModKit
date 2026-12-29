"""Isolate the compiled RAM option in Unicorn, not a second UI observation."""
from hashlib import sha256
import struct

from check_nikon_cold import require


def controls(directory, build, expected):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

    blob = (directory/'menu.bin').read_bytes()
    require((sha256(blob).hexdigest(), len(blob)) == expected, 'not the observed guest module')
    symbols = {name: int(pc, 16) for pc, kind, name in
               (l.split() for l in (directory/'symbols').read_text().splitlines())}
    base, live, done = 0xd1000000, 0xd100f000, 0xd100c000
    lookup, phase, job = {'C1.70': (0x10620cce, 0xc1868a82, 0xc23780cc),
                          'C1.62': (0x1062118e, 0xc1868602, 0xc237544c)}[build]
    require(symbols['menu45_init'] == base and len({symbols[k] for k in ('on','off','cancel')}) == 3,
            'wrong entry symbols')

    def test(name, key, initial, target, *, state=0, registered=0, fail=False):
        cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        cpu.mem_map(base, 65536)
        cpu.mem_write(base, blob)
        for p in (lookup, phase, job):
            cpu.mem_map(p & ~4095, 4096)
        # No real display in this isolated control. Return a page without widgets.
        cpu.mem_write(lookup, b'\x70\x47')
        cpu.mem_write(live, bytes([initial]))
        cpu.mem_write(symbols['rows']+20, bytes([0xd1+initial]))
        cpu.mem_write(phase, bytes([state]))
        cpu.mem_write(job, bytes([registered]))
        injected = []

        def observe(uc, pc, width, data):
            if pc == lookup:
                uc.reg_write(UC_ARM_REG_R0, base+0xd000)
            if fail and not injected and uc.mem_read(live, 1)[0] != initial:
                uc.mem_write(live, bytes([initial]))
                injected.append(pc)

        cpu.hook_add(UC_HOOK_CODE, observe)
        cpu.reg_write(UC_ARM_REG_SP, base+0xb000)
        cpu.reg_write(UC_ARM_REG_LR, done+1)
        cpu.reg_write(UC_ARM_REG_R0, base+0xd000)
        cpu.reg_write(UC_ARM_REG_R1, key)
        cpu.emu_start(symbols[name]+1, done, count=400)
        kind = 7 if fail else 5 if name == 'cancel' else 6 if state or registered or key != 0x27e else 4
        require(bool(injected) == fail and cpu.reg_read(UC_ARM_REG_R0) == int(kind in (6, 7))
                and struct.unpack('<9I', cpu.mem_read(live, 36)) ==
                (target, 1, kind, key, initial, target, state, registered, 0xd1+target)
                and cpu.mem_read(symbols['rows']+20, 1)[0] == 0xd1+target, 'false UI commit')

    for initial, name in enumerate(('on', 'off')):
        test(name, 0x27e, initial, 1-initial)
        test(name, 0x27e, initial, initial, fail=True)
        test(name, 0x258, initial, initial)
        test('cancel', 0x257, initial, initial)
        test(name, 0x27e, initial, initial, registered=1)
        for state in range(1, 8):
            test(name, 0x27e, initial, initial, state=state)
    return 24
