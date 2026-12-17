"""Independent boundary cases for the fixed EN cohort and trace planner."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import nikon_behavior as nb
    from nikon_sequence import sequence


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = nb.load()

    def test_hash_identity_and_build_scope(self):
        for build in nb.BUILDS:
            rows = list(nb.passages(self.rules, build))
            self.assertEqual(len(rows), 532)
            self.assertTrue(bool(rows[528]['active']) == (build == 'C1.70'))
            self.assertEqual({rid for row in rows for rid in row['normalized']},
                             {rid for rid in self.rules if rid.startswith('passage.')})
            self.assertFalse(any('local_text' in row for row in rows))
        entries = [d for item in nb.catalog().values() for d in item['domains'] if 'review' in d]
        self.assertEqual(len({(d['setting'], d['parameter']) for d in entries}), 46)
        self.assertEqual(sum(d['review']['classification']=='enum' for d in entries), 7)
        self.assertFalse(any(d.get('range') for d in entries
                             if d['review']['classification']=='undocumented'))

    def test_assist_pair_does_not_identify_a_stream(self):
        for build in nb.BUILDS:
            rows = list(nb.assist(self.rules, build))
            self.assertEqual(len(rows), 12)
            for row in rows:
                p = row['inputs']
                enabled = p['tone'] != 'off' and p['depth']=='10' and p['hdmi']=='active'
                self.assertEqual(row['preview'], 'enhanced' if enabled else 'unknown')
                self.assertEqual(row['changes_footage'], 'no' if enabled else 'unknown')
                self.assertEqual(row['stream_identity'], 'unknown')
                self.assertNotIn('preview_contrast', row['pair']['off']['effects'])
                if enabled:
                    self.assertEqual(row['card_movie'], 'blocked')
            roadmap = nb.roadmap(self.rules, build)
            self.assertEqual(roadmap['priorities'][0]['inputs']['fps'], '30')
            peers = roadmap['active_rule_comparisons']['hdmi.view']
            self.assertIn('open', {peer['hypothesis'] for peer in peers})
            self.assertGreater(roadmap['without_firmware_comparison'], 0)

    def test_recording_guards(self):
        for build in nb.BUILDS:
            camera = dict(mode='movie', exposure='auto', state='ready', hdmi='off', target='card',
                          photo_current_folder_number='999', movie_projected_folder_limit='over_5000_files')
            run = sequence(self.rules, build, dict(initial=camera, steps=[dict(event='movie_button')]))
            self.assertNotEqual(run['final'].get('state'), 'recording')
            run = sequence(self.rules, build, dict(initial=dict(mode='movie', state='recording'),
                           steps=[dict(set=dict(movie_destination_remaining_time='zero'))]))
            self.assertEqual(run['final']['state'], 'idle')
            self.assertNotIn('destination_stop', run['steps'][0]['current']['effects'])

    def test_suppressed_premises(self):
        for build in nb.BUILDS:
            def view(**state):
                return nb.transition(self.rules, state, build)['effects']
            self.assertNotIn('preview_contrast', view(hdmi='active', depth='8', tone='nlog',
                                                     active_tone='nlog', view_assist='on'))
            self.assertNotIn('touch_shutter', view(mode='photo', active_display='viewfinder',
                             touch_shooting_option='touch_shutter_af', event='touch_finger_lift'))
            self.assertNotIn('photo_lamp_flicker_mitigation', view(mode='photo', photo_hdr='on',
                             photo_flicker_reduction_effect='on', photo_light_source='fluorescent'))
            for frame in ('1080p120','1080p30_x4'):
                v = view(mode='movie', frame_mode=frame, af_area='auto_people')
                self.assertEqual(v['detection_af'], 'unavailable')
                self.assertNotIn('movie_af_detection', v)
            state = dict(mode='photo', photo_interval_timer='active', photo_interval_silent='on',
                         standby='active', hdmi='active')
            run = sequence(self.rules, build, dict(initial=state, steps=[{'event':'standby_expired'}]))
            self.assertEqual(run['final']['hdmi'], 'active')
            self.assertEqual(run['final']['standby'], 'active')

    def test_expiry_spelling_and_power_cycle(self):
        for build in nb.BUILDS:
            def replay(initial, *events):
                return sequence(self.rules, build, dict(initial=initial,
                                steps=[{'event':event} for event in events]))['final']
            for expiry in ('standby_expired','standby_timer_expiry'):
                state = dict(hdmi='active', depth='10', tone='nlog', view_assist='on', standby='active')
                self.assertEqual(replay(state, expiry)['hdmi'], 'off')
            state = dict(mode='photo', photo_interval_timer='active')
            self.assertEqual(replay(state, 'power_off','power_on')['photo_interval_timer'], 'paused')
            state = dict(mode='movie', exposure='auto', state='ready', hdmi='off', target='card',
                         movie_destination_remaining_time='zero')
            self.assertEqual(replay(state, 'movie_button')['state'], 'ready')

    def test_context_controls(self):
        for build in nb.BUILDS:
            def view(**inputs):
                return nb.transition(self.rules, inputs, build)['effects']
            self.assertNotIn('pc_wifi_password', view(pc_network_mode='infrastructure',
                                                      pc_wifi_security='wpa2_psk_aes'))
            self.assertNotIn('flash_underexposure', view(photo_flash_control='ittl',
                             flash_ready_after_shot='blinks_3s'))
            self.assertNotIn('control_ring_function', view(ring_swap='on', ring_swap_support='yes'))

    def test_radio_pairing_edges(self):
        for build in nb.BUILDS:
            state = dict(mode='movie', hdmi='off', target='card', state='ready', remote_controller='mll7',
                         remote_power='on', remote_link='connected', pc_network_mode='access_point')
            steps = [{'event':'pc_pairing_complete'}, {'event':'remote_movie_button'}]
            row = sequence(self.rules, build, dict(initial=state, steps=steps))
            self.assertEqual(row['final']['state'], 'ready')
            self.assertNotIn('remote_link', row['final'])
            row = sequence(self.rules, build, dict(initial=dict(state, airplane_mode='enable'),
                           steps=[steps[0], {'set':{'airplane_mode':'disable'}}, steps[1]]))
            self.assertNotIn('pc_host_color', row['steps'][0]['current']['effects'])
            self.assertNotIn('remote_link', row['final'])
            self.assertEqual(row['final']['state'], 'ready')

    def test_refuted_runtime_tokens_do_not_return(self):
        for build in nb.BUILDS:
            state = dict(hdmi='active', depth='8', tone='off', active_tone='nlog', view_assist='on')
            run = sequence(self.rules, build, dict(initial=state, steps=[{'set':{'depth':'10'}}]))
            self.assertNotIn('active_tone', run['final'])
            self.assertNotIn('preview_contrast', run['steps'][0]['current']['effects'])
