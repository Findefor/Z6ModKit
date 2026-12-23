"""Public controls for simultaneous RX, producer and writer witnesses."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_pcm_lifetime as pcm


class Lifetime(unittest.TestCase):
    def test_retirement_not_completion(self):
        block = pcm.markers.Block(0, 24024, 1000000, 501500000, 'c0000000')
        arm = 'RX arm 0 96096 0 1000000 501500000 c0000000 1 2'
        cancel = 'RC 2000000 0 c0000000 1 2 48 0'
        self.assertEqual(pcm.retirements([arm, cancel], {0: block}), ({0: 0}, {0: 2000000}))
        for invalid in ([arm], [arm, arm, cancel], [arm, cancel, cancel],
                        [arm, cancel, 'RX done 0 501500000 c0000000 0 hash'],
                        [arm, cancel.replace(' 2 48', ' 3 48')],
                        [arm, cancel.replace('48 0', '48 1')],
                        [arm, cancel.replace('48 0', '47 0')],
                        [arm, cancel.replace('2000000', '501500000')]):
            with self.assertRaises(ValueError):
                pcm.retirements(invalid, {0: block})

    def test_sites_and_order(self):
        events = [('head', [0, 12, 0, 307]), ('tail', [0, 1200, 0, 1243])]
        for build in ('C1.70', 'C1.62'):
            sites = pcm.sites(build)
            self.assertEqual(sites['sent'], pcm.service.sites(build)['submit'])
            trace = [f'TP {i} stop 1 {sites[k]} 0' for i, (k, _) in enumerate(events)]
            rows = pcm.timeline(trace, events, build)
            self.assertEqual(pcm.cuts(rows), (295, 43))
            for invalid in (trace[::-1], trace[1:], trace+[trace[0]], [s.replace('TP 1', 'TP 0') for s in trace]):
                with self.assertRaises(ValueError):
                    pcm.timeline(invalid, events, build)

    def test_fragmented_input_to_four_offers(self):
        from copy import deepcopy
        from types import SimpleNamespace
        build = 'C1.70'
        q = pcm.service.LAYOUT[build][0]+0x24
        c = pcm.CHUNK
        head, end = 295, 147
        skip, filled, last = 56640, 39456, 28224
        parts = [bytes([v])*n for v, n in enumerate((filled, c, c, c, last), 1)]
        data = b''.join(parts)+bytes(skip-last)
        blocks = {24024*i: SimpleNamespace(address=hex(0x100000+i*c), done=1) for i in range(5)}
        tail = dict(gap=4*24024, stale=last//4, zeros=(skip-last)//4, skip=skip//4)
        rows = []

        def emit(k, *args):
            rows.append((k, len(rows)+10, list(args)))

        dest = [0x400000+c*i for i in range(4)]
        emit('head', 0, 100, 0, 100+head)
        for i, part in enumerate(parts):
            src = 0x100000+i*c
            if i == 0:
                src += skip
            if i == 4:
                emit('branch', 1, src-c, c)
                emit('tail', 0, 500, 0, 500+end)
            flag = [0, 1, 1, 1, 2][i]
            emit('source', src, len(part), flag, [0x10390075, 0x103900E5, 0x1039016D][flag],
                 pcm.digest(part))
            emit('accepted', 1)
            if i:
                sig = pcm.digest(part[:skip])
                emit('copy', dest[i-1]+filled, src, min(len(part), skip), sig)
                emit('copied', sig)
            if i < 4:
                sig = pcm.digest(part[-filled:])
                emit('copy', dest[i], src+(skip if i else 0), filled, sig)
                emit('copied', sig)
            else:
                emit('pad', dest[3]+filled+last, 0, skip-last, None)
                emit('padded', pcm.digest(bytes(skip-last)))
                emit('drain', 1)
            if i:
                sig = pcm.digest(data[(i-1)*c:i*c])
                emit('offer', q, 0, dest[i-1], c, sig)
                emit('pushed', 1)
                emit('sent', dest[i-1], 4, 0, 24024, sig)
        emit('drain', 0)

        def audit(trace):
            return pcm.operations(trace, build, data, blocks, tail)

        self.assertEqual(audit(rows)['tail_ticks'], 147)
        for kind, field in [('source', 3), ('accepted', 0), ('copy', 2), ('copied', 0), ('pad', 1),
                            ('padded', 0), ('drain', 0), ('offer', 0), ('pushed', 0), ('sent', 3),
                            ('head', 1), ('tail', 3), ('branch', 0)]:
            bad = deepcopy(rows)
            values = next(v for k, _, v in bad if k == kind)
            values[field] = 'invalid' if isinstance(values[field], str) else values[field]+1
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                audit(bad)
