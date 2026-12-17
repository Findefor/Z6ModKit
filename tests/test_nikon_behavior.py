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

    def test_graph_joins_are_not_proof(self):
        for build in nb.BUILDS:
            edges = list(nb.relations(self.rules, build))
            self.assertIn(['hdmi.uhd','compare_only','question.nikon-standard'], edges)
            self.assertIn(['state=recording','movie.full','state=idle'], edges)
            self.assertFalse(any(edge[1] == 'supports' for edge in edges))

    def test_no_false_start_or_reported_recording(self):
        for build in nb.BUILDS:
            def start(**extra):
                state = dict(mode='movie', exposure='auto', state='ready', event='movie_button')
                return nb.transition(self.rules, dict(state,**extra), build)
            self.assertEqual(start()['effects']['next_state'], 'recording')
            for control in [dict(target='card',cards='none'),
                            dict(target='card',camera_temperature='shutdown_threshold'),
                            dict(target='card',camera_battery_state='exhausted'),
                            dict(target='card',camera_card_insert_state='absent'),
                            dict(target='card',camera_card_format='invalid'),
                            dict(target='card',camera_event='attempt_card_write',card_write_protection='on'),
                            dict(target='card',folder_number='999',max_clip_projection='number_over_9999'),
                            dict(target='external',external_control='off'),
                            dict(target='external',external_control='on',atomos_protocol='yes',hdmi='active'),
                            dict(target='external',hdmi='active',frame_mode='1080p120',depth='10',tone='nlog'),
                            dict(target='card',hdmi='active',frame_mode='1080p30',depth='10',tone='off',
                                 pc_request='standard')]:
                result = start(**control)
                self.assertNotIn('next_state', result['effects'])
                self.assertIn('withheld', result)
            for event in ('movie_button','lens_removed','mode_change','switch_photo',
                          'length_limit','destination_time_zero'):
                state = dict(mode='movie',state='recording',event=event)
                self.assertEqual(nb.transition(self.rules,state,build)['effects']['next_state'],'idle')

    def test_incremental_delta_and_witness_comparison(self):
        pages = nb.read('manual.json')
        updated = dict(pages, **{'en/'+nb.HDMI:dict(sha256='changed')})
        with patch.object(nb,'inventory',return_value=updated):
            delta, = nb.changes(None,self.rules)
            self.assertIn('hdmi.uhd',delta['rules'])
            self.assertNotIn('photo.af-f-photo',delta['rules'])
        case = dict(id='synthetic', build='C1.70', provenance='deliberate host mismatch',
                    inputs=dict(frame_mode='2160p60'), observed=dict(fixed_area='fx',sensor_rows='0',
                                                                      max_mbps='360'))
        result, = nb.replay_cases(self.rules,'C1.70',[case])
        self.assertEqual(result['checks']['fixed_area']['status'],'FAIL')
        self.assertEqual(result['checks']['max_mbps']['status'],'PASS')
        self.assertEqual(result['checks']['sensor_rows']['status'],'BLOCKED')
        self.assertIn('reconcile',{t['kind'] for t in result['tasks']})
        with self.assertRaises(ValueError):
            list(nb.replay_cases(self.rules,'C1.62',[case]))

    def test_build_filter_and_menu_mapping(self):
        for b in nb.BUILDS:
            result = nb.transition(self.rules,dict(lens='pz',save_zoom='on',event='power_off'),b)
            self.assertEqual('zoom_position_action' in result['effects'], b=='C1.70')
            result = nb.transition(self.rules,dict(mode='photo',af_area_mode='auto_area_af_people'),b)
            self.assertEqual(result['effects']['photo_manual_focus_point_selection'],'unavailable')
        with self.assertRaises(ValueError):
            nb.bind_parameters(self.rules,dict(frame_mode='1080p30',size='2160'))
        with self.assertRaises(ValueError):
            nb.bind_parameters(self.rules,dict(frame_mode='2160p120'))
        a = self.rules['hdmi.menu']
        b = dict(a,id='counter',then={'log_menu':'available'})
        collision, = nb.collisions({'a':a,'b':b},'C1.70')
        self.assertEqual(collision['inputs'],{'depth':'8'})
