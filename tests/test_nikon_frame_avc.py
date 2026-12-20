from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_frame_avc as avc  # noqa: E402


class FrameDiagnostic(unittest.TestCase):
    def setUp(self):
        samples = [dict(sample=i+1, pts=1001*i, ns=i+3, presented=i != 0,
                        kind='P_SKIP' if i else 'I_PCM', source_read=1) for i in range(2)]
        self.arm = dict(samples=samples, decoded=2, log_sha256='guest', binary=avc.late.INPUT_ELF,
                        evidence=[dict(sample=1, published=True, nv12='A', generation=3, develop=5, w1_ns=2)])
        self.frames = [dict(sample=i+1, published=i<2, ns=i+3, actual_slot=None if i else 0,
                            diagnostic_sha256='A' if not i else 'B', latest_w1_dev=6+i,
                            diagnostic_binding='equal_w1' if i != 1 else 'unbound_blank',
                            positions=[dict(slot=j, dev=5, age_ns=1, scoped_fe=3)
                                       for j in avc.inputs.SLOTS]) for i in range(3)]
        self.ledger = dict(guest='guest', frames=self.frames)

    def test_skip_blank_tail_and_readiness_stay_separate(self):
        result = avc.compare(self.arm, self.ledger)
        self.assertEqual((result['equal'], result['unpublished_tail']), (1, 1))
        self.assertEqual(result['stock']['adjacent_repeats'], 1)
        self.assertEqual(result['diagnostic']['unknown'], 1)
        self.assertIsNone(result['timeline'][1]['dev'])
        self.assertIsNone(result['timeline'][-1]['stock'])
        self.assertEqual(result['readiness']['dev']['never_selected'], [6, 7])

    def test_clock_edit_and_source_controls(self):
        for key, bad in [('pts', 1), ('ns', 0), ('presented', True)]:
            old = self.arm['samples'][0][key]
            self.arm['samples'][0][key] = bad
            with self.assertRaisesRegex(ValueError, 'clock or edit'):
                avc.compare(self.arm, self.ledger)
            self.arm['samples'][0][key] = old
        self.frames[0]['diagnostic_sha256'] = 'another'
        with self.assertRaisesRegex(ValueError, 'IDR pixels'):
            avc.compare(self.arm, self.ledger)
        with self.assertRaisesRegex(ValueError, 'guest'):
            avc.compare(self.arm, dict(self.ledger, guest='control'))

    def test_plane_differences_do_not_combine_chroma(self):
        for index, name in [(7, 'y'), (10, 'cb'), (11, 'cr')]:
            changed = bytearray(12)
            changed[index] = 1
            counts = avc.pixel_diff(bytes(12), changed, 8)
            self.assertEqual((counts[name], sum(counts.values())), (1, 1))
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            avc.pixel_diff(bytes(12), bytes(11), 8)

    def test_changed_input_after_analysis(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            (directory/'input-0.bin').write_bytes(bytes(avc.inputs.SIZE*3//2))
            with self.assertRaisesRegex(ValueError, 'wrong sync input'):
                list(avc.planes(directory, self.frames))


if __name__ == '__main__':
    unittest.main()
