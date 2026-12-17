"""Validate the public contrast or replay local stock slices / private C1.70 guests."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from check_w8_full_movie import check_card, check_clip, summarize
from check_w8_selector_input import check_shutdown_log
from run_w8_full_movie import MASTERS, PIN, RECORD
from trace_avc_profile_state import CASES, DISPLAY, SIGNAL, replay

TRACE = Path(__file__).resolve().parents[1]/'docs/experiments/avc-profile-state.json'
GATE, TAIL = 0x40000113, 0x40010000
DIGEST = '5a30617c5b7383d19ee515b1e411d17946c4349fbc558802a7e3ac0940baf510'


def parameters(build, items, off):
    """Distinguish a changed ROM pointer from changed values and changed stores."""
    assert len(items) == 2
    table = (0x11ab6a0c if build == 'C1.70' else 0x11a9e07c) + 520*off
    for item, (level, index, value) in zip(items, ((288, 54, 512), (480, 102, 538))):
        assert item == dict(
            mode=6, flags=0, format=[0, 0], snapshot=[off, 1-off, 1],
            preset=1, converted=[128]*3, group=1 if off else 3, level=level, index=index,
            loads=[[DISPLAY[build].read_matrix+i, table+4*index+i, value] for i in (0, 2)],
            controls=[value, 512, value], digest=DIGEST)


def validate_slices(build, report):
    assert set(report) == set(CASES)
    assert report['eligible']['repeat'] == dict(
        reads=[], events=[], codes=[], state=1, notice=[], sink=1, movie=1,
        lookup=[[1, 1, 1, 0, 0]], decision=[1], record=0, dirty=[[TAIL]], work=[[2, 0]],
        vectors=[], batch=[], stores=[], live=[0, 0, 1], dispatch=[])
    for name in (*CASES, 'off'):
        off = int(name == 'off')
        row = report['eligible']['off'] if off else report[name]
        pending = name in ('idle', 'short', 'read_error')
        request = int(name != 'no_request')
        ready = name in ('no_request', 'eligible')
        changed = ready or off
        expected = 0 if off else 2 if pending else 1
        assert row['reads'] == ([0] if name == 'read_error' else [] if pending or off else [0, 1])
        assert row['events'] == ([] if pending else [[expected, 18]])
        assert row['codes'] == ([] if pending else [SIGNAL])
        assert row['state'] == expected and row['notice'] == ([] if pending else [expected])
        assert row['sink'] == (0 if pending else {'other_oui': 3, 'no_422': 2}.get(name, 1))
        assert row['movie'] == int(name != 'still')
        lookup = [1, 1, int(row['sink'] == 1), 0, 0] if expected == 1 else [0]*5
        assert row['lookup'] == ([] if name == 'still' else [lookup])
        assert row['decision'] == [int(ready)] and row['record'] == int(not ready)
        assert row['dirty'] == ([[GATE, TAIL]] if changed else [[TAIL]])
        assert row['work'] == [[2, 19 if changed else 0]]
        assert row['vectors'] == ([[1, request, off, off, 0, 0]] if changed else [])
        assert row['live'] == [int(not ready), int(not ready), int(name == 'eligible')]
        assert row['batch'] == (([[0x16a5, off]] if changed else [])
                                + ([[0x1688, 1-off]] if changed and request else []))
        assert row['stores'] == ([[0x10101a8e, 1-off]] if changed and request else [])
        assert row['dispatch'] == ([[2*(1-off), 1-off]] if changed and request else [])
        if changed and request:
            parameters(build, row['parameters'], off)


def reduce_guest(rows, depth):
    """Bind each builder to its own record. Extra table users are not builders."""
    state = [depth, 1, 0, 1]
    packet = [0, 1, 0, 1, 0, 0]
    src = ['source', 0xc1d0d0bc, 2, 0]
    lookup = [['key', 1, 1], ['depth', depth, depth], src, ['fetch', 0], ['table', 0, 0, depth]]
    tags = [r[0] for r in rows]

    def tagged(tag):
        return [r[1:] for r in rows if r[0] == tag]

    assert set(tags) == set('initial monitor edge dispatch worklist rule done profile choice key '
                            'depth source fetch table decision stored check_gate start stop'.split())
    assert tags[:10] == ['initial', 'initial', 'dispatch', 'monitor', 'edge',
                         'worklist', 'worklist', 'rule', 'done', 'profile']
    assert tagged('initial') == [[0x104db431, 2]]*2
    assert tagged('monitor') == [[0, 2]] and tagged('edge') == [[0, 0]]
    assert tagged('dispatch') == [[v, None] for v in (0x42061015, 0x42061011, 0x42061001, 0x42061001)]
    work = tagged('worklist')
    assert work[:2] == [[0, 27, []], [1, 515, [40]]]
    assert len(work) == 18 and all(k == 2 and 0 <= n <= 515 and not hits
                                   for k, n, hits in work[2:])
    assert tagged('rule') == [[packet, state, 2]] and tagged('done') == [[1, 512, 31, [0x1688, 0]]]
    assert tagged('profile') == [[0, state, 2]]
    assert tagged('start') == [[1, state, 2]] and tagged('stop') == [[0, state, 2]]
    assert [t for t in tags if t in ('rule', 'done', 'profile', 'choice', 'start', 'stop')] == [
        'rule', 'done', 'profile', 'choice', 'choice', 'choice', 'start', 'stop', 'choice']
    assert tags.count('decision') == tags.count('stored') == tags.count('check_gate') == 4
    for i, index in enumerate(j for j, t in enumerate(tags) if t == 'choice'):
        pre = [['choice', 0, 0]] + (lookup if i else [['key', 0, 0]])
        p = rows[index+len(pre)][2]
        group = pre + [['decision', 0, p], ['stored', p, 1], ['check_gate', p, GATE, 1, 1]]
        assert p and rows[index:index+len(group)] == group
    for i, tag in enumerate(tags):
        if tag == 'source':
            assert rows[i:i+2] == [src, ['fetch', 0]]
        if tag == 'depth':
            assert rows[i-1:i+4] == lookup
    assert tags.count('key') == tags.count('depth')+1 == tags.count('table')+1
    assert tags.count('source') == tags.count('fetch')
    return dict(depth=depth, live=state, packet=packet, collector=tagged('done')[0],
                worklists=len(work), records=tags.count('choice'), source_reads=tags.count('source'),
                depth_reads=tags.count('depth'), edges=tagged('edge'), dispatch=tagged('dispatch'),
                profile=tagged('profile')[0][0], start=tagged('start')[0], stop=tagged('stop')[0])


def guest(root, depth):
    case = 'depth'+str(depth)
    folder = root/case/'nlog_requested'
    with (folder/'flash.img').open('rb') as flash:
        flash.seek(0x20000)
        assert sha256(flash.read(38750138)).hexdigest() == MASTERS['C1.70']
    raw = (folder/'events.jsonl').read_bytes()
    rows = [json.loads(row) for row in raw.splitlines()]
    result = reduce_guest(rows, depth)
    rc = int((root/(case+'.rc')).read_text())
    assert rc in (0, 1)
    check_shutdown_log((root/(case+'.log')).read_text(), 'C1.70', folder.name, RECORD, complete=rc == 0)
    if rc == 0:
        run = json.loads((folder/'run.json').read_text())
        assert run['events'] == rows and run['keys'] == RECORD and run['pin'] == PIN
    movie = root/(case+'.MOV')
    check_card(folder/'card.img', movie)
    clip = summarize(movie)
    check_clip(clip)
    result.update(exit=rc, events_sha256=sha256(raw).hexdigest(),
                  movie={k: clip[k] for k in ('bytes', 'sha256', 'samples', 'decoded', 'played', 'skips')})
    return result


def validate_guests(records):
    assert len(records) == 2
    for depth, record in enumerate(records):
        assert record['depth'] == depth and record['live'] == [depth, 1, 0, 1]
        assert record['packet'] == [0, 1, 0, 1, 0, 0] and record['collector'] == [1, 512, 31, [0x1688, 0]]
        assert record['records'] == 4 and record['worklists'] == 18 and record['profile'] == 0
        assert record['source_reads'] >= record['depth_reads'] >= 3 and record['edges'] == [[0, 0]]
        assert record['dispatch'] == [[v, None] for v in (0x42061015, 0x42061011, 0x42061001, 0x42061001)]
        assert record['start'] == [1, record['live'], 2] and record['stop'] == [0, record['live'], 2]
        movie = record['movie']
        assert movie['samples'] == movie['decoded'] == 51 and movie['played'] == 50 and movie['skips'] == 46
        assert record['exit'] in (0, 1) and movie['bytes'] > 0
        assert all(re.fullmatch('[a-f0-9]{64}', h) for h in (record['events_sha256'], movie['sha256']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    parser.add_argument('--guests', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without -O')
    paths = {'C1.70': args.master_170, 'C1.62': args.master_162}
    reference = json.loads(TRACE.read_text()) if TRACE.exists() else {}
    output = {}
    for build, path in paths.items():
        if path:
            image = path.read_bytes()
            report = {name: replay(image, build, case) for name, case in CASES.items()}
        else:
            report = reference[build]
        validate_slices(build, report)
        output[build] = report
        if not args.json:
            assert report == reference[build]
            print(build, 'stock replay' if path else 'public observations', 'PASS')
    records = [guest(args.guests, i) for i in (0, 1)] if args.guests else reference['guests']
    validate_guests(records)
    output['guests'] = records
    if args.json:
        print(json.dumps(output, separators=(',', ':')))
    else:
        print('C1.70 guest checks PASS; host exits:', [r['exit'] for r in records])


if __name__ == '__main__':
    main()
