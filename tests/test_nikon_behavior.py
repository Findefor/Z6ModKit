"""Public documentation controls; no stock image or network required."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import nikon_behavior as nb
    from check_nlog_tables import nlog_code


class Behavior(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = nb.load()

    def test_scoped_matrix(self):
        for build in nb.BUILDS:
            self.assertEqual(nb.verify(self.rules, build)['status'], 'PASS')
            rows = list(nb.matrix(self.rules, build))
            self.assertEqual(len(rows), 60)
            for row in rows:
                ten = row['depth'] == '10'
                log = row['tone'] != 'off'
                self.assertEqual(row['combination'], 'blocked' if log and not ten else 'unknown')
                blocked = ten and (log or row['size'] == '2160')
                self.assertEqual(row['card_movie'], 'blocked' if blocked else 'unknown')
                self.assertEqual(row['pc_applied'], 'unknown')

    def test_silence_and_scope(self):
        def query(**state):
            return nb.evaluate(self.rules, state, 'C1.70')['effects']
        self.assertNotIn('card_movie', query(depth='10', size='2160'))
        self.assertNotIn('picture_control', query(tone='nlog'))
        self.assertEqual(query(active_tone='nlog')['picture_control'], 'unavailable')
        self.assertEqual(query(state='raw_recording', recorder='ninja_v')['raw_pc'], 'no')
        self.assertEqual(query(size='1080', fps='120')['hdmi_available'], 'no')
        self.assertEqual(query(depth='10', sink_10bit='no')['signal_10bit'], 'blocked')
        self.assertNotIn('signal_10bit', query(depth='10', sink_10bit='yes'))
        self.assertEqual(query(event='setup_defaults')['tone_default'], 'off')
        self.assertEqual(query(reference='nlog')['gamut'], 'bt2020')
        self.assertAlmostEqual(nlog_code(0.18), 372.03, delta=0.1)

    def test_conflicting_outputs_never_pick_a_winner(self):
        a = self.rules['hdmi.menu']
        b = dict(a, id='synthetic', then={'log_menu':'available'})
        result = nb.evaluate({'a':a,'b':b}, {'depth':'8'}, 'C1.62')
        self.assertNotIn('log_menu', result['effects'])
        self.assertEqual(set(result['conflicts']['log_menu']), {'available','unavailable'})
