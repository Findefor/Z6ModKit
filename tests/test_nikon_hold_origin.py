"""Controls for P5 ownership and independent input acceptance."""

from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_hold_origin import (  # noqa: E402
    IIP, LOAD, compare, confirm_late_hpd, confirm_late_hpd_pair, cutoff_writers,
)
from run_nikon_hold_origin import ARMS, time_push  # noqa: E402


class HoldOriginTest(unittest.TestCase):
    def late_hpd_pair(self):
        pcm = dict(channels=2, depth=16, sample_rate=48000, sample_count=240240, duration=240240)
        mov = dict(samples=150, presented=149, timescale=30000, stts=[(150, 1001)], pcm=pcm)
        phase = dict(stored_ns=[1, 2], iip={'cutoffs': [3]},
                     first_active_gate=(31_930_000_000, 0, 1, 1),
                     iip_after_cutoff=(31_943_367_000, 1),
                     close=dict(mov=mov, stages=[('close', 31_920_000_000)]),
                     ending_commands=[], ending_syncs=[], fhd_commits=[(4, 2016), (5, 3024)])
        ref = dict(writers=[1, 2], notification={'arg': 0}, hpd_phase=phase,
                   result=dict(start_ns=26_000_000_000, stop_ns=31_833_000_000))
        delayed = deepcopy(ref)
        delayed['result']['stop_ns'] = 32_101_000_000
        delayed['hpd_phase'].update(first_active_gate=None, iip_after_cutoff=None,
                                    close=dict(mov=None, stages=[]),
                                    fhd_commits=[(4, 2016)])
        return ref, delayed

    def test_close_is_independent_of_avc_telemetry(self):
        ref, delayed = self.late_hpd_pair()
        confirm_late_hpd_pair(ref, delayed)
        for field, value in (('ending_syncs', [1]), ('ending_commands', [1]),
                             ('iip_after_cutoff', (31_900_000_000, 1))):
            for idx in (0, 1):
                pair = deepcopy((ref, delayed))
                pair[idx]['hpd_phase'][field] = value
                with self.subTest(field=field, idx=idx):
                    if field == 'iip_after_cutoff':
                        with self.assertRaises(ValueError):
                            confirm_late_hpd_pair(*pair)
                    else:
                        confirm_late_hpd_pair(*pair)
        pcm = ref['hpd_phase']['close']['mov']['pcm']
        for key, value in (('samples', 149), ('presented', 150), ('stts', [(150, 1000)]),
                           ('pcm', dict(pcm, duration=240239))):
            bad = deepcopy(ref)
            bad['hpd_phase']['close']['mov'][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'timeline'):
                confirm_late_hpd_pair(bad, delayed)

    def test_close_must_precede_active_gate_and_positive_count(self):
        for gate_ns in (31_910_000_000, 31_920_000_000, 31_943_367_000, 31_950_000_000):
            ref, _ = self.late_hpd_pair()
            ref['hpd_phase']['first_active_gate'] = (gate_ns, 0, 1, 1)
            with self.subTest(gate_ns=gate_ns), self.assertRaisesRegex(ValueError, 'IIP restart'):
                confirm_late_hpd(ref)

    def test_missing_clock_evidence_cannot_confirm_restart(self):
        for field in ('first_active_gate', 'iip_after_cutoff', 'stages'):
            ref, _ = self.late_hpd_pair()
            phase = ref['hpd_phase']
            if field == 'stages':
                phase['close']['stages'].clear()
            else:
                del phase[field]
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'IIP restart'):
                confirm_late_hpd(ref)
            self.assertEqual(phase['close']['mov']['samples'], 150)

    def test_delayed_push_rejects_terminal_active_gate_without_positive_count(self):
        ref, delayed = self.late_hpd_pair()
        delayed['hpd_phase']['first_active_gate'] = (47_993_154_976, 0, 1, 3)
        with self.assertRaisesRegex(ValueError, 'different late-HPD closure or IIP recovery'):
            confirm_late_hpd_pair(ref, delayed)

    def test_expanding_periodic_push_moves_only_one_delivery(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'block.bin'
            block = bytearray(256)
            block[:3] = bytes((9, 2, 4))
            block[8] = 3
            block[-1] = (255-sum(block)) & 0xff
            path.write_bytes(block)
            original = f'{path}@11.6+2'
            self.assertEqual(time_push(original, 31600)[0], original)
            changed, actual = time_push(original, 32100)
            baseline = time_push(original, 31600)[1]
            self.assertIn(f'{path}@29.6;{path}@32.1;{path}@33.6+2', changed)
            self.assertEqual([row for row in actual if row not in baseline],
                             [[32_100_000_000, *baseline[10][1:]]])
            self.assertEqual([row for row in baseline if row not in actual], [baseline[10]])
            with self.assertRaisesRegex(ValueError, 'missing or competing'):
                time_push(f'{original};{original}', 32100)

    def test_owner_requires_stock_instruction_address_and_value(self):
        # Two Thumb STR r1,[r0] followed by a BL with return slot at +8.
        image = bytes.fromhex('0160016000f000f8')
        pc0, pc1, lr, sp = LOAD, LOAD + 2, LOAD + 9, 0xc0000000

        def hook(ns, off, value, pc):
            registers = (IIP+off, value, *([0]*11))
            words = ' '.join(f'{r:08x}' for r in (pc, lr, sp, *registers))
            return [f'HD write {ns} {off:x} {value:x}', f'HO write {ns} {off:x} {value:x} 0 1 {words}']

        lines = hook(12, 0x2000, 0x120, pc0) + hook(13, 0x2608, 0, pc1) + ['HD gate 14 1 0 0']
        cutoff = dict(last_ch_start=(12, 0x2000, 0x120), last_in_mode=(13, 0x2608, 0), gate=(14, 1, 0, 0))
        self.assertEqual([r['pc'] for r in cutoff_writers(lines, cutoff, image)], [pc0, pc1])
        bad_pc = lines[:2] + hook(13, 0x2608, 0, LOAD + 4) + lines[-1:]
        stale = lines[:2] + [lines[2], lines[3].replace('20102608', '20102000')] + lines[-1:]
        wrong_value = lines[:1] + [lines[1].replace('00000120', '00000121')] + lines[2:]
        for bad in (bad_pc, stale, wrong_value, lines[:-1], lines[:2] + lines[3:]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cutoff_writers(bad, cutoff, image)
        for insert_at, duplicate in ((0, lines[0]), (2, lines[0]), (4, lines[2]),
                                      (2, 'HD write 012 02000 0120')):
            bad = lines[:insert_at]+[duplicate]+lines[insert_at:]
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'duplicated target MMIO write'):
                cutoff_writers(bad, cutoff, image)
        changed_last = lines[:-1] + ['HD write 13 2000 0', lines[-1]]
        with self.assertRaisesRegex(ValueError, 'not the last write'):
            cutoff_writers(changed_last, cutoff, image)

    def test_perturbations_do_not_alias(self):
        keys, hpd, _ = ARMS['reference']
        pushes = [[31_600_000_000, [9, 2, 3], 'a'*64]]
        reference = dict(inputs=dict(keys=keys, hpd_ms=hpd, files={'card.img': 'pinned'}, timed_exmcu=pushes),
                         writers=[{'ns': 31_000_000_000}],
                         result=dict(start_ns=25_900_000_000, stop_ns=31_600_000_000,
                                     gate={'cutoffs': [{'last_ch_start': (31_000_000_000, 0x2000, 0x120)}]},
                                     route={'signal_ns': (31_000_000_000, 31_010_000_000)}))
        control = deepcopy(reference)
        control['inputs']['keys'], control['inputs']['hpd_ms'], _ = ARMS['rec-late']
        control['result']['start_ns'] += 500_000_000
        finding = compare(reference, control, 'rec-late')
        self.assertEqual((finding['first_rec_delta_ns'], finding['start_delta_ns'], finding['stop_delta_ns'],
                          finding['hpd_delta_ns']), (500_000_000, 500_000_000, 0, 0))
        with self.assertRaisesRegex(ValueError, 'more than'):
            compare(reference, control, 'hpd-early')
        control['inputs']['files']['card.img'] = 'substitute'
        with self.assertRaisesRegex(ValueError, 'more than'):
            compare(reference, control, 'rec-late')
        control = deepcopy(reference)
        control['inputs']['timed_exmcu'][0][0] = 32_100_000_000
        self.assertEqual(compare(reference, control, 'push-late')['push_delta_ns'], 500_000_000)
        control['inputs']['timed_exmcu'][0][2] = 'b'*64
        with self.assertRaisesRegex(ValueError, 'changed timed Ex MCU'):
            compare(reference, control, 'push-late')
        control = dict(inputs=dict(reference['inputs'], hpd_ms=21500),
                       unmatched={'first_key_path': []})
        self.assertEqual(compare(reference, control, 'hpd-early'),
                         {'matched_first_rec': False, 'matched_early_stop': False, 'hpd_delta_ns': -500_000_000})


class ChannelTest(unittest.TestCase):
    def test_isolated_channel_loss_and_last_event(self):
        from check_nikon_hold_origin import avc_channels
        lines = ['HC arm 0', 'TP 10 arm 3072 2048 -1', 'HC arm 1', 'TP 12 arm 1088 1 50',
                 'HC sync 0', 'TP 50 sync 0 0 32 8207', 'HC sync 1', 'TP 60 sync 1 0 32 8207',
                 'HC total 2 2 0 0', 'z6ii: EMU_PAUSE_AT: pausing at virtual 48000 ms']
        for key in ('arm', 'sync'):
            self.assertEqual(avc_channels(lines)[key]['end'], 'not_registered')
            self.assertEqual(avc_channels(lines, counted=True)[key]['end'], 'absent')
            pre = ['HC total 0 0 0 0', 'z6ii: EMU_PAUSE_AT: pausing at virtual 10000 ms']
            self.assertEqual(avc_channels(pre + lines, counted=True)[key]['end'], 'absent')
            self.assertEqual(avc_channels(pre + lines[:-2], counted=True)[key]['coverage'], 'INCOMPLETE')
            for bad in (lines[:-2], lines[:-2]+lines[-2:]*2):
                self.assertEqual(avc_channels(bad, counted=True)[key]['coverage'], 'INCOMPLETE')
        for key, bad in [('arm', lines[4:]), ('sync', lines[:4]+lines[8:]),
                         ('arm', lines[:1]+['TP 10 arm 3072']+lines[2:]),
                         ('sync', lines[:7]+['TP 60 sync 2 0 32 8207']+lines[8:]),
                         ('sync', lines[:6]+lines[8:]), ('arm', lines[:2]+lines[4:]),
                         ('arm', ['HC arm 1']+lines[1:]), ('sync', lines[:5]+lines[6:])]:
            with self.subTest(key=key, bad=bad):
                out = avc_channels(bad, counted=True)
                self.assertEqual(out[key]['coverage'], 'INCOMPLETE')
                self.assertEqual(out[key]['end'], 'not_registered')
                self.assertEqual(out['sync' if key == 'arm' else 'arm']['coverage'], 'COMPLETE')
        lines[3], lines[7], lines[8] = 'TP 12 arm 3072 8192 50', 'TP 60 sync 1 1 0 8207', 'HC total 2 2 1 1'
        for record in avc_channels(lines, counted=True).values():
            self.assertEqual((record['coverage'], record['end']), ('COMPLETE', 'observed'))


if __name__ == '__main__':
    unittest.main()
