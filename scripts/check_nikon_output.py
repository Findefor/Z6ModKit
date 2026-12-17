"""Join original display builder, lane handler and Full HD job queries in one CPU.

The caller supplies a lane request and schedules both original queues.
Only the queue's RTOS lock creation is modeled here, in addition to the
services already modeled by Replay. No physical switch or active display
or movie worker is replayed.
"""
import argparse
import json
from pathlib import Path
from typing import NamedTuple

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC

from check_nikon_joint import CASES, CTL, END, Replay, require_equal, validate as validate_joint
from check_nikon_profile import apply_saved_profile, profile_snapshot, validate_profile
from trace_card_avc import VIDEO


class Sites(NamedTuple):
    template: int
    enable_api: int
    disable_api: int
    init: int
    init_end: int
    lock_create: int
    drain_first: int
    drain_second: int
    enable_callback: int
    disable_callback: int
    enable: int
    disable: int
    set_bit: int
    clear_bit: int
    copy: int
    veto: int
    admission: int


SITES = {
    'C1.70': Sites(0xc23b8e94, 0x10636256, 0x106362c0, 0x10324a94, 0x10324aa4,
                  0x1035d164, 0x10228b46, 0x10315612, 0x103f04c2, 0x103f04d2,
                  0x1031fb46, 0x1031fc2a, 0x1035638e, 0x10356398,
                  0x1035d200, 0x10355b1e, 0x1034f484),
    'C1.62': Sites(0xc23b6214, 0x1063a77e, 0x1063a7e8, 0x10324120, 0x10324130,
                  0x1035c20c, 0x10228a9e, 0x10314c9e, 0x103f1be6, 0x103f1bf6,
                  0x1031f1d2, 0x1031f2b6, 0x10355452, 0x1035545c,
                  0x1035c2a8, 0x10354be2, 0x1034e54c),
}
RECORD, SNAPSHOT = END + 0x5800, END + 0x8000


def apply_output(g, *, full_builder=True, mask=2, disable=False):
    """Use live 168C for the display record, then schedule a lane request.

    This is intended after Replay.replay() and any requested Picture Control
    setup. No host writes to the display payload, movie gate, queue packets,
    template or snapshot. The host supplies the requested lane as an API
    argument; the original API derives the mask and enqueues it.
    `full_builder=False` retains the earlier choice-only record and admission.
    `disable=True` additionally schedules the matching native clear handler.
    """
    if mask not in (0, 2):
        raise ValueError('only the single-lane stimulus and its absence are tested')
    s = SITES[g.build]
    require_equal('initial template', g.word(s.template), 0)
    require_equal('initial admission', g.word(g.s.settings, 1), 1)
    require_equal('live movie mode', g.word(g.cell(0x168c)), 1)
    g.cpu.mem_write(RECORD, bytes(0x54))
    packets = []
    writes = {key: [] for key in ('admission', 'template', 'snapshot')}
    labels = {g.s.settings: 'admission', s.template: 'template', SNAPSHOT + 0xac: 'snapshot'}

    def write(cpu, _access, address, width, value, _):
        key = labels[address]
        writes[key].append([cpu.reg_read(UC_ARM_REG_PC), width, value])

    def packet(_cpu, pc, _width, _):
        pointer = g.reg(0)
        offset = 0 if pc in (s.enable_callback, s.disable_callback) else 8
        if offset:
            require_equal('dequeued handler pointer', g.word(pointer), pc | 1)
        packets.append([pc, g.word(pointer + offset)])

    def request(api):
        g.run(api, 0, int(bool(mask)), 0)
        g.run(s.drain_first)
        g.run(s.drain_second, 1)

    lock = g.cpu.hook_add(UC_HOOK_CODE, lambda *_: g.reply(1), begin=s.lock_create, end=s.lock_create)
    try:
        g.run(s.init, stop=s.init_end)
    finally:
        g.cpu.hook_del(lock)
    hooks = []
    try:
        for address in labels:
            hooks.append(g.cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=address, end=address))
        for pc in (s.enable_callback, s.disable_callback, s.enable, s.disable):
            hooks.append(g.cpu.hook_add(UC_HOOK_CODE, packet, begin=pc, end=pc))
        if full_builder:
            g.run(g.source['build'], RECORD)
            g.run(g.source['update'], RECORD)
            g.run(g.s.schedule, CTL + 0x100)
        request(s.enable_api)
        if disable:
            request(s.disable_api)
        snapshot = profile_snapshot(g, SNAPSHOT)
        v = VIDEO[g.build]
        mode = g.run(v.mode_selector, SNAPSHOT)
        job = g.run(v.job_selector, mode)
        live = [g.word(g.cell(key)) for key in (0x16a5, 0x1688, 0x16bf)]
        return {'record_movie': g.word(RECORD + 0x18, 1),
                'admission': g.word(g.s.settings, 1), 'template': g.word(s.template),
                'mask': mask, 'live': live, 'snapshot': snapshot,
                'mode': mode, 'job': job, 'packets': packets, 'writes': writes}
    finally:
        for hook in hooks:
            g.cpu.hook_del(hook)


def validate(build, row, *, full_builder=True, mask=2, disable=False):
    s = SITES[build]
    template = 4 if mask and not disable else 0
    enabled = full_builder and bool(template)
    expected = {'record_movie': int(full_builder), 'admission': 2 if full_builder else 1,
                'template': template, 'mask': mask, 'live': [0, 0, 0],
                'mode': 7 if enabled else 29, 'job': 9 if enabled else 6}
    for key, value in expected.items():
        require_equal(key, row[key], value)
    require_equal('snapshot format', row['snapshot']['format'], [0, 1, 4])
    require_equal('snapshot depth and profile flags', row['snapshot']['depth_tone'], [0, 0, 0, 0])
    require_equal('snapshot flags', row['snapshot']['flags'], 4 if enabled else 0)
    validate_profile(build, 'STANDARD', True, row['snapshot'])
    packets = [[s.enable_callback, mask], [s.enable, mask]]
    if disable:
        packets.extend([[s.disable_callback, mask], [s.disable, mask]])
    require_equal('original queue packets', row['packets'], packets)
    require_equal('admission writes', row['writes']['admission'], [[s.admission, 1, 2]] if full_builder else [])
    template_writes = [[s.set_bit, 4, 4]] if mask else []
    if mask and disable:
        template_writes.append([s.clear_bit, 4, 0])
    require_equal('template writes', row['writes']['template'], template_writes)
    snapshot_writes = [[s.copy, 4, template]]
    if not full_builder:
        snapshot_writes.append([s.veto, 4, 0])
    require_equal('snapshot writes', row['writes']['snapshot'], snapshot_writes)


CONTROLS = {
    'joint': {},
    'choice_only': {'full_builder': False},
    'no_lane': {'mask': 0},
    'lane_disabled': {'disable': True},
}


def run_cases(build, master):
    image = master.read_bytes()
    reports = {}
    for name, options in CONTROLS.items():
        replay = Replay(build, image, CASES['response'])
        validate_joint(build, 'response', replay.replay())
        apply_saved_profile(replay, 'STANDARD')
        row = apply_output(replay, **options)
        validate(build, row, **options)
        reports[name] = row
        replay.detach()
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not (args.master_170 or args.master_162):
        parser.error('supply at least one pinned stock EG master')
    if not __debug__:
        parser.error('do not run with -O')
    reports = {build: run_cases(build, path)
               for build, path in (('C1.70', args.master_170), ('C1.62', args.master_162))
               if path is not None}
    if args.json:
        print(json.dumps(reports, sort_keys=True))
    else:
        for build, cases in reports.items():
            summary = ', '.join(f'{name}={row["mode"]}/{row["job"]}' for name, row in cases.items())
            print(f'{build}: PASS {summary}')


if __name__ == '__main__':
    main()
