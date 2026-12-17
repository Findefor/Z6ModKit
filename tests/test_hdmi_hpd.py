"""Public HPD controls: no board, firmware or video files."""
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1]/'scripts'), *sys.path]):
    import check_hdmi_hpd as check
    import run_w8_profile_state as run


class HdmiHpdTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(check.TRACE.read_text())

    def test_public_and_reject_wrong_master(self):
        check.validate(self.report)
        with self.assertRaises(ValueError):
            check.check_master(b'wrong')

    def test_identical_default_probe_set_after_detail(self):
        sites = []
        with patch.object(run.selector, 'capture', lambda *args: sites.append(dict(run.selector.SITES))):
            run.capture(None, None, None, 0)
            run.capture(None, None, None, 0, transport=True)
            run.capture(None, None, None, 0)
        self.assertEqual(sites, [run.SITES, {**run.SITES, **run.TRANSPORT}, run.SITES])
        self.assertEqual([len(set(s.values())) for s in sites], [24, 32, 24])

    def test_transport_probes_read_registers_and_ram_not_mmio(self):
        handles, log = [], StringIO()
        registers = {'$r0': 0x2017f810, '$r1': 0x104, '$r4': 2, '$r13': 0xc3000000}
        memory = {(0xc18012a1, 1): 0x50, (0xc1801298, 4): 8,
                  (0xc1808034, 4): 3, (0xc3000000, 4): 7}

        class Capture:
            def __init__(self, site, kind, internal):
                handles.append(self)

        def read(address, size):
            return memory[address, size].to_bytes(size, 'little')

        gdb = SimpleNamespace(Breakpoint=Capture, BP_HARDWARE_BREAKPOINT=1,
                              parse_and_eval=registers.__getitem__,
                              selected_inferior=lambda: SimpleNamespace(read_memory=read))
        with patch.dict(sys.modules, gdb=gdb), patch('builtins.open', return_value=log):
            run.probes(run.TRANSPORT, ())
            for handle in handles:
                if handle.tag != 'command':
                    registers['$r0'] = 1
                else:
                    registers['$r0'] = 0x2017f810
                self.assertFalse(handle.stop())
        self.assertEqual([json.loads(line) for line in log.getvalue().splitlines()], [
            ['config_return', 1], ['prepare_return', 1], ['command', 0x2017f810, 4, 0x50, 8],
            ['irq_status', 2], ['completion', 1, 0x104], ['wait_return', 1, 3, 7],
            ['base_return', 1], ['setup_return', 1]])

    def test_hpd_is_constant_only_within_each_boot(self):
        def boot(name, values):
            return f'Case: C1.70 {name}\n' + ''.join(
                f'HP {i} 16 1 0 {v}\n' for i, v in enumerate(values))

        base = boot('defaults', [0]*4)
        one = boot('nlog_requested', [2]*4)
        self.assertEqual(check.samples(base+one, True)['nlog_requested']['reads'], 4)
        for log in (base.replace('0 0\n', '0 2\n', 1)+one, base+one.replace('0 2\n', '0 0\n', 1),
                    base+one.replace('16 1 0', '16 1 1'), base+one.replace('16 1 0', '16 2 0'),
                    base+one.replace('HP 2', 'HP 0'), base+one+'HP truncated\n',
                    one+base, base+base+one, one):
            with self.subTest(log=log), self.assertRaises(AssertionError):
                check.samples(log, True)
        with self.assertRaises(AssertionError):
            check.samples(base+one, False)

    def test_no_relabelled_probe_or_success(self):
        unit = self.report['high-detail']['path']['observed']
        for pos, event in enumerate(unit):
            wrong = deepcopy(unit)
            wrong[pos][1] ^= 1
            with self.subTest(tag=event[0]), self.assertRaises(AssertionError):
                check.transport(unit+wrong+unit, 'high-detail')
        for flow in (unit[:-2]+unit, unit+[['completion', 1, 0x800000]],
                     unit+[['irq_status', 2]], unit+[['publish', 0]], unit[::-1]):
            with self.subTest(flow=flow), self.assertRaises(AssertionError):
                check.transport(flow, 'high-detail')
        with self.assertRaises(AssertionError):
            check.transport(unit, 'high')
        with self.assertRaises(AssertionError):
            check.transport(unit[:2], 'low')

    def test_no_conflated_progress_or_false_endpoint(self):
        for case, key, field, value in (
                ('high', 'profile', 'profile', 2), ('low', 'profile', 'depth', 1),
                ('high-detail', 'profile', 'live', [0, 1, 1, 1]),
                ('high', 'profile', 'dispatch', [[0x4206101e, 1]]),
                ('high-detail', 'profile', 'stop', [0, [0, 1, 0, 1], 1]),
                ('high-detail', 'movie', 'played', 51), ('low', 'movie', 'decoded', 50),
                ('high', 'path', 'repeats', 0), ('high-detail', 'path', 'suffix', [['read']])):
            with self.subTest(case=case, field=field):
                records = deepcopy(self.report)
                records[case][key][field] = value
                with self.assertRaises(AssertionError):
                    check.validate(records)

    def test_no_changed_scene_or_missing_attempts(self):
        for key, value in (('scene_sha256', '0'*64), ('defaults_sha256', '0'*64),
                           ('host', 'other'), ('setup_by_window', [0, 1, 0])):
            records = deepcopy(self.report)
            records['high'][key] = value
            with self.subTest(key=key), self.assertRaises(AssertionError):
                check.validate(records)

    def test_grouping_is_checked_independently_of_the_guest_events(self):
        for field, value in (('level', 0), ('reads', 4), ('last_ns', 10_000_000_000),
                             ('after_four_ns', [20_000_000, 30_000_000])):
            records = deepcopy(self.report)
            records['high']['hpd']['nlog_requested'][field] = value
            with self.subTest(field=field), self.assertRaises(AssertionError):
                check.validate(records)

    def test_censored_attempt_and_movie_difference_are_capture_specific(self):
        for field in ('path', 'movie'):
            records = deepcopy(self.report)
            if field == 'path':
                path = records['high-detail']['path']
                path.update(repeats=30, suffix=[])
            else:
                records['high-detail']['movie'] = records['high']['movie']
            with self.subTest(field=field), self.assertRaises(AssertionError):
                check.validate(records)
            check.validate(records, fresh=True)
