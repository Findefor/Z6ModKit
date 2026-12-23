import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_drain import AccessUnit
import check_nikon_drain_stage as stage


def fixture():
    events, access_units, descriptors, spans = [], [], {}, []
    base, resume = stage.LAYOUT['C1.70']
    for i in range(63):
        kinds = (9, 7, 8, 5) if i % 15 == 0 else (9, 5)
        sizes = (6, 24, 9, 64) if i % 15 == 0 else (6, 64)
        data = bytes([i])*sum(sizes)
        access_units.append(AccessUnit(data, sizes))
        addr = 0xf0000000+0x1000*i
        records = [[kind, size, addr+sum(sizes[:j])] for j, (kind, size) in enumerate(zip(kinds, sizes))]
        descriptors[tuple(map(tuple, records))] = i
        count = i % 15+1
        events.extend([['result', records], ['stage', base+(count-1)*196, 196, records],
                       ['threshold', count, 15, count]])
        spans.append([addr, len(data), 0, 0])

    for start in range(0, 63, 15):
        members = spans[start:start+15]
        charge = sum(r[1] for r in members)+9
        if len(members) == 3:
            events += [['signal', 7, 3], ['signal', 8, 3], ['tail', 3, 3, resume], ['rounded', 3]]
        events += [['notice', [1, charge], members], ['accepted', 1]]
        if len(members) == 3:
            events += [['return', 0], ['other', 0x420c0001, 0]]
        events += [['writer', [0, charge], copy.deepcopy(members)], ['queued', 1]]

    for start in range(0, 60, 15):
        table = []
        for i in range(start, start+15):
            addr, n = spans[i][:2]
            sizes = access_units[i].nal_sizes
            packed = sizes[0]+sizes[-1]
            table.append([addr+n-packed, packed, int(i % 15 == 0), 0, 0, 0])
        events += [['request', table], ['file', 0]]
        for entry in table:
            events += [['container', entry.copy()], ['stored', 0]]
    return events, b''.join(au.data for au in access_units), access_units, descriptors


class NativeDrainTests(unittest.TestCase):
    def test_submitted_tail_stops_before_file_worker_request(self):
        result = stage.staging(*fixture(), 'C1.70')
        self.assertEqual(len(result['copied']), 63)
        self.assertEqual(result['writer_groups'], [15, 15, 15, 15, 3])
        self.assertEqual(result['file_groups'], [15]*4)
        self.assertEqual(result['published'], list(range(1, 61)))

    def test_fields_and_callback_bytes_cannot_be_substituted(self):
        for name, path in (('stage', [1]), ('threshold', [1]), ('tail', [1]), ('queued', [1]),
                           ('notice', [2, -1, 0]), ('request', [1, -1, 0]), ('container', [1, 0])):
            events, raw, aus, descriptors = fixture()
            row = [event for event in events if event[0] == name][-1]
            for i in path[:-1]:
                row = row[i]
            row[path[-1]] += 1
            with self.subTest(name=name), self.assertRaises(ValueError):
                stage.staging(events, raw, aus, descriptors, 'C1.70')
        events, raw, aus, descriptors = fixture()
        with self.assertRaisesRegex(ValueError, 'callback bytes'):
            stage.staging(events, raw[:-1]+b'\xff', aus, descriptors, 'C1.70')

    def test_zero_stage_destination_is_not_a_copy_witness(self):
        events, raw, aus, descriptors = fixture()
        next(row for row in events if row[0] == 'stage')[1] = 0
        with self.assertRaisesRegex(ValueError, 'different destination'):
            stage.staging(events, raw, aus, descriptors, 'C1.70')
