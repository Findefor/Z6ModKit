"""Documentary sequence controls; no firmware or physical-camera assumptions."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import nikon_behavior as behavior
from nikon_sequence import sequence


class NikonSequenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = behavior.load()

    def replay(self, initial, *steps):
        rows = [sequence(self.rules, build, dict(initial=initial, steps=list(steps)))
                for build in behavior.BUILDS]
        self.assertEqual(rows[0]['final'], rows[1]['final'])
        return rows[0]

    def test_timeout_does_not_authorize_an_ordinary_card_start(self):
        for depth in ('8', '10'):
            base = dict(mode='movie', frame_mode='1080p30', target='card', pc_request='standard',
                        hdmi='active', depth=depth, tone='off', exposure='auto', state='ready')
            _, asleep, awake = self.replay(base, {'event':'standby_expired'}, {'event':'movie_button'},
                {'event':'movie_button', 'set':{'standby':'active', 'hdmi':'active'}})['steps']
            self.assertIn('wake_required', asleep['transition']['unresolved'])
            self.assertEqual(asleep['after']['state'], 'ready')
            self.assertIn('joint_card_admission', awake['transition']['unresolved'])
            self.assertEqual(awake['after']['state'], 'ready')

    def test_expiry_channels_keep_both_rule_ids_at_one_source(self):
        initial = dict(mode='photo', hdmi='active', photo_wb_direct_measurement='active')
        for spelling in ('standby_expired', 'standby_timer_expiry'):
            for step in ({'event': spelling}, {'set': {'event': spelling}},
                         {'set': {'photo_event': spelling}}):
                result = self.replay(initial, step, {})
                row, quiet = result['steps']
                ids = row['transition']['reasons']['photo_wb_direct_measurement_next']['ended']
                self.assertEqual(set(ids), {'sequence.wb-standby-expiry', 'passage.125'})
                self.assertEqual(len({self.rules[r]['source'] for r in ids}), 1)
                self.assertEqual(row['after']['hdmi'], 'off')
                self.assertNotIn('photo_wb_direct_measurement_next', quiet['transition']['effects'])

    def test_awl_recomputes_chained_constraints_and_releases_both(self):
        initial = dict(mode='photo', photo_awl_controller='wr_r10',
                       photo_wireless_flash_mode='radio_awl', photo_remote_control_option='remote_repeating')
        row, released = self.replay(initial, {'set': {'photo_optical_master': 'sb910'}},
                                    {'set': {'photo_optical_master': 'sb500'}})['steps']
        view = row['current']
        self.assertEqual(view['forced']['photo_wireless_flash_mode']['value'], 'optical_radio_awl')
        self.assertEqual(view['forced']['photo_remote_control_option']['value'], 'group_flash')
        self.assertNotIn('photo_remote_flash_pattern', view['effects'])
        self.assertEqual(view['effects']['photo_radio_group_range'], 'd_to_f')
        self.assertEqual(row['after']['photo_remote_control_option'], 'remote_repeating')
        self.assertEqual(released['released_overrides'],
                         ['photo_remote_control_option', 'photo_wireless_flash_mode'])

    def test_sb27_and_focus_block_timer_without_inventing_a_start(self):
        state = dict(mode='photo', photo_shoe_flash='sb_27', photo_release_mode='self_timer')
        mount, first, second, third = self.replay(
            state, {'event':'mounted'}, {'event':'shutter_full_press'},
            {'event':'shutter_full_press', 'set':{'flash_mode':'a'}},
            {'event':'shutter_full_press', 'set':dict(photo_focus_mode='af_s',
                 photo_focus_result='failed', photo_af_s_priority='focus')})['steps']
        self.assertEqual(mount['after']['flash_mode'], 'ttl')
        self.assertEqual(first['transition']['effects']['photo_self_timer_start'], 'blocked')
        self.assertNotIn('photo_self_timer_start', second['transition']['effects'])
        self.assertEqual(third['transition']['effects']['photo_self_timer_start'], 'blocked')

    def test_delete_prompt_is_not_its_own_confirmation(self):
        initial = dict(image_protection='off', photo_card_count_at_capture='2',
                       photo_secondary_slot_function_at_capture='backup')
        for choice, scope in [('same_images','both_cards'), ('selected_image','current_card_only')]:
            press = dict(event='delete_button_press', set={'photo_delete_choice': choice})
            first, second, third = self.replay(initial, press, press, press)['steps']
            self.assertNotIn('photo_delete_copy_scope', first['transition']['effects'])
            self.assertEqual(second['transition']['effects']['photo_delete_copy_scope'], scope)
            self.assertNotIn('photo_delete_prompt', second['after'])
            self.assertNotIn('photo_delete_copy_scope', third['transition']['effects'])
            protected = self.replay(initial, press, {'set': {'image_protection': 'on'}}, press)
            self.assertNotIn('photo_delete_copy_scope', protected['steps'][-1]['transition']['effects'])

    def test_iso_default_requires_an_event_and_is_not_forced(self):
        initial = dict(mode='photo', photo_exposure_mode='b', photo_auto_iso='off')
        preset, manual, changed = self.replay(initial, {'event':'exposure_mode_defaults'},
                {'set': {'photo_auto_iso':'off'}}, {'set': {'photo_exposure_mode':'m'}})['steps']
        self.assertEqual(preset['after']['photo_auto_iso'], 'on')
        self.assertEqual(manual['after']['photo_auto_iso'], 'off')
        self.assertNotIn('photo_auto_iso', changed['after'])

    def test_forced_area_quality_and_conditional_release(self):
        row = self.replay(dict(mode='movie', area='dx', quality='normal', frame_mode='1080p30'),
                          {'set': {'frame_mode': '1080p120'}}, {'set': {'frame_mode': '1080p30'}})
        fast, back = row['steps']
        self.assertEqual(fast['after']['area'], 'dx')
        self.assertEqual(fast['current']['forced']['area']['value'], 'fx')
        self.assertEqual(fast['current']['effects']['nominal_width_mm'], '35.9')
        self.assertEqual(fast['current']['effects']['movie_midrange_sharpening_format_condition'], 'met')
        self.assertEqual(back['released_overrides'], ['area', 'quality'])
        self.assertEqual(back['current']['effects']['nominal_width_mm'], '23.4')
        self.assertEqual(back['current']['effects']['max_mbps'], '14')
        blocked = self.replay(dict(mode='movie', quality='high', frame_mode='2160p60',
                                   depth='8', tone='nlog'))['initial']
        self.assertEqual(blocked['effects']['fixed_quality'], 'normal')
        self.assertNotIn('movie_frame_size_rate_icon_star', blocked['effects'])
        self.assertNotIn('nominal_width_mm', blocked['effects'])

    def test_independent_photo_overrides_survive_movie_exclusion(self):
        for area in ('fx', 'dx'):
            row = self.replay(dict(mode='photo', photo_lens_format='dx', photo_image_area_effect=area,
                                   photo_image_size='large', photo_silent='on', photo_shutter_type='mechanical',
                                   photo_release_mode='continuous_l', depth='8', tone='nlog'),
                              {'set': {'photo_lens_format': 'fx', 'photo_silent': 'off'}})
            effects = row['initial']['effects']
            self.assertEqual(effects['photo_image_width'], '3936')
            self.assertEqual(effects['photo_shutter_type'], 'electronic')
            self.assertNotIn('photo_capture_dimming', effects)
            released = row['steps'][0]['current']['effects']
            self.assertNotIn('photo_image_width', released)
            self.assertEqual(released['photo_capture_dimming'], 'no')
            self.assertNotIn('photo_image_area_effect', row['final'])

    def test_reject_concurrent_incompatible_active_sessions(self):
        for key in ('photo_interval_timer', 'photo_multiple_exposure', 'photo_focus_shift', 'photo_time_lapse'):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'incompatible active'):
                self.replay(dict(mode='photo', photo_hdr='on', **{key: 'active'}))

    def test_roadmap_evidence_is_not_a_permission_and_drift_has_a_task(self):
        for build in behavior.BUILDS:
            witness = dict(id='counterexample', build=build, provenance='synthetic unit control',
                           inputs=dict(frame_mode='2160p60'), observed=dict(fixed_area='fx'))
            crop = dict(witness, id='same_crop',
                        inputs=dict(mode='photo', photo_lens_format='dx', photo_image_area_effect='fx',
                                    photo_image_size='large'), observed=dict(photo_image_width='3936'))
            report = behavior.roadmap(self.rules, build, [witness, crop])
            self.assertEqual(report['witnesses'][1]['checks']['photo_image_width']['status'], 'PASS')
            self.assertFalse(any(x.get('witness') == 'same_crop' and x['kind'] == 'reconcile'
                                 for x in report['priorities']))
            self.assertEqual(report['transition_coverage']['unmapped'], 0)
            self.assertEqual('claim.avc-w8-full-space' in report['firmware_evidence'], build == 'C1.70')
            self.assertEqual(report['firmware_evidence']['question.nikon-standard']['hypothesis'], 'open')
            self.assertEqual(report['firmware_evidence']['claim.nikon-wide-tail']['hypothesis'], 'refuted')
            self.assertTrue(any(x['kind']=='reconcile' and x['priority']==0 and x['field']=='fixed_area'
                                for x in report['priorities']))
            self.assertFalse(any(x.get('witness') and x.get('field')=='card_movie' and x['kind']=='reconcile'
                                 for x in report['priorities']))

    def test_preview_not_recording_setting_and_timeout(self):
        row = self.replay(dict(mode='movie', hdmi='active', depth='10',
                               tone='nlog', active_tone='nlog', view_assist='on'),
                          {'set': {'view_assist': 'off'}},
                          {'set': {'view_assist': 'on'}},
                          {'event': 'standby_expired'}, {})
        off, on, timeout, later = row['steps']
        self.assertNotIn('preview_contrast', off['current']['effects'])
        self.assertEqual('off', off['current']['effects']['view_assist_enhancement'])
        self.assertEqual('no', on['current']['effects']['assist_changes_footage'])
        self.assertNotIn('active_tone', timeout['after'])
        self.assertEqual('off', row['final']['hdmi'])
        self.assertEqual('nlog', row['final']['tone'])
        self.assertNotIn('next_hdmi', later['current']['effects'])
        self.assertNotIn('preview_contrast', later['current']['effects'])

    def test_evr_request_survives_suppression_but_observation_does_not(self):
        row = self.replay(dict(mode='movie', evr='on', active_evr='yes',
                               frame_mode='1080p30', hdmi='off'),
                          {'set': {'frame_mode': '2160p60'}},
                          {'set': {'frame_mode': '1080p30'}},
                          {'set': {'active_evr': 'yes'}})
        fast, back, observed = row['steps']
        self.assertEqual('off', fast['current']['effects']['electronic_vr'])
        self.assertNotIn('movie_evr_crop', fast['current']['effects'])
        self.assertEqual('on', back['after']['evr'])
        self.assertNotIn('active_evr', back['after'])
        self.assertNotIn('movie_evr_crop', back['current']['effects'])
        self.assertEqual('reduced_angle', observed['current']['effects']['movie_evr_crop'])

    def test_banks_restore_saved_values_only_and_do_not_save_release_mode(self):
        row = self.replay(dict(mode='photo', photo_exposure_mode='m', evr='on',
                               view_assist='on', photo_release_mode='self_timer'),
                          {'event': 'save_user_settings', 'set': {'camera_user_setup_target': 'u1'}},
                          {'set': {'photo_exposure_mode': 's', 'evr': 'off', 'view_assist': 'off',
                                   'photo_release_mode': 'continuous_h'}},
                          {'event': 'recall_user_settings', 'set': {'user_mode': 'u1'}},
                          {'event': 'reset_user_settings', 'set': {'camera_user_setup_target': 'u1'}},
                          {'event': 'recall_user_settings'},
                          {'event': 'recall_user_settings', 'set': {'user_mode': 'u2'}})
        recall, reset, default, unknown = row['steps'][2:]
        self.assertEqual('m', recall['after']['photo_exposure_mode'])
        self.assertEqual('on', recall['after']['evr'])
        self.assertEqual('off', recall['after']['view_assist'])
        self.assertEqual('continuous_h', recall['after']['photo_release_mode'])
        self.assertEqual('m', reset['after']['photo_exposure_mode'])
        self.assertEqual('p', default['after']['photo_exposure_mode'])
        self.assertNotIn('evr', default['after'])
        self.assertEqual(['saved_bank:u2'], unknown['unknown'])

    def test_focus_memory_is_not_an_exact_position_measurement(self):
        row = self.replay(dict(lens_type='z_af', camera_save_focus_position='on',
                               focus_position='custom-point'),
                          {'event': 'power_off'}, {'event': 'power_on'},
                          {'event': 'lens_removed'}, {'event': 'power_on'})
        off, on, detach, later = row['steps']
        self.assertEqual('yes', off['transition']['effects']['camera_focus_position_saved'])
        self.assertEqual('saved_position', on['after']['camera_focus_position_source'])
        self.assertEqual('not_guaranteed', on['transition']['effects']['focus_position_exact'])
        self.assertNotIn('focus_position', on['after'])
        self.assertNotIn('camera_focus_position_source', detach['after'])
        self.assertNotIn('camera_focus_position_source', later['after'])
        self.assertIsNone(row['saved_focus_position'])

    def test_focus_lock_releases_and_inherited_adl_is_recomputed(self):
        row = self.replay(dict(mode='photo', default_subselector_center='yes',
                               movie_adl_setting='photo', photo_active_d_lighting='auto'),
                          {'event': 'subselector_center_held'},
                          {'event': 'subselector_center_released',
                           'unset': ['photo_active_d_lighting']})
        locked, released = row['steps']
        self.assertEqual('active', locked['after']['focus_lock'])
        self.assertEqual('normal', locked['current']['effects']['inherited_adl'])
        self.assertEqual('inactive', released['after']['focus_lock'])
        self.assertNotIn('focus_lock_source', released['after'])
        self.assertNotIn('inherited_adl', released['current']['effects'])

    def test_start_card_admission_and_documented_stop_are_separate(self):
        base = dict(mode='movie', exposure='auto', state='ready', target='card',
                    hdmi='off', depth='8')
        row = self.replay(base, {'event': 'movie_button'}, {'event': 'switch_photo'}, {})
        started, stopped, later = row['steps']
        self.assertEqual('recording', started['after']['state'])
        self.assertEqual(('photo', 'idle'), (stopped['after']['mode'], stopped['after']['state']))
        self.assertNotIn('next_state', later['current']['effects'])

        unknown_hdmi = self.replay(base, {'unset': ['hdmi'], 'event': 'movie_button'})
        self.assertIn('effective_hdmi_state', unknown_hdmi['steps'][0]['transition']['unresolved'])

        cases = [
            ({'hdmi': 'active', 'depth': '10', 'size': '2160'}, 'blocked_by', 'card_movie'),
            ({'hdmi': 'active', 'depth': '10', 'size': '1080'}, 'unresolved', 'joint_card_admission'),
            ({'hdmi': 'active', 'target': 'external'}, 'unresolved', 'external_recorder_confirmation'),
        ]
        for change, kind, reason in cases:
            with self.subTest(change=change):
                row = self.replay(base | change, {'event': 'movie_button'})
                self.assertIn(reason, row['steps'][0]['transition'][kind])
                self.assertEqual('ready', row['final']['state'])

    def test_interruption_does_not_create_movie_completion_or_stale_link(self):
        row = self.replay(dict(mode='movie', state='ready', target='card', hdmi='off',
                               remote_controller='mll7', remote_link='connected', remote_power='on'),
                          {'event': 'remote_movie_button'},
                          {'event': 'power_disconnected'},
                          {'event': 'remote_movie_button'})
        started, interrupted, later = row['steps']
        self.assertEqual('recording', started['after']['state'])
        self.assertNotIn('state', interrupted['after'])
        self.assertNotIn('remote_link', interrupted['after'])
        self.assertNotIn('next_state', later['transition']['effects'])

    def test_remote_power_off_clears_connected_announcement(self):
        row = self.replay(dict(remote_controller='mll7', remote_power='on',
                               remote_led='green_every_3s', remote_link='connected'),
                          {'event': 'power_press'}, {'event': 'power_press'})
        turned_off, repeated = row['steps']
        self.assertEqual('connected', row['initial']['effects']['remote_indication'])
        self.assertEqual('off', turned_off['after']['remote_power'])
        self.assertEqual('off', turned_off['after']['remote_led'])
        self.assertNotIn('remote_link', turned_off['after'])
        self.assertNotIn('remote_indication', turned_off['current']['effects'])
        self.assertNotIn('remote_next', repeated['transition']['effects'])
        self.assertEqual(turned_off['after'], repeated['after'])

    def test_adl_alias_replaces_underlying_field_and_is_saved_in_bank(self):
        row = self.replay(dict(mode='photo', active_d_lighting='auto', movie_adl_setting='photo'),
                          {'event': 'save_user_settings', 'set': {'camera_user_setup_target': 'u1'}},
                          {'set': {'photo_active_d_lighting': 'off'}},
                          {'event': 'recall_user_settings', 'set': {'user_mode': 'u1'}},
                          {'unset': ['active_d_lighting']})
        _, changed, recalled, removed = row['steps']
        self.assertEqual('off', changed['after']['photo_active_d_lighting'])
        self.assertEqual('auto', row['saved_user_settings']['u1']['photo_active_d_lighting'])
        self.assertEqual('normal', recalled['current']['effects']['inherited_adl'])
        self.assertNotIn('photo_active_d_lighting', removed['after'])
        self.assertNotIn('inherited_adl', removed['current']['effects'])
        with self.assertRaisesRegex(ValueError, 'inconsistent field: photo_active_d_lighting'):
            self.replay({}, {'set': {'active_d_lighting': 'auto', 'photo_active_d_lighting': 'off'}})

    def test_file_numbering_and_radio_commit_only_documented_outputs(self):
        row = self.replay(dict(file_number_sequence='on', radio_transmitter='on'),
                          {'event': 'number_sequence_off'}, {'event': 'new_folder'},
                          {'event': 'number_sequence_on'}, {'event': 'packet_end'},
                          {'event': 'packet_end'}, {})
        off, new_folder, on, packet, repeated, idle = row['steps']
        self.assertEqual('off', off['after']['file_number_sequence'])
        self.assertEqual('present', off['after']['saved_file_number'])
        self.assertNotIn('next_file_number_source', new_folder['transition']['effects'])
        self.assertEqual('resume_saved', on['transition']['effects']['next_file_number_source'])
        self.assertEqual('on', on['after']['file_number_sequence'])
        self.assertEqual('off', packet['after']['radio_transmitter'])
        self.assertEqual(packet['after'], repeated['after'])
        self.assertNotIn('radio_transmitter_next', idle['current']['effects'])
        self.assertNotIn('next_file_number_source', idle['after'])
        self.assertNotIn('next_file_number_source', idle['current']['effects'])

    def test_single_hdr_shuts_off_but_series_continues(self):
        for hdr_mode, count in (('single', None), ('series', '2')):
            with self.subTest(hdr_mode=hdr_mode):
                row = self.replay(dict(mode='photo', photo_hdr='on', photo_hdr_mode=hdr_mode),
                                  {'event': 'hdr_capture_complete'}, {'event': 'shutter_full_press'})
                completed, later = row['steps']
                self.assertEqual(count,
                                 later['transition']['effects'].get('photo_hdr_source_exposures_per_press'))
                if hdr_mode == 'single':
                    self.assertEqual('off', completed['after']['photo_hdr_mode'])
                    self.assertEqual('off', completed['after']['photo_hdr'])
                    self.assertNotIn('photo_hdr_icon', completed['current']['effects'])

    def test_half_press_release_clears_own_lock_but_not_subselector_lock(self):
        base = dict(mode='photo', photo_focus_mode='af_s', af_s_priority='focus',
                    photo_focus_result='in_focus', default_subselector_center='yes',
                    photo_card_count='0', photo_empty_slot_policy='enable_release')
        row = self.replay(base, {'event': 'shutter_half_press'},
                          {'event': 'shutter_released'}, {'event': 'shutter_half_press'})
        locked, released, no_new_focus = row['steps']
        self.assertEqual('shutter_half_press', locked['after']['focus_lock_source'])
        self.assertEqual('inactive', released['after']['focus_lock'])
        self.assertNotIn('focus_lock_source', released['after'])
        self.assertNotIn('photo_image_saved', released['transition']['effects'])
        self.assertNotIn('focus_lock_next', no_new_focus['transition']['effects'])
        fired = self.replay(base, {'event': 'shutter_half_press'},
                            {'set': {'photo_event': 'shutter_released'}})
        self.assertEqual('active', fired['final']['focus_lock'])
        self.assertEqual('no', fired['steps'][-1]['transition']['effects']['photo_image_saved'])
        independent = self.replay(base, {'event': 'subselector_center_held'},
                                  {'event': 'shutter_half_press'},
                                  {'event': 'shutter_half_press_release'})
        self.assertEqual('active', independent['final']['focus_lock'])
        self.assertEqual('subselector_center', independent['final']['focus_lock_source'])

    def test_wb_and_interrupted_upload_consume_state_changes(self):
        row = self.replay(dict(mode='photo', photo_wb_direct_measurement='active',
                               wifi_photo_upload='interrupted'),
                          {'event': 'standby_timer_expiry'}, {'event': 'standby_timer_expiry'},
                          {'event': 'power_cycle'}, {'event': 'power_cycle'})
        expired, no_new_wb, resumed, no_new_resume = row['steps']
        self.assertEqual('ended', expired['after']['photo_wb_direct_measurement'])
        self.assertNotIn('photo_wb_direct_measurement_next', no_new_wb['transition']['effects'])
        self.assertEqual('resumed', resumed['after']['wifi_photo_upload'])
        self.assertNotIn('wifi_photo_upload_next', no_new_resume['transition']['effects'])

    def test_playback_zoom_retains_for_photo_then_cancels_for_movie(self):
        row = self.replay(dict(mode='playback', playback_zoom='active'),
                          {'event': 'main_command_dial_rotate', 'set': {'next_playback_type': 'photo'}},
                          {'event': 'main_command_dial_rotate', 'set': {'next_playback_type': 'movie'}},
                          {'event': 'main_command_dial_rotate'})
        retained, cancelled, later = row['steps']
        self.assertEqual('active', retained['after']['playback_zoom'])
        self.assertEqual('inactive', cancelled['after']['playback_zoom'])
        self.assertNotIn('playback_zoom_next', later['transition']['effects'])

    def test_memo_delete_is_not_repeatable_for_the_same_image(self):
        row = self.replay(dict(photo_memo_present='yes'), {'event': 'deleted'}, {'event': 'deleted'})
        deleted, repeated = row['steps']
        self.assertEqual('no', deleted['after']['photo_memo_present'])
        self.assertNotIn('photo_memo_next', repeated['transition']['effects'])

    def test_reset_drops_affected_premises_without_inventing_defaults(self):
        row = self.replay(dict(mode='movie', evr='on', active_evr='yes', view_assist='on',
                               file_number_sequence='off', assigned_role='record_movies'),
                          {'event': 'confirm_reset'}, {'event': 'confirm_custom_reset'})
        movie, custom = row['steps']
        self.assertEqual('off', movie['after']['evr'])
        self.assertEqual('1080p60', movie['after']['frame_mode'])
        self.assertNotIn('movie_evr_crop', movie['current']['effects'])
        self.assertEqual('on', movie['after']['view_assist'])
        self.assertEqual('off', movie['after']['file_number_sequence'])
        self.assertEqual('on', custom['after']['file_number_sequence'])
        self.assertIn('default:assigned_role', custom['unknown'])
        self.assertNotIn('assigned_role', custom['after'])

    def test_blocked_standby_does_not_close_hdmi_or_measurement(self):
        row = self.replay(dict(mode='photo', hdmi='active', standby='active',
                               photo_interval_timer='active', photo_interval_silent='on',
                               photo_wb_direct_measurement='active'),
                          {'event': 'standby_expired'},
                          {'event': 'standby_expired', 'set': {'photo_interval_silent': 'off'}})
        blocked, allowed = row['steps']
        self.assertEqual('active', blocked['after']['standby'])
        self.assertEqual('active', blocked['after']['hdmi'])
        self.assertEqual('active', blocked['after']['photo_wb_direct_measurement'])
        self.assertEqual('expired', allowed['after']['standby'])
        self.assertEqual('off', allowed['after']['hdmi'])
        self.assertEqual('ended', allowed['after']['photo_wb_direct_measurement'])

    def test_destination_exhaustion_stops_once(self):
        row = self.replay(dict(mode='movie', state='recording', movie_destination_remaining_time='positive'),
                          {'set': {'movie_destination_remaining_time': 'zero'}}, {})
        stopped, later = row['steps']
        self.assertEqual('idle', stopped['after']['state'])
        self.assertNotIn('next_state', later['transition']['effects'])

    def test_illegal_depth_invalidates_stale_active_tone(self):
        row = self.replay(dict(mode='movie', hdmi='active', depth='8', tone='nlog',
                               active_tone='nlog', view_assist='on'), {})
        self.assertEqual('blocked', row['initial']['effects']['combination'])
        self.assertNotIn('preview_contrast', row['steps'][0]['current']['effects'])
        self.assertNotIn('active_tone', row['final'])

    def test_edge_is_one_shot_with_conflicts_or_bad_input_rejected(self):
        for step in (None, {'unset': 'mode'}, {'unset': ['mdoe']},
                     {'set': {'mode': 'wrong'}}, {'event': 'unknown'},
                     {'set': {'mode': 'movie'}, 'unset': ['mode']},
                     {'set': {'radio_transmitter': 'bad'}},
                     {'set': {'file_number_sequence': 'bad'}}):
            with self.subTest(step=step):
                with self.assertRaisesRegex(ValueError, 'step 1:'):
                    self.replay({'mode': 'photo'}, step)
        with self.assertRaisesRegex(ValueError, 'conflicting edge:event'):
            self.replay({'mode': 'photo'}, {'event': 'movie_button', 'set': {'event': 'power_off'}})
        with self.assertRaisesRegex(ValueError, 'initial state cannot contain events'):
            self.replay({'event': 'power_off'})
