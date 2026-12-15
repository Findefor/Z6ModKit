"""Replay the stock output-2 status service; do not infer a DMA write from a callback."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import NamedTuple

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ
from unicorn.arm_const import UC_ARM_REG_SP as SP

from analyze_frame_producer import BUILDS, C162_PACKAGE, ROOT, STACK, STOP, load_master
from check_frontend_handoff import OWNER
from check_surface_producer import CALLBACK_CELL, SITES, STATUS_MASK, STATUS_WORD, initial_data
from fw_inspect import PATH as MASTER_170
from trace_card_format import ensure_page
from trace_card_wait import enter
from trace_frame_identity import code_hooks, return_from_service
from trace_mipu_registration import PC, R0, R1, format_hex, registers
from trace_mipu_wait import WaitTrace, word


CHECKPOINT = ROOT / 'docs/experiments/frontend-surface-trace.json'
SHADOW = 0xC1806830
PREVIEW = 0x20069A00
EVENT = 0x41072803
GROUP_STATUS = 0x20069870
EXPECTED_READS = [GROUP_STATUS, PREVIEW + 0x74, PREVIEW + 0x78, PREVIEW + 0x7C,
                  0x20069B78, 0x20069B7C]


class ServiceSites(NamedTuple):
    registration_args: int
    service: int
    dispatch: int
    read_output_2: int
    read_output_3: int
    readback_done: int
    mode_config: int
    event_state: int
    mask_ready: int
    set_flag: int


SERVICE = {
    'C1.62': ServiceSites(0x1020AA48, 0x1020A892, 0x1020A450, 0x102390F4, 0x102390FC, 0x10239100,
                          0xC1887C00, 0xC269CD08, 0x1023C5DC, 0x1035C41C),
    'C1.70': ServiceSites(0x1020AA4C, 0x1020A896, 0x1020A454, 0x102391B4, 0x102391BC, 0x102391C0,
                          0xC1888080, 0xC269F9C8, 0x1023C69C, 0x1035D374),
}


def service_sample(trace, build, irq_entry, status, index, mode, backing):
    """Call the installed service body at a known status, not a GIC interrupt."""
    cpu, sites = trace.cpu, SERVICE[build]
    callback = SITES[build].callback
    # Deliberately independent tags: neither index nor cursor selects the address.
    cursor = backing + 0x420
    trace.put(STATUS_WORD, 'I', status)
    trace.put(GROUP_STATUS, 'I', 0x15A)
    trace.put(PREVIEW + 0x70, '4I', mode, index, backing, cursor)
    trace.put(0x20069B78, '2I', 0x60000000, 0x60000100)
    mask = word(trace, SHADOW)
    events, reads, acknowledgements = [], [], []
    locals_base = None
    local_reads, external_stores = [], []
    in_callback = False
    observed = None

    def mark(cpu, pc, width, unused):
        nonlocal in_callback, locals_base, observed
        if pc == sites.dispatch or pc == callback:
            event, args = registers(cpu, R0, R1)
            assert event == EVENT
            events.append((pc, event, word(trace, args + 0x14)))
            in_callback = pc == callback
        elif pc == sites.read_output_2:
            selector, locals_base = registers(cpu, R0, R1)
            assert selector == 2 and locals_base == cpu.reg_read(SP)
            hooks.append(cpu.hook_add(UC_HOOK_MEM_READ, access, begin=locals_base, end=locals_base + 23))
        elif pc == sites.read_output_3:
            assert registers(cpu, R0, R1) == (3, locals_base + 12)
        elif pc == sites.readback_done:
            assert in_callback and locals_base is not None
            observed = trace.unpack(locals_base, '6I')

    def access(cpu, kind, addr, size, value, unused):
        if kind == UC_MEM_READ:
            if 0x20068000 <= addr < 0x2006A000:
                assert size == 4
                reads.append((cpu.reg_read(PC), addr, word(trace, addr)))
            if in_callback and locals_base is not None and addr < locals_base + 24 and addr + size > locals_base:
                local_reads.append((cpu.reg_read(PC), addr))
        elif addr == STATUS_WORD:
            acknowledgements.append((cpu.reg_read(PC), value))
        if in_callback and kind != UC_MEM_READ and not STACK - 0x200 <= addr < STACK:
            external_stores.append((cpu.reg_read(PC), addr, size))

    # Capture the end of the actual callback, rather than counting later dispatcher
    # stack accesses as accesses by the callback.
    def leave(cpu, pc, width, unused):
        nonlocal in_callback
        in_callback = False

    points = dict.fromkeys((sites.dispatch, callback, sites.read_output_2, sites.read_output_3,
                            sites.readback_done), mark)
    points[sites.readback_done + 2] = leave  # pop saved registers and return
    hooks = [
        cpu.hook_add(UC_HOOK_MEM_READ, access, begin=0x20068000, end=0x20069FFF),
        cpu.hook_add(UC_HOOK_MEM_WRITE, access, begin=1, end=STACK - 0x201),
        cpu.hook_add(UC_HOOK_MEM_WRITE, access, begin=STACK, end=0xFFFFFFFF),
    ]
    try:
        with code_hooks(trace, points):
            enter(trace, irq_entry, STOP, STACK, ())
    finally:
        for hook in hooks:
            cpu.hook_del(hook)
    masked = status & mask
    assert events == ([(sites.dispatch, EVENT, masked), (callback, EVENT, masked)] if masked else
                      [(sites.dispatch, EVENT, 0)])
    mmio_reads = [addr for _, addr, _ in reads]
    assert mmio_reads == [STATUS_WORD, 0x200682D0] + (EXPECTED_READS if masked else [])
    assert [value for _, value in acknowledgements] == [status]
    assert not local_reads and not external_stores
    expected = ((index & 255) << 8 | 0x5A, backing, cursor, 0, 0x60000000, 0x60000100)
    assert observed == (expected if masked else None)
    return dict(supplied_irq_status=status, supplied_preview_state=mode, supplied_index=index,
                irq_mask=mask, dispatch=events[0], callback=events[1] if masked else None,
                mmio_reads=reads, status_writebacks=acknowledgements, output_locals=observed,
                reads_of_output_locals=local_reads, callback_stores_outside_stack=external_stores)


def driver_context(data, build):
    s = SITES[build]
    t = WaitTrace(data, BUILDS[build][1])
    for address in (STATUS_WORD, PREVIEW, CALLBACK_CELL, 0xC18096C4):
        ensure_page(t, address)
    for address, length in ((0xC1806798, 0x234), (0xC18096C4, 0x28)):
        t.cpu.mem_write(address, initial_data(t, address, length))
    enter(t, s.bind_callback, s.bind_callback + 10, STACK, ())
    assert word(t, CALLBACK_CELL) == s.callback | 1
    return t


def route_model_line(data, build, writer):
    """Deliver only a line the pinned PPC unit tick actually asserted.

    Host dispatch from the original registration arguments; not a QEMU/ARM
    exception entry. Stop at the guest's flag helper without faking a return.
    """
    t = driver_context(data, build)
    sites, callback = SERVICE[build], SITES[build].callback
    for address in (sites.mode_config, sites.event_state):
        ensure_page(t, address)
    # Execute just the original mode-0 interrupt mask setup. The window ends
    # before the output-geometry function, address publication or any launch.
    owner = OWNER[build]
    with code_hooks(t, {owner.lock: return_from_service, owner.unlock: return_from_service}):
        enter(t, SITES[build].configure, sites.mask_ready, STACK, (0, 0))
    assert word(t, SHADOW - 4) == 0x180
    enter(t, sites.registration_args - 8, sites.registration_args - 4, STACK, ())
    irq, handler = registers(t.cpu, R0, R1)
    assert irq == 0x60

    def observe(cpu, pc, width, unused):
        event, block = registers(cpu, R0, R1)
        calls.append((pc, event, word(t, block + 0x10), word(t, block + 0x14)))

    runs = {}
    for branch in ('no_launch', 'enabled'):
        tick = writer['separate_ppc_tick'][branch]
        assert int(tick['group5_after'], 16) == 0
        lines = tick['irq_line_calls']
        if not lines:
            assert branch == 'no_launch'
            runs[branch] = dict(line_calls=[], guest_service=None)
            continue
        assert lines == [dict(intid=irq, level=1)]
        raw = int(tick['group4_after'], 16)
        assert raw == 0x80
        t.put(0x20068290, 'I', raw)
        calls = []
        with code_hooks(t, {callback: observe}):
            enter(t, handler & ~1, sites.set_flag, STACK, ())
        target, flags = registers(t.cpu, R0, R1)
        assert calls == [(callback, EVENT - 1, raw, 0)]
        assert word(t, sites.event_state + 0x3C) == 0x200
        assert (target, flags) == (sites.mode_config + 0xC, 0x04000000)
        runs[branch] = dict(line_calls=lines, guest_service=handler & ~1, callback=calls[0],
                            flag_helper_entry=sites.set_flag, flag_arguments=[target, flags])
    return runs


def replay(build, data, checkpoint):
    identity = checkpoint[build]
    assert identity['master_sha256'] == BUILDS[build][0] and identity['status'] == 'PASS'
    sites = SERVICE[build]
    t = driver_context(data, build)
    enter(t, sites.registration_args, sites.registration_args + 4, STACK, ())
    irq, thumb_entry = registers(t.cpu, R0, R1)
    assert irq == 0x61 and thumb_entry == sites.service | 1

    backing = int(identity['enabled']['surface']['backing_base'], 16)
    cases = {}
    for branch in ('enabled', 'command_absent'):
        binding = identity[branch]['callback_registration']
        _, addr, value = binding['status_mask_writes'][-1]
        mask = int(value, 16)
        assert int(addr, 16) == STATUS_MASK and mask == (0x0C000007 if branch == 'enabled' else 7)
        t.put(STATUS_MASK, 'I', mask)
        t.put(SHADOW, 'I', mask)
        # Reuse the no-launch checkpoint with the same pending bit as the
        # enabled run; do not induce a different result by withholding service.
        samples = [('bit26', 1 << 26, 0x102, 3)]
        if branch == 'enabled':
            samples = [('idle_index_1', 0, 1, 3), ('idle_index_2', 0, 2, 3),
                       *samples, ('bit27', 1 << 27, 0x102, 3),
                       ('bit26_state_changed', 1 << 26, 0x102, 0)]
        cases[branch] = {label: service_sample(t, build, sites.service, raw, index, state, backing)
                         for label, raw, index, state in samples}
    return dict(master_sha256=identity['master_sha256'], load_base=identity['load_base'],
                irq_registration=(irq, thumb_entry), callback_cell=CALLBACK_CELL,
                cases=cases, device_generated_status=None, architectural_irq_entry=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-162', type=Path, default=C162_PACKAGE)
    parser.add_argument('--master-170', type=Path, default=MASTER_170)
    parser.add_argument('--with-model', action='store_true', help='also run the pinned frontend writer and PPC line replay')
    parser.add_argument('--model-dir', type=Path, help='local pinned sources for --with-model')
    parser.add_argument('--check', type=Path, help='compare the full report with a saved JSON trace')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without -O')
    if args.model_dir and not args.with_model:
        parser.error('--model-dir requires --with-model')
    if args.with_model:
        command = [sys.executable, '-B', str(Path(__file__).with_name('check_frontend_model_writer.py'))]
        if args.model_dir:
            command.extend(['--model-dir', str(args.model_dir)])
        proc = subprocess.run(command, stdout=subprocess.PIPE, text=True)
        if proc.returncode:
            print(proc.stdout, file=sys.stderr)
            return proc.returncode
        writer = json.loads(proc.stdout)
    else:
        writer = None
    checkpoint = CHECKPOINT.read_bytes()
    if writer:
        assert writer['guest_trace_sha256'] == hashlib.sha256(checkpoint).hexdigest()
    saved = json.loads(checkpoint)
    guest = {}
    for build, master in [('C1.62', args.source_162), ('C1.70', args.master_170)]:
        try:
            data = load_master(master, build)
        except (OSError, ValueError, ImportError) as error:
            print(f'{build} BLOCKED: {error}', file=sys.stderr)
            return 2
        guest[build] = replay(build, data, saved)
        if writer:
            result = writer['results'][build]
            assert result['status'] == 'PASS' and result['master_sha256'] == saved[build]['master_sha256']
            guest[build]['model_line_delivery'] = route_model_line(data, build, result)
    report = dict(guest=format_hex(guest), model=writer)
    if args.check:
        try:
            expected = json.loads(args.check.read_text())
        except (OSError, ValueError) as error:
            print(f'BLOCKED: cannot read saved PREVIEW trace: {error}', file=sys.stderr)
            return 2
        if expected != report:
            print('FAIL: output differs from saved PREVIEW trace', file=sys.stderr)
            return 1
        print('PASS: C1.62 and C1.70 match the saved PREVIEW trace')
    else:
        print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
