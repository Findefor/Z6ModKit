"""Compare a pinned #83 late MOV to observed linear and seed-repeat cold guests."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

import check_nikon_ctts_origin as origin
import check_nikon_mov_presentation as mov
from analyze_frame_producer import BASE, BUILDS
from check_nikon_ctts_origin import require
from check_nikon_pcm_origin import audio_chunks
from check_nikon_fidelity import envelope
from check_w8_full_movie import check_card
from relink_nikon_repeat import DIAGNOSTIC, MODE_ONLY
from relink_nikon_inputs import CONTROL
from w8_recorded_mov import _child, _track


WARNING = 'monitor: warning: Blocked re-entrant IO on MemoryRegion: expeed6.xdmac at addr: 0x0'
MODE = ('1 11109003 04008fe8 fe125800 00adf000 00030f04 00030f00 00000000')
SITES = {'C1.70': (0x103a5e98, 0x103a5f40, 0x103a60bc, 0x10295ebc),
         'C1.62': (0x103a516c, 0x103a5214, 0x103a5390, 0x10295c90)}


def digest(data):
    return sha256(data).hexdigest()


def encoder(build, image):
    """Execute the stock initializer, flag fragment and channel packer into scratch RAM only."""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
    from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1
    require(digest(image) == BUILDS[build][0], 'master hash')
    init, copy, fill, pack = SITES[build]
    scratch, sp, end = 0x80000000, 0x80001000, 0x80001f00
    param, table, registers = sp + 4, scratch + 64, scratch + 128
    results = []
    for mode in (copy, fill):
        cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        cpu.mem_map(BASE, (len(image) + 4095) & ~4095)
        cpu.mem_write(BASE, image)
        cpu.mem_map(scratch, 8192)

        def call(start, r0, r1=0, stop=end):
            for reg, val in [(UC_ARM_REG_SP, sp), (UC_ARM_REG_LR, end+1),
                             (UC_ARM_REG_R0, r0), (UC_ARM_REG_R1, r1)]:
                cpu.reg_write(reg, val)
            cpu.emu_start(start+1, stop, count=128)
            require(cpu.reg_read(UC_ARM_REG_PC) == stop, 'fragment did not return')

        call(init, param)
        call(mode, 0, stop=mode+6)
        require(cpu.mem_read(param+14, 1)[0] == len(results), 'source flag')
        cpu.mem_write(param, struct.pack('<III', 0xadefff, 0x04008fe8, 0xfe125800))
        cpu.mem_write(scratch+4, struct.pack('<I', table))
        cpu.mem_write(table, struct.pack('<7I', *(registers+4*i for i in range(7))))
        call(pack, scratch, param)
        results.append(struct.unpack('<7I', cpu.mem_read(registers, 28)))
    require(results == [(0xadefff, 0x04008fe8, 0xfe125800, source, 0x30f00, 0, 0x9000)
                        for source in (0x30f00, 0x30f04)], 'unexpected source or destination mode')
    return results


def survey(lines, build, repeat):
    marker = f'Case: {build} record'
    require(lines.count(marker) == 1, 'ambiguous guest')
    rows = [s for s in lines[lines.index(marker)+1:] if s.startswith('XD ')]
    hits = [s for s in rows if ' fe125800 ' in s]
    tail = ('1 0 0 0000000000000000 0000000000000000' if repeat else
            '0 4 0 0000000000000000 ffffffffffffffff')
    require(hits == [f'XD {MODE} {tail}'], 'ambiguous or different seed, mode, read or write')
    require(not any(s.startswith('XD ') and ' fe125800 ' in s for s in lines[:lines.index(marker)]),
            'unexpected defaults fill')
    others = [s.split() for s in rows if s not in hits]
    require(all(len(v) == 12 and v[2] == '11109003' and v[6] in ('00030f00', '00030f04')
                and v[7:] == ['00030f00', '00000000', '0', '0', '0'] for v in others),
            'unreviewed control transfer')
    fixed = [v for v in others if v[6] == '00030f04']
    require(all(int(v[3], 16) == 0x4008fe0 + 8*int(v[1]) for v in fixed), 'different seed source')
    require(not others if repeat else len(others) > len(fixed) == 1, 'missing controls or wrong arm')
    return dict(other_linear_mode=len(others)-len(fixed), other_seed_mode=len(fixed))


def load(root, binary):
    raw = root.with_suffix('.log').read_bytes()
    lines = raw.decode().splitlines()
    fixture, folder, _ = envelope(root/'replay', root.with_suffix('.log'))
    require(fixture['case'] == 'record' and not fixture['quit_resets'], 'not a complete record guest')
    movie = folder/'DSC_0001.MOV'
    check_card(folder/'card.img', movie)
    data = movie.read_bytes()
    require(json.loads(lines.pop()) == fixture and fixture['binary'] == binary
            and fixture['final']['DSC_0001.MOV'] == digest(data)
            and not any(s.startswith(('LN fault', 'MF ', 'CT ')) for s in lines), 'unbound guest')
    return digest(raw), lines, fixture, data


def projection(lines, repeat, *, binary='monitor'):
    """Keep the transfer in place relative to the exact parent observations."""
    warning = WARNING.replace('monitor:', binary+':', 1)
    require(lines.count(warning) == int(not repeat), 'unexpected self-read warning')
    result, witnessed, position = [], False, None
    for s in lines:
        if s.startswith(('XD ', 'XM ')):
            if ' fe125800 ' in s:
                require(not witnessed, 'duplicate workspace transfer')
                witnessed = True
                if repeat:
                    position = len(result)
                else:
                    require(position == len(result), 'wrong linear transfer position')
        elif s == warning:
            position = len(result)
        elif ' s of wall time for ' not in s:
            result.append(s)
    require(witnessed or not repeat, 'missing repeat witness')
    return result, position


def track(data, kind):
    moov = mov.one(mov.boxes(data), 'moov')
    matches = []
    for box in mov.boxes(data, moov.body, moov.end):
        if box.kind == 'trak':
            media = _child(data, box, 'mdia')
            h = _child(data, media, 'hdlr').body
            if data[h+8:h+12] == kind:
                matches.append((box, media))
    require(len(matches) == 1, 'ambiguous track')
    return matches[0]


def pcm(data):
    sound, _ = track(data, b'soun')
    details, _ = _track(data, sound)
    require((details['sample_rate'], details['channels'], details['depth']) == (48000, 2, 16),
            'unexpected PCM')
    return details, audio_chunks(data, {'audio': details})


def compare_bytes(left, right, count):
    """All changed bytes must be in CTTS counts or top-level free payload."""
    require(len(left) == len(right), 'file size changed')
    top = list(mov.boxes(left))
    gap, mdat = (mov.one(top, name) for name in ('free', 'mdat'))
    require(left[mdat.body:mdat.end] == right[mdat.body:mdat.end], 'mdat differs')
    # Derive count positions from the actual video track, not a marker in sample data.
    _, video = track(left, b'vide')
    ctts = _child(left, _child(left, _child(left, video, 'minf'), 'stbl'), 'ctts')
    offsets = [ctts.body+11+8*i for i in range(2*count//3)]
    cursor = 0
    for pos in offsets:
        require(left[cursor:pos] == right[cursor:pos] and right[pos] == left[pos]+1, 'count delta')
        cursor = pos+1
    require(cursor < gap.body and left[cursor:gap.body] == right[cursor:gap.body]
            and left[gap.end:] == right[gap.end:], 'non-count metadata changed')
    return dict(mdat=digest(left[mdat.body:mdat.end]), count_bytes=len(offsets),
                free_changed=sum(a != b for a, b in zip(left[gap.body:gap.end], right[gap.body:gap.end])))


def clocks(video, count, repeat):
    rows = [(1, 3003), (2, 0)] if repeat else [(0, 3003), (1, 0)]
    require(video['ctts']['assigned'] == (count if repeat else count//3)
            and video['ctts']['version'] == 0 and video['ctts']['rows'] == rows*(count//3)
            and video['stts'] == [(count, 1001)] and video['timescale'] == 30000
            and video['elst']['rows'] == [(count*1001, 1001, 1, 0)], 'stored timing')
    require(len(video['samples']) == count, 'sample count')
    for i, s in enumerate(video['samples']):
        expected = 1001*i
        offset = 3003 if repeat and not i % 3 else 0
        pts = expected+offset if repeat or i < count//3 else None
        require((s['dts'], s['pts'], s['poc'], s['idr']) == (expected, pts, 2*(i % 15), not i % 15),
                'DTS, PTS or POC')
    return video['ctts']['assigned']


def readback(root, video, repeat):
    results = []
    for ignore in (True, False):
        run = mov.probe(root/'replay/record/DSC_0001.MOV', video, ignore)
        require(not run['frame_pts_missing'] and not run['frame_pts_differences']
                and run['frame_order_matches_poc'] and run['frame_order_matches_container'] is (not repeat),
                'different or incomplete decoded order')
        results.append(dict(ignore_edits=ignore, shown=len(run['frames']), verdict=mov.verdict(run),
                            estimate_differences=len(run['best_effort_differences'])))
    return results


def mode_comparison(control, mode, build, expected):
    """Independent simultaneous #78 pair with no hardcoded guest address in the implementation."""
    pins = {'C1.70': '5898e8bae30065aaf66e12d0081d07264b811747fc2973673c98172375bae206',
            'C1.62': '83c0169568ef880aa068f0a93a9d865497ae2caff912b27d0d3b40b357135a91'}
    pin, old, before, left = load(control, CONTROL)
    proof, new, after, data = load(mode, MODE_ONLY)
    require(pin == pins[build] and before['schedule'] == 'simultaneous'
            and before['build'] == build and digest(left) == origin.PINS[build, 'simultaneous'][1],
            'wrong #78 guest')
    require(after == dict(before, binary=MODE_ONLY, final=dict(before['final'], **{'DSC_0001.MOV': expected}))
            and digest(data) == expected, 'different mode-only result')
    marker = f'Case: {build} record'
    require(new.count(marker) == 1, 'unbound mode guest')
    hits = [s for s in new if s.startswith('XM ')]
    second = 'fd546440 00016320' if build == 'C1.70' else 'fd54b0c0 000116a0'
    require(hits == ['XM 1 04008fe8 fe125800 00adf000', 'XM 0 04008fe0 '+second]
            and new.index(hits[0]) > new.index(marker), 'mode-only scope')
    require(projection(old, False, binary='qemu-system-arm') ==
            projection(new, True, binary='qemu-system-arm'),
            'changed #78 projection')
    return dict(control=pin, capture=proof, matches=hits)


def compare(parent, linear, repeat, build):
    paths = parent, linear, repeat
    require(len({p.resolve() for p in paths}) == 3, 'self-comparison')
    base, old, original, left = load(parent, origin.PARENT)
    key = build, original['schedule']
    require((base, digest(left)) == origin.PINS[key] and original['build'] == build
            and not any(s.startswith('XD ') for s in old), 'wrong #83 parent')
    a, first, fa, exact = load(linear, DIAGNOSTIC)
    b, second, fb, right = load(repeat, DIAGNOSTIC)
    require(len({base, a, b}) == 3 and fa == dict(original, binary=DIAGNOSTIC) and left == exact
            and fb == dict(fa, final=dict(fa['final'], **{'DSC_0001.MOV': digest(right)})),
            'unexpected A/B inputs or outputs')
    observations = [survey(lines, build, flag) for lines, flag in [(first, False), (second, True)]]
    require(projection(old, False) == projection(first, False) == projection(second, True),
            'observer changed the prior journal')
    count = 81 if key[1] == 'after_wide' else 78
    changes = compare_bytes(left, right, count)
    sound, chunks = pcm(left)
    require((sound, chunks) == pcm(right), 'PCM tables or payload changed')
    before, after = mov.inspect(left), mov.inspect(right)
    return dict(build=build, schedule=key[1], observers=[a, b], transfers=observations, changes=changes,
                assigned=[clocks(v, count, flag) for v, flag in [(before, False), (after, True)]],
                pcm_frames=sound['sample_count'], pcm_chunks=len(chunks),
                delta_fifths=5*sound['sample_count']-8*1001*count,
                linear=readback(linear, before, False), repeated=readback(repeat, after, True),
                mov=[digest(left), digest(right)])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=SITES)
    for arg in ('master', 'parent', 'linear', 'repeat'):
        parser.add_argument('--'+arg, type=Path, required=True)
    parser.add_argument('--mode-pair', nargs=2, type=Path, metavar=('ROW', 'MODE'))
    args = parser.parse_args()
    require(__debug__, 'assertions required')
    encoded = encoder(args.build, args.master.read_bytes())
    report = compare(args.parent, args.linear, args.repeat, args.build)
    if args.mode_pair:
        require(report['schedule'] == 'simultaneous', 'mode-only control is lever 22')
        report['mode'] = mode_comparison(*args.mode_pair, args.build, report['mov'][1])
    print(json.dumps(dict(descriptors=encoded, **report), indent=2))
