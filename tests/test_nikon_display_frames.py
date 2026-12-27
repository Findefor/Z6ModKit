"""Public controls for one-boot producer, result and visibility claims."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_display_frames as gate
import nikon_display_packets as probes
from test_nikon_decision_file import two_groups


class TestDisplayFrames(unittest.TestCase):
    def test_sites(self):
        tr, helper = probes.probes()
        self.assertIn(b'0xc0000000u) == 0x40000000u', helper)
        for i in range(2):
            pcs = probes.sites(i)
            self.assertEqual(len(set(pcs.values())), 22)
            for pc in pcs.values():
                self.assertEqual(tr.count(b'case %#x:' % pc), 1)
        self.assertNotIn(b'qemu_clock', helper)
        self.assertNotIn(b', true)', helper)

    def test_vcl(self):
        words = [2, 9, 6, 0xf0000000, 1, 21, 0xf0000006]
        digest = ['VC35', 'f0000006', '15', 'ok']
        gate.callback(words, digest, 'ok')
        for other, record in [(words, digest[:-1]+['foreign']),
                              (words[:-1]+[0xf0000007], digest), (words[:-1], digest)]:
            with self.assertRaises(ValueError):
                gate.callback(other, record, 'ok')

    def test_repeated_registration(self):
        rows = [dict(t=32_000_000_000+j, tag=name, regs=[9, 12, 0, 12])
                for j, name in enumerate(('refresh', 'job_input', 'stream_init', 'stream_builder',
                                          'stream_publish', 'stream_init'))]
        with patch.object(gate.graph.route, 'activation'), self.assertRaisesRegex(ValueError, 'different job'):
            gate.registration(rows, [], 'C1.70', {'t': 33_000_000_000, 'name': 'off'},
                              35_000_000_000, 38_000_000_000, {}, {})

    def test_bound_pop_and_bank(self):
        entries = [dict(pair=[100*n, 100*n+50]) for n in range(1, 22)]
        groups = [[entries[j+n] for n in (2, 0, 1)] for j in range(0, 21, 3)]
        hits = []
        for j, e in enumerate(entries):
            hit = dict(cpu=1, tag='offer', regs=[0, 0, 0xc1d41ca8, j+1], pos=j*3)
            y, c = e['pair']
            pop = dict(cpu=1, tag='pop', pos=j*3+1, ptr=0x130, data=[0x04380780, y, 1920, c, 1920],
                       regs=[0]*4+[1, 0, 0, j % 3]+[0]*5+[0x100, 0x103deb65])
            hits.extend([hit, pop])
            if j % 3 == 2:
                hits.append(dict(cpu=1, tag='encode', pos=j*3+2, ptr=0x104,
                                 regs=[3110400, 1920, 3, 0x104]+[0]*9+[0x100],
                                 data=[v for x in groups[j//3] for v in (3110400, *x['pair'])]))
        self.assertEqual(gate.refill(hits, entries, groups, 0), [1, 1, 1])
        pop['regs'][4] = 0
        with self.assertRaises(ValueError):
            gate.refill(hits, entries, groups, 0)
        pop['regs'][4] = 1
        groups[5].reverse()
        with self.assertRaises(ValueError):
            gate.refill(hits, entries, groups, 0)

    def test_schedules(self):
        cfg = dict(binary=gate.OBSERVER, build='C1.70', arm='late', schedule='after_wide',
                   settings=list(map(list, gate.ddc.request(1, 10, 'off'))), initial={})
        spec = dict(observer='wire', deadline=37600, timed=[])
        lines = ['LAB-HPD 1 22000', 'LAB-HPD 1 36000'] + [
            f'expeed6.keys: movie-record {edge} at {t} s'
            for edge, t in zip(('down', 'up')*2, ('35.000', '35.100', '38.000', '38.100'))]
        run = dict(keys='v@20,r@35,r@38')
        def pins(data):
            if data == b'{}':
                return gate.INPUTS['C1.70', 'off']
            return '5c9038ae1ac4e0cce1cc73060844706bfaa34bf800a66d9d8b04b0f3901bbe20'
        with patch.object(gate.fidelity, 'digest', side_effect=pins):
            gate.condition('A', cfg, run, spec, lines)
            for case in 'BHR':
                with self.assertRaises(ValueError):
                    gate.condition(case, cfg, run, spec, lines)
            for key, value in [('binary', 'foreign'), ('initial', {'scene': 'other'}),
                               ('schedule', 'single_162'), ('arm', 'drop')]:
                with self.assertRaises(ValueError):
                    gate.condition('A', dict(cfg, **{key: value}), run, spec, lines)
            with self.assertRaises(ValueError):
                gate.condition('A', cfg, run, spec, lines+lines[:1])

    def test_hidden_and_empty(self):
        for length, expected in [(14, 'FAIL'), (29, 'PASS')]:
            sources, samples = two_groups(length)
            result = gate.visible(samples, sources)
            self.assertEqual(result['visible_pair'], expected)
            self.assertEqual(result['continuity']['first_nonadvancing_sample'], 3)
            self.assertEqual(sources[0]['shown'], 14)
            sources[1].update(raw=None, verified=False)
            self.assertEqual(gate.visible(samples, sources)['visible_pair'], 'FAIL')

    def test_continuity_is_measured(self):
        samples = [dict(sample=k, source_read=k, presented=True) for k in (1, 2)]
        sources = [dict(index=k, verified=True, raw=k+5) for k in (0, 1)]
        self.assertEqual(gate.continuity(samples, sources)['status'], 'PASS')
        sources[1]['raw'] = 5
        self.assertEqual(gate.continuity(samples, sources)['status'], 'FAIL')
        sources[1]['verified'] = False
        self.assertEqual(gate.continuity(samples, sources)['status'], 'BLOCKED')

    def test_ambiguous_tail_does_not_replace_first_pair(self):
        sources, samples = two_groups(29)
        sources.append(dict(index=30, raw=None, verified=False, load=32, digest='other'))
        samples.append(dict(sample=31, kind='I_PCM', source_read=31, presented=True, ns=32))
        result = gate.visible(samples, sources)
        self.assertEqual((result['visible_pair'], result['visible_verified']), ('PASS', 2))
        sources[1].update(verified=False, raw=None)
        self.assertEqual(gate.visible(samples, sources)['coded_pair'], 'FAIL')

    def test_ring_to_file(self):
        lines, hits, nals = [], [], []
        i = 0

        def emit(tag, regs=(), words=(), state=None, ptr=0):
            if state:
                lines.append('IN35 %x %x c1d41b08 %x %x %x 0 0 0 0' %
                             (probes.sites(i)[tag], *state))
            hits.append(dict(tag=tag, cpu=1, pos=len(lines), regs=list(regs), ptr=ptr, data=list(words)))
            lines.append(tag)

        for k in range(30):
            nals.append((10*k, str(k)))
            lines.append(f'VF {k} nal')
            addr = 0xf0000000+100*k
            kinds = [9, 1] if k % 15 else [9, 7, 8, 5]
            words = [len(kinds)]+[v for j, kind in enumerate(kinds) for v in (kind, 10, addr+10*j)]
            emit('result', words=words)
            lines.append('VC35 %x a %d' % (addr+10*len(kinds)-10, k))
            ring = 0xc1d41f50
            p = ring+8+196*(k+1)
            emit('copied', [0]*4+[k+1, 0, 0, ring], words, ptr=p)
            emit('test', [4, 0, 0, 0, 0, 64], state=[4, k+1, k, k % 15])
            emit('stage', [0xc1d4a928+196*(k % 15), p, 196], words)
            emit('threshold', [0, k % 15+1, 15], state=[4, k+1, k+1, k % 15+1])
            if not k % 15:
                spans, packed = [], []
            spans.extend([addr, len(kinds)*10, 0, 0])
            packed.extend([addr+10*(len(kinds)-2), 20, int(k % 15 == 0), 0, 0, 0])
            if k % 15 == 14:
                emit('notice', [0x420c0003], [1, 400, *spans])
                emit('accepted', [1])
                emit('writer', words=[0, 400, *spans])
                emit('queued', [1])
                emit('request', [0, 0, 15], packed)
                emit('file', [0])
                for j in range(0, len(packed), 6):
                    emit('container', words=packed[j:j+6])
                    emit('stored', [0])
        self.assertEqual(gate.delivery(lines, nals, hits, i, 30)['file_entries'], 30)
        for tag, field, value in [('copied', 'ptr', 0), ('stage', 'data', []), ('test', 'cpu', 0),
                                  ('writer', 'data', [0, 0]), ('stored', 'regs', [1])]:
            hit = [x for x in hits if x['tag'] == tag][-1]
            with patch.dict(hit, {field: value}), self.assertRaises(ValueError):
                gate.delivery(lines, nals, hits, i, 30)

    def test_strict_common_order(self):
        old = ['TP 777 stop', 'FE34 12345', 'MP34 end', '  12 s of wall time for 48 virtual s']
        new = [old[0], 'EV37 extra', old[1], 'DC36 extra', 'SC35 extra', old[2]]
        self.assertEqual(gate.common(old, new), 3)
        for alternate in [new[:-1], new[::-1], ['TP 778 stop']+new[1:], new+['TP 777 stop']]:
            with self.assertRaises(ValueError):
                gate.common(old, alternate)

    def test_h_control_does_not_splice_other_runs(self):
        old = dict(build='C1.70', binary=gate.prod.EXPECTED, master='first')
        new = dict(old, binary=gate.OBSERVER)
        with TemporaryDirectory() as tmp:
            baseline, root = (Path(tmp)/name for name in ('baseline', 'current'))
            names = ('ddc.jsonl', 'events.jsonl', 'one.MOV')
            for d in (baseline, root):
                folder = d/'replay/record'
                folder.mkdir(parents=True)
                for name in names:
                    (folder/name).write_bytes(b'same')
                (folder.parent/'stream.json').write_bytes(b'same')
            baseline.with_suffix('.log').write_bytes(b'old')
            rows = [dict(t=11)]
            session = old, baseline/'replay/record', ['TP 11'], rows
            with patch.object(gate.movie, 'manual_session', return_value=session), \
                    patch.object(gate.ddc, 'host_status', return_value='PASS'), \
                    patch.object(gate.fidelity.cold, 'check_card'):
                args = baseline, root, new, ['SC35 additional', 'TP 11'], rows
                self.assertEqual(gate.compare_h(*args)['common'], 1)
                for field in ('master', 'build'):
                    with patch.dict(new, {field: 'foreign'}), self.assertRaises(ValueError):
                        gate.compare_h(*args)
                for name in (*names, '../stream.json'):
                    (folder/name).write_bytes(b'foreign')
                    with self.assertRaises(ValueError):
                        gate.compare_h(*args)
                    (folder/name).write_bytes(b'same')

    def test_internal_stop_is_not_the_second_physical_key(self):
        def hit(tag, t, phase=3, cpu=0, **extra):
            return dict(tag=tag, t=t, phase=phase, cpu=cpu, regs=[0]*16, **extra)

        keys = [hit('key', n, args=[0, 1]) for n in (1, 2)]
        dispatch, owner = hit('dispatch', 8, cpu=1), hit('decision', 9, cpu=1)
        dispatch['regs'][0:2] = [0xc23e06a4, 0x103eed7f]
        dispatch['regs'][14] = 0x10228aad
        owner['regs'][0:2] = [4, 0x103eed7f]
        owner['regs'][14] = 0x103eed85
        key, can = hit('key', 10, args=[2, 5]), hit('can', 11)
        key['regs'][14] = 0x1020d23f
        key['regs'][0] = can['regs'][5] = 0xc18193b4
        rows = [*keys, *[hit('phase', k+3, phase=k) for k in range(3)], hit('accepted', 7),
                dispatch, owner, key, can, hit('phase', 12), hit('finished', 13, phase=4)]
        self.assertEqual(gate.stop_input(rows, 'R', 1)['owner4'], 9)
        for obj, change in [(key, dict(args=[0, 1])), (owner, dict(phase=4)), (key, dict(t=6))]:
            with patch.dict(obj, **change), self.assertRaises((ValueError, IndexError)):
                gate.stop_input(rows, 'R', 1)

    def test_assigned_but_unwritten(self):
        packet = dict(ordinal=18, descriptor=0x1000, ns=4)
        planes = [gate.fidelity.digest(bytes(1920*h)) for h in (1080, 540)]
        read = dict(writer=None, generation=None, pair=['80000000', '801ffe00'],
                    programmed=[[8, 0x80000000], [9, 0x801ffe00]],
                    time=10, latest_raw=165, latest_w1=164, planes=planes)
        lease = gate.frames.load(15, read, packet, {}, [], 1, 13)
        lease['last_take'] = None
        lines = ['RS set 5 2244 4 80000000', 'RS set 14 2244 4 81000000']
        turn = dict(row=3, ns=6, wrote=True)
        producer = dict(release=7, halt=8)
        self.assertEqual(gate.untaken(lines, lease, [turn], producer)['assigned'], 5)
        for k in range(2):
            read['planes'] = planes.copy()
            read['planes'][k] = 'foreign'
            with self.assertRaises(ValueError):
                gate.frames.load(15, read, packet, {}, [], 1, 13)
        with self.assertRaises(ValueError):
            gate.untaken(lines, lease, [dict(turn, row=1)], producer)
