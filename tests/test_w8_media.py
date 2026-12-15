"""Public checks: interrupt or slot state alone does not attach a medium."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    from avc_w8_media import Bus, CD, CFG, GLUE, DBI
    from check_w8_media import TRACE, validate
finally:
    sys.path.pop(0)


class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = json.loads(TRACE.read_text())

    def falsify(self, *changes):
        for build, record in self.records.items():
            for change in changes:
                with self.subTest(build=build, edit=change):
                    item = deepcopy(record)
                    change(item, item['cases']['no_endpoint']['media'])
                    with self.assertRaises(AssertionError):
                        validate(item)

    def test_trace(self):
        self.assertEqual(set(self.records), {'C1.70', 'C1.62'})
        for item in self.records.values():
            validate(item)

    def test_mmio_scope(self):
        class CPU:
            def reg_read(self, reg):
                return 1

        cpu, bus = CPU(), Bus(True)
        self.assertEqual(Bus(False).read(cpu, 16, 4, CD), 0)
        self.assertEqual(bus.read(cpu, 16, 4, CD), 0x400)
        self.assertEqual(bus.read(cpu, 0x34, 4, CFG), 0xffffffff)
        self.assertEqual(bus.read(cpu, 0x58, 4, GLUE), 0x110000)
        for base, off in ((GLUE, 0x24), (DBI, 0x830)):
            bus.reg[base+off] = 7
            bus.write(cpu, off, 4, 2, base)
            self.assertEqual(bus.read(cpu, off, 4, base), 5)
        bus.read(cpu, 4, 1, DBI)
        with self.assertRaises(AssertionError):
            bus.report()

    def test_slot_packet_and_worker(self):
        self.falsify(lambda r, m: m['events'][4][-1].__setitem__(2, 1),
                     lambda r, m: m['turns'][1][3].pop(),
                     lambda r, m: r['cases']['held']['media']['events'].append(m['events'][6]),
                     lambda r, m: r['cases']['absent']['media']['slots'].clear())

    def test_pending_reply_is_not_consumption(self):
        self.falsify(lambda r, m: r['cases']['reply_pending']['media']['reply_changes'].clear(),
                     lambda r, m: r['cases']['reply_pending']['media']['before'].__setitem__(1, 0),
                     lambda r, m: m['reply_changes'].pop())

    def test_probe_is_not_a_usable_card(self):
        self.falsify(lambda r, m: m['bus']['cfg'][2].__setitem__(-1, 0),
                     lambda r, m: next(e for e in m['events'] if e[0] == 'reply').__setitem__(-1, 0),
                     lambda r, m: next(e for e in m['events'] if e[0] == 'attach').__setitem__(-1, 0x043a0080),
                     lambda r, m: m['events'][-1].__setitem__(-1, 1))

    def test_no_forced_setting_or_video_success(self):
        self.falsify(lambda r, m: r['prefix']['defaults']['events'][1].__setitem__(-1, 1),
                     lambda r, m: r['capture']['snapshot'].__setitem__(2, 1),
                     lambda r, m: r['capture']['submissions'][0].update(accepted=True),
                     lambda r, m: r['capture']['owners'].pop(),
                     lambda r, m: r.update(connected_mov='PASS'))
