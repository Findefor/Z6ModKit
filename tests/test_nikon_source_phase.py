import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_source_phase as phase


class SourcePhaseTests(unittest.TestCase):
    def test_equal_counts_and_residue_cannot_hide_a_wrong_tick(self):
        summary = dict(holds=list(phase.HOLDS_170), phase_exceptions=list(phase.EXCEPTIONS_170),
                       status_by_phase=[{}, {}, {}, dict(no_w1=8, no_same_develop_store=8, matched_scope=4)])
        phase.require_primary_pattern(summary)
        # Exchange a held and an unheld phase-3 tick; the two histograms are unchanged.
        summary['holds'][0] = 7
        summary['phase_exceptions'][0] = 3
        with self.assertRaisesRegex(ValueError, 'mask did not reproduce'):
            phase.require_primary_pattern(summary)

    def test_nominal_address_class_cannot_explain_omitted_w1(self):
        self.assertEqual(phase.classify('unaligned_dram', False, None, None), 'no_w1')
        with self.assertRaisesRegex(ValueError, 'unexplained missing W1'):
            phase.classify('eligible_dram', False, None, None)

    def test_matching_output_is_not_a_corroborating_current_store(self):
        w3 = (0xED2AEC00, 0, 0, 'w3<31<2a<(10000000)14<3d<2d<(10000000)w8')
        bus = dict(cached=True, bytes=[0, 0, phase.STEADY, 0, 0, 0, 0, 164696, 0])
        write = dict(status='no_same_develop_store', bus=bus)
        self.assertEqual(phase.classify('eligible_dram', False, write, w3), 'no_same_develop_store')
        # A foreign base may overlap a current plane; a partial overlap is not fresh.
        bus['bytes'][:3] = [32, 0, phase.STEADY-32]
        self.assertEqual(phase.classify('eligible_dram', False, write, w3), 'no_same_develop_store')
        write['status'] = 'matched_scope'
        with self.assertRaisesRegex(ValueError, 'inconsistent current-store attribution'):
            phase.classify('eligible_dram', True, write, w3)

    def test_duplicate_or_late_developer_store_is_not_complete(self):
        p, h = phase.PITCH, phase.HEIGHT
        stores = [dict(time=10, ring=i, y=f'{y:x}', c=f'{y+p*h:x}', rows=[h, h//2])
                  for i, y in enumerate((0xEDB82C00, 0xEF5A6A00))]
        job = dict(time=10, pitch=p, stores=stores)
        self.assertEqual(phase.geometry(job, 20), ['edb82c00', 'ef5a6a00'])
        stores[1]['y'], stores[1]['c'] = stores[0]['y'], stores[0]['c']
        with self.assertRaisesRegex(ValueError, 'overlapping developer rings'):
            phase.geometry(job, 20)
        stores[1]['time'] = 20
        with self.assertRaisesRegex(ValueError, 'incomplete or late developer store'):
            phase.geometry(job, 20)


if __name__ == '__main__':
    unittest.main()
