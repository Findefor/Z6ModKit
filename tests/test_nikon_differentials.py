"""Public documentary differential controls; no firmware or hardware input."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import nikon_behavior as behavior
    from nikon_differentials import report
    from nikon_sequence import reconcile_effective


class NikonDifferentials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = behavior.load()
        cls.maps = {}
        cls.reports = {}
        cls.rows = {}
        for build in behavior.BUILDS:
            # Even a matching "actual" value and genuine comparison peer ID
            # are not an original-execution witness for the documentary pair.
            model = [{'id': 'modeled', 'build': build,
                      'provenance': 'claim.nikon-developed: conditional lower OPEN, modeled scene',
                      'inputs': {'frame_mode': '1080p30', 'container': 'mov'},
                      'observed': {'file_fps': '29.97', 'video_codec': 'h264_avc'}}]
            cls.maps[build] = behavior.roadmap(cls.rules, build, observations=model)
            cls.reports[build] = report(cls.rules, build, cls.maps[build])
            cls.rows[build] = {row['rule']: row for row in cls.reports[build]['rows']}

    def test_build_counts_and_untrusted_model_comparison(self):
        for build, view in self.reports.items():
            road = self.maps[build]
            counts = view['coverage']
            self.assertEqual(view['status'], 'PASS')
            self.assertEqual(counts['documented'], road['coverage']['rules'])
            self.assertEqual(counts['mapped'], len(road['active_rule_comparisons']))
            self.assertEqual(counts['execution_confirmed'], 0)
            self.assertEqual(view['execution_confirmed_rules'], [])
            self.assertEqual(road['witnesses'][0]['checks']['file_fps']['status'], 'PASS')
            self.assertEqual(json.loads(json.dumps(view)), view)
        self.assertIn('fw.pz-buttons', self.rows['C1.70'])
        self.assertNotIn('fw.pz-buttons', self.rows['C1.62'])
        self.assertIn('claim.avc-w8-full-space', self.reports['C1.70']['peer_scope'])
        self.assertNotIn('claim.avc-w8-full-space', self.reports['C1.62']['peer_scope'])

    def test_missing_premise_not_denial_or_exclusive_causation(self):
        for rows in self.rows.values():
            rule = rows['hdmi.no-card']
            controls = {item['field']: item for item in rule['controls']}
            self.assertEqual(rule['baseline']['outputs']['card_movie']['value'], 'blocked')
            self.assertEqual(controls['hdmi']['missing']['outputs']['card_movie']['status'], 'unknown')
            self.assertEqual(controls['size']['alternative']['inputs']['size'], '1080')
            self.assertEqual(controls['size']['alternative']['outputs']['card_movie']['status'], 'unknown')
            movie = rows['movie.codec']
            contrast = movie['controls'][0]
            self.assertEqual(contrast['alternative']['inputs']['container'], 'mp4')
            self.assertTrue(contrast['alternative_retains_premise'])
            self.assertEqual(contrast['alternative']['outputs']['video_codec']['value'], 'h264_avc')

    def test_only_one_coordinate_changed_and_illegal_frame_omitted(self):
        for rows in self.rows.values():
            fast = rows['movie.fast-fhd']
            size = next(control for control in fast['controls'] if control['field'] == 'size')
            self.assertIsNone(size['alternative'])  # No 2160p100/120 menu row.
            assist = rows['hdmi.view']
            depth = next(control for control in assist['controls'] if control['field'] == 'depth')
            self.assertIsNone(depth['alternative'])  # 8-bit N-Log is excluded.
            for row in rows.values():
                before = row['baseline']['inputs']
                for control in row['controls']:
                    field = control['field']
                    self.assertEqual(control['missing']['inputs'], {k: v for k, v in before.items() if k != field})
                    if (alternative := control['alternative']) is not None:
                        after = alternative['inputs']
                        self.assertEqual(after.keys(), before.keys())
                        self.assertEqual([k for k in before if before[k] != after[k]], [field])

    def test_interruption_control_is_not_a_file_closure_claim(self):
        for rows in self.rows.values():
            full = rows['movie.full']
            self.assertEqual(full['baseline']['outputs']['next_state']['value'], 'idle')
            event = next(control for control in full['controls'] if control['field'] == 'event')
            self.assertEqual(event['missing']['outputs']['next_state']['status'], 'unknown')
            alert = rows['movie.media-alert']
            self.assertEqual(alert['baseline']['inputs']['alert'], 'recording_interrupted_wait')
            self.assertIsNone(alert['controls'][0]['alternative'])

    def test_invalid_build_or_roadmap_scope(self):
        with self.assertRaisesRegex(ValueError, 'unsupported build'):
            report(self.rules, 'C1.61', self.maps['C1.70'])
        with self.assertRaisesRegex(ValueError, 'wrong roadmap build'):
            report(self.rules, 'C1.70', self.maps['C1.62'])


    def test_effect_projection_and_unsupported_premise(self):
        aliases = {
            'movie_pc_setting': 'movie_pc_photo_link_icon',
            'movie_wb_setting': 'movie_wb_photo_link_icon',
            'movie_adl_setting': 'movie_adl_photo_link_icon',
            'movie_vr_setting': 'movie_vr_photo_link_icon',
        }
        for build in behavior.BUILDS:
            def view(**state):
                return reconcile_effective(self.rules, state, build)['effects']

            self.assertEqual(view(mode='movie', evr='on')['movie_evr_selection_icon'], 'shown')
            self.assertNotIn('movie_evr_crop', view(mode='movie', evr='on'))
            self.assertNotIn('movie_evr_selection_icon', view(mode='movie', evr='off'))
            self.assertNotIn('movie_evr_crop', view(mode='movie', evr='on', active_evr='yes',
                                                   frame_mode='2160p60'))
            for field, icon in aliases.items():
                self.assertEqual(view(**{field: 'photo'})[icon], 'shown')
                self.assertNotIn(icon, view(mode='movie'))
                self.assertNotIn('pc_applied', view(**{field: 'photo'}))
            auto = view(rgb_range='auto')
            self.assertEqual(auto['hdmi_rgb_range_policy'], 'match_device')
            self.assertNotIn('device_rgb_min', auto)
            self.assertNotIn('hdmi_rgb_range_policy', view(rgb_range='full'))
            for frame in ('2160p50', '2160p60', '1080p100', '1080p120'):
                self.assertEqual(view(frame_mode=frame)['monitor_fps_matches_selected'], 'no')
            self.assertNotIn('monitor_fps_matches_selected', view(frame_mode='1080p30'))
            self.assertEqual(view(clip_mic_at_recording='off')['movie_mic_off_clip_icon'], 'shown')
            self.assertNotIn('movie_mic_off_clip_icon', view(mode='photo', state='idle', mic='off'))
            self.assertNotIn('movie_mic_off_clip_icon', view(frame_mode='1080p30_x4'))

    def test_record_indicators_do_not_admit_or_finalize(self):
        for build in behavior.BUILDS:
            payload = dict(mode='movie', exposure='auto', state='recording', target='card')
            def view(state):
                return reconcile_effective(self.rules, state, build)['effects']

            effects = view(payload.copy())
            self.assertEqual(effects['movie_recording_indicator'], 'shown')
            self.assertEqual(effects['movie_card_access_lamp'], 'lit')
            self.assertEqual(effects['movie_card_time_remaining'], 'estimate')
            for invalid in (dict(payload, state='idle'), dict(payload, target='external'),
                            {key: value for key, value in payload.items() if key != 'target'}):
                self.assertNotIn('movie_recording_indicator', view(invalid.copy()))
                self.assertNotIn('movie_card_access_lamp', view(invalid.copy()))
            interrupted = view(dict(payload, event='destination_time_zero'))
            self.assertEqual(interrupted['next_state'], 'idle')
            self.assertNotIn('file_closed', interrupted)
            self.assertNotIn('movie_card_access_lamp', view(dict(payload, state=interrupted['next_state'])))

    def test_exact_joins_need_a_reviewed_build_specific_scope(self):
        import nikon_differentials as d
        rid = 'movie.fps-30'
        links = self.maps['C1.70']['active_rule_comparisons']
        for peer, digest, failure in [
                ('claim.nikon-rate', 'stale', 'stale rule'),
                ('claim.nikon-ddc', d.fingerprint(self.rules[rid]), 'missing original'),
                ('question.nikon-wide', d.fingerprint(self.rules[rid]), 'not supported')]:
            with patch.dict(d.REVIEWED_JOINS, {('C1.70', rid): (peer, digest)}):
                with self.assertRaisesRegex(ValueError, failure):
                    d.exact_joins(self.rules, 'C1.70', links)
                self.assertEqual(d.exact_joins(self.rules, 'C1.62', links), [])

    def test_external_scopes_controls_and_transport(self):
        for build, view in self.reports.items():
            peers = {x['peer'] for x in self.maps[build]['pinned_comparisons']}
            self.assertEqual('claim.avc-hdmi-wait' in peers, build == 'C1.70')
            self.assertEqual('claim.avc-observer-older' in peers, build == 'C1.62')
            self.assertEqual(view['coverage']['witness_rules_by_status']['PASS'], 2)
            self.assertTrue(self.rows[build]['hdmi.invalid']['baseline_blocked'])
            cases = view['transport_cases']
            self.assertEqual(len({tuple(c['request']) for c in cases}), 12)
            self.assertEqual(sum(c['menu_negative'] for c in cases), 4)
            self.assertEqual(cases[0]['request'], [1, 0, 'off'])
            self.assertEqual(cases[0]['scenario']['card_movie'], 'unknown')
            self.assertTrue(all(c['recording_verdict'].startswith('unresolved') for c in cases))
            self.assertTrue(view['coverage']['indirect_contrasts'])
            for row in view['rows']:
                old = row['baseline']['effective_inputs']
                for c in row['controls']:
                    if c['alternative']:
                        new = c['alternative']['effective_inputs']
                        self.assertEqual(c['effective_changes'],
                                         sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k)))

    def test_no_card_or_external_only_withholds_card_indicators(self):
        for build in behavior.BUILDS:
            for additional in [dict(cards='none'), dict(raw_output='enabled'),
                               dict(hdmi='active', depth='10', tone='nlog'),
                               dict(hdmi='active', depth='10', size='2160')]:
                inputs = dict(mode='movie', exposure='auto', state='recording', target='card', **additional)
                result = reconcile_effective(self.rules, inputs, build)
                for key in ('movie_card_time_remaining', 'movie_card_access_lamp', 'movie_recording_indicator'):
                    self.assertNotIn(key, result['effects'])
                    self.assertNotIn(key, result['reasons'])
                    self.assertTrue(result['withheld_indicators'][key]['blocked_by'])
                self.assertNotIn('next_state', result['effects'])
            for rid in ('movie.card-rec-indicator', 'movie.card-access-lamp'):
                cases = {c['field']: c['alternative'] for c in self.rows[build][rid]['controls']}
                self.assertEqual(cases['target']['inputs']['target'], 'external')
                self.assertEqual(cases['state']['inputs']['state'], 'idle')
            pinned = [tuple(row) for row in behavior.relations(self.rules, build) if row[1] == 'compare_pinned']
            self.assertEqual(len(set(pinned)), len(pinned))

    def test_paired_intents_are_not_movie_processing(self):
        for build in behavior.BUILDS:
            def view(**state):
                return reconcile_effective(self.rules, state, build)['effects']

            for preset, intent in (('standard', 'balanced'),
                                   ('neutral', 'natural_minimal_processing')):
                with self.subTest(build=build, preset=preset):
                    photo = view(mode='photo', photo_picture_control=preset)
                    self.assertEqual(photo['photo_pc_documented_intent'], intent)
                    self.assertNotIn('movie_pc_reference_intent', photo)
                    movie = view(mode='movie', frame_mode='1080p30', pc_request=preset,
                                 hdmi='active', depth='10', tone='off')
                    self.assertEqual(movie['movie_pc_reference_intent'], intent)
                    self.assertEqual(movie['movie_pc_reference_scope'], 'still_image_picture_control')
                    for field in ('pc_applied', 'card_movie', 'photo_pc_documented_intent'):
                        self.assertNotIn(field, movie)
                    self.assertEqual(movie['movie_pc_quick_sharp_reference'],
                                     'sharpening_midrange_clarity')
                    self.assertEqual(movie['movie_pc_contrast_reference'],
                                     'separate_contrast_adjustment')
            self.assertNotIn('movie_pc_reference_intent', view(mode='movie'))
            self.assertNotIn('movie_pc_reference_intent', view(mode='movie', pc_request='__invalid__'))
            inherited = view(mode='movie', movie_pc_setting='photo', photo_picture_control='neutral')
            self.assertEqual(inherited['movie_pc_source'], 'photo_setting')
            self.assertNotIn('movie_pc_reference_intent', inherited)
            self.assertNotIn('pc_applied', inherited)

    def test_quick_sharp_reference_does_not_override_format_or_log(self):
        for build in behavior.BUILDS:
            def view(**state):
                return reconcile_effective(self.rules, dict(mode='movie', pc_request='neutral',
                                                           **state), build)['effects']

            for frame, quality, expected in (('1080p30', 'normal', 'not_met'),
                                             ('1080p30', 'high', 'met'),
                                             ('2160p60', 'normal', 'met')):
                effects = view(frame_mode=frame, quality=quality)
                self.assertEqual(effects['movie_midrange_sharpening_format_condition'], expected)
                self.assertEqual(effects['movie_pc_quick_sharp_reference'],
                                 'sharpening_midrange_clarity')
            adl = view(movie_adl_setting='photo', active_d_lighting='auto')
            self.assertEqual(adl['inherited_adl'], 'normal')
            self.assertNotIn('movie_adl', adl)
            log = view(hdmi='active', depth='10', tone='nlog', active_tone='nlog')
            self.assertEqual(log['picture_control'], 'unavailable')
            self.assertEqual(log['movie_adl'], 'off')
            self.assertEqual(log['movie_pc_reference_intent'], 'natural_minimal_processing')
            self.assertNotIn('pc_applied', log)

    def test_ordinary_preset_controls_precede_custom_categories(self):
        for build in behavior.BUILDS:
            for preset, alternative in (('standard', 'neutral'), ('neutral', 'standard')):
                row = self.rows[build]['movie.pc-'+preset+'-reference']
                self.assertTrue(row['urls'][1].endswith('/ru/still_images_34.html#set_picture_control'))
                ctrl = next(c for c in row['controls'] if c['field'] == 'pc_request')
                self.assertEqual(ctrl['alternative']['inputs']['pc_request'], alternative)
                self.assertEqual(ctrl['effective_changes'], ['pc_request'])
                self.assertFalse(ctrl['alternative_retains_premise'])
