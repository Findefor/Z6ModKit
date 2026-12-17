"""Hydrate an ordinary movie Picture Control in the stock HDMI Off replay.

A host supplies the saved movie selection and explicitly schedules the saved
record's native factory provisioning branch and native reload.
The generated settings are read back by the real format-snapshot getter and
converter. This is not a replay of a menu, job scheduling or pixel development.
"""
import argparse
import json
from pathlib import Path
from typing import NamedTuple

from check_nikon_joint import CASES, CTL, END, Replay, require_equal, validate as validate_joint
from trace_nlog_control import SITES as PICTURE
from unicorn import UC_HOOK_CODE


class Sites(NamedTuple):
    movie_index: int
    saved_slot: int
    reload: int


SITES = {
    'C1.70': Sites(0x103dc11e, 0x103d84aa, 0x103d911c),
    'C1.62': Sites(0x103db2ee, 0x103d767a, 0x103d82ec),
}
CHOICES = {'STANDARD': 1, 'NEUTRAL': 2}
PRESETS = {
    'C1.70': {'STANDARD': 0x119ef678, 'NEUTRAL': 0x119ef728},
    'C1.62': {'STANDARD': 0x119d6d28, 'NEUTRAL': 0x119d6dd8},
}
SELECTION, INHERIT_PHOTO = 0xc1e, 0xc1f
BOOT_MOVIE_PROVISION, BOOT_INDEX_READY, BOOT_AFTER_PROVISION = 0x102058d6, 0x102058e0, 0x10205904
FACTORY, READBACK, OUTPUT = END + 0x6000, END + 0x6100, END + 0x6200
SNAPSHOT = END + 0xa000
RECORD_SIZE = 0x54


def apply_saved_profile(replay, name, *, publish_record=True):
    """Select a stock preset on the same Replay CPU; do not write profile RAM."""
    sites = SITES[replay.build]
    selection = CHOICES[name]
    inherited = replay.run(0x10100490, INHERIT_PHOTO)
    require_equal('inherit photo selection', inherited, 0)
    require_equal('N-Log / HLG Off before load',
                  [replay.word(replay.cell(k)) for k in (0x1688, 0x16bf)], [0, 0])
    replay.put(CTL + 0xa00, SELECTION)
    replay.put(CTL + 0xa04, selection)
    replay.run(0x101005dc, CTL + 0xa00, CTL + 0xa04, 1, 1)
    replay.run(replay.s.dirty, 1, CTL + 0xa00)
    replay.run(replay.s.schedule, CTL + 0x100)
    saved = replay.run(0x10100490, SELECTION)
    require_equal('saved selection', saved, selection)
    if publish_record:
        # Enter the original movie-side branch with its two saved getters'
        # results. This executes index mapping, factory construction, slot
        # lookup and the stock property write without another host join.
        mapped, written = [], []

        def capture_index(_cpu, _pc, _width, _):
            mapped.append(replay.reg(0))

        def capture_write(_cpu, _pc, _width, _):
            written.append(tuple(replay.reg(i) for i in range(4)))

        hooks = [replay.cpu.hook_add(UC_HOOK_CODE, observe, begin=address, end=address)
                 for address, observe in ((BOOT_INDEX_READY, capture_index), (0x101006ca, capture_write))]
        try:
            replay.run(BOOT_MOVIE_PROVISION, stack=FACTORY, stop=BOOT_AFTER_PROVISION,
                       regs={5: inherited, 6: saved})
        finally:
            for hook in hooks:
                replay.cpu.hook_del(hook)
        index, = mapped
        key = replay.word(FACTORY + RECORD_SIZE, 2)
        require_equal('factory property write', written, [(key, FACTORY, RECORD_SIZE, 1)])
        expected = bytes(replay.cpu.mem_read(FACTORY, RECORD_SIZE))
        require_equal('factory record name', expected.split(b'\0', 1)[0].decode('ascii'), name)
        replay.run(0x101004ce, key, READBACK, RECORD_SIZE)
        require_equal('property record readback', bytes(replay.cpu.mem_read(READBACK, RECORD_SIZE)), expected)
    else:
        # The same saved input maps to the same slot without provisioning it.
        index = replay.run(sites.movie_index, saved, 1)
        require_equal('saved slot lookup',
                      replay.run(sites.saved_slot, index, FACTORY + 0x90,
                                 FACTORY + 0x94, FACTORY + 0x98), 1)
        key = replay.word(FACTORY + 0x90, 2)
    require_equal('movie record index', index, 0x32 + selection)
    require_equal('saved movie record key', key, 0xe00 + selection)
    require_equal('ordinary saved-settings reload', replay.run(sites.reload), 1)
    require_equal('inherit photo selection after load', replay.run(0x10100490, INHERIT_PHOTO), inherited)
    require_equal('N-Log / HLG Off after load',
                  [replay.word(replay.cell(k)) for k in (0x1688, 0x16bf)], [0, 0])
    return {'saved_selection': selection, 'record_index': index, 'record_key': key,
            'record_published': publish_record}


def profile_snapshot(replay, address=SNAPSHOT):
    """Inspect stock snapshot and convert the profile fields it actually contains."""
    result = replay.snapshot_report(address)
    if result['preset_pointer']:
        replay.run(PICTURE[replay.build].profile_convert, address + 0x4f0, OUTPUT, OUTPUT + 0x40)
        result['converted'] = list(replay.cpu.mem_read(OUTPUT + 4, 3))
    else:
        result['converted'] = None
    return result


def validate_profile(build, name, published, snapshot):
    """Reject IDs, names or pointers without the corresponding current parameters."""
    expected = {
        'STANDARD': (1, [140, 136, 132]),
        'NEUTRAL': (962, [136, 132, 130]),
    }
    preset_id, converted = expected[name] if published else (0, None)
    require_equal('name', snapshot['preset_name'], name if published else None)
    require_equal('id', snapshot['preset_id'], preset_id)
    require_equal('pointer', snapshot['preset_pointer'], PRESETS[build][name] if published else 0)
    require_equal('converted', snapshot['converted'], converted)


def run_cases(build, master):
    image = master.read_bytes()
    reports = {}
    for case, name, publish in (('missing_record', 'STANDARD', False),
                                ('standard', 'STANDARD', True),
                                ('neutral', 'NEUTRAL', True)):
        replay = Replay(build, image, CASES['response'])
        baseline = replay.replay()
        validate_joint(build, 'response', baseline)
        settings = apply_saved_profile(replay, name, publish_record=publish)
        after = profile_snapshot(replay)
        validate_profile(build, name, publish, after)
        for field in ('flags', 'format', 'depth_tone', 'rectangle'):
            require_equal(field, after[field], baseline['snapshot'][field])
        reports[case] = {'route': baseline['output'], 'before': baseline['snapshot'],
                         'after': after, 'settings': settings}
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
            summary = ', '.join(f'{case}={row["after"]["preset_name"]}/{row["after"]["converted"]}'
                                for case, row in cases.items())
            print(f'{build}: PASS {summary}')


if __name__ == '__main__':
    main()
