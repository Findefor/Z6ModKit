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

    def test_remote_and_trigger_guards(self):
        for build in nb.BUILDS:
            for current, expected in [('ready','recording'), ('recording','idle')]:
                remote = dict(mode='movie', remote_controller='mll7', remote_link='connected',
                              event='remote_movie_button', state=current)
                self.assertEqual(nb.transition(self.rules,remote,build)['effects']['next_state'], expected)
                for exclusion in [dict(usb_data_target='computer'), dict(network_peer_connected='smart_device'),
                                  dict(remote_power='off'), dict(airplane_mode='enable'),
                                  dict(mll7_wireless_connection='disable'), dict(usb_mode='iphone')]:
                    result = nb.transition(self.rules,dict(remote,**exclusion),build)
                    self.assertNotIn('next_state', result['effects'])
                    self.assertTrue(result['blocked_by'])
                for doubt in [dict(standby='expired'),dict(remote_led='green_1hz'),dict(remote_led='green_2hz')]:
                    result = nb.transition(self.rules,dict(remote,**doubt),build)
                    self.assertNotIn('next_state',result['effects'])
                    self.assertTrue(result['unresolved'])
            local = dict(mode='movie', state='ready', exposure='auto', event='movie_button')
            self.assertEqual(nb.transition(self.rules,dict(local,airplane_mode='enable'),build)
                             ['effects']['next_state'],'recording')
            for invalid in [dict(camera_sensor_cleaning='active'),
                            dict(battery_message='shutter_release_disabled_recharge_battery')]:
                self.assertNotIn('next_state', nb.transition(self.rules,dict(local,**invalid),build)['effects'])
            fix = dict(frame_mode='2160p30', depth='10', hdmi='active', state='external_recording',
                       accessory='affected_gimbal')
            self.assertEqual(nb.transition(self.rules,fix,build)['effects']['external_record_button_fix'],
                             'listed_1_40')
            self.assertNotIn('external_record_button_fix',
                             nb.transition(self.rules,dict(fix,depth='8'),build)['effects'])

    def test_scoped_reference_tables_and_controls(self):
        for build in nb.BUILDS:
            def effects(**kw):
                return nb.transition(self.rules,kw,build)['effects']
            reference = dict(mode='photo', reference_test='nikon_ceb_g128_iso100',
                             image_area='fx_36x24', capacity_size='large', capacity_format='lossless_12')
            self.assertEqual(effects(**reference)['reference_buffer_frames'],'124')
            self.assertNotIn('reference_buffer_frames', effects(**dict(reference,image_area='dx_24x16')))
            self.assertEqual(effects(**dict(reference,capacity_format='uncompressed_14'))['approx_file_mb'],'42.0')
            self.assertEqual(effects(photo_shoe_flash='sb_27',flash_mode='ttl',
                                     battery_message='shutter_release_disabled_recharge_battery')['shutter_release'],
                             'blocked')
            self.assertEqual(effects(mode='photo',photo_exposure_mode='m',
                                     d_extended_shutter_speeds_m='on'),
                             effects(mode='photo',photo_exposure_mode='m',photo_extended_shutter_speeds='on'))
            self.assertEqual(effects(lens='nikkor_z_70_200_f2_8_vr_s',focus_distance_m='under_2')
                             ['af_assist_illumination'],'unavailable_for_autofocus')
            self.assertEqual(effects(playback_type='movie', playback_state='playing',
                                     event='down_press')['playback_state_next'],'paused')
            self.assertFalse(list(nb.collisions(self.rules,build)))

    def test_review_occurrences_are_local_and_pinned(self):
        import hashlib
        from tempfile import TemporaryDirectory
        rel = 'en/'+nb.HDMI
        html = b'<h1 id="output_range">test</h1><p>Only here</p><p>Only here</p>'
        pages = {rel:dict(anchors=['output_range'],sha256=hashlib.sha256(html).hexdigest())}
        with TemporaryDirectory() as d:
            root = Path(d)
            (root/'en').mkdir()
            (root/rel).write_bytes(html)
            rows = list(nb.scan(root,pages,self.rules))
            self.assertEqual([x['occurrence'] for x in rows],[1,2])
            self.assertEqual(rows[0]['digest'],rows[1]['digest'])
            self.assertNotIn('local_text',rows[0])
            self.assertIn('hdmi.menu',rows[0]['section_rules'])
            self.assertEqual(next(nb.scan(root,pages,self.rules,page_filter=rel))['local_text'],'Only here')
            with self.assertRaises(ValueError):
                list(nb.scan(root,pages,self.rules,page_filter='../unindexed'))
            (root/rel).write_bytes(html+b' ')
            with self.assertRaises(ValueError):
                list(nb.scan(root,pages,self.rules))

    def test_parallel_topic_is_not_an_anchor_or_a_new_witness(self):
        meta, pages, menu = nb.read('sources.json'),nb.read('manual.json'),nb.read('menu.json')
        links = nb.parallels(meta,pages)
        self.assertEqual(set(pages)-set(links),{'ru/01_introduction_0.html','en/index-digitutor.html',
                                               'en/01_front_matter_04.html'})
        catalog = nb.catalog()
        defaults = {l:{(x['group'],x['row']):x['setting'] for x in menu['defaults'][l]}
                    for l in ['en','ru']}
        for key, ident in defaults['en'].items():
            def topic(item):
                return catalog[item]['source'].removeprefix(meta['manual']).split('#')[0]
            self.assertIn(topic(defaults['ru'][key]),links[topic(ident)])
        path = 'ru/shooting_movies_auto_mode_18.html'
        updated = dict(pages,**{path:dict(sha256='changed')})
        with patch.object(nb,'inventory',return_value=updated):
            delta, = nb.changes(None,self.rules)
        self.assertIn('movie.start',delta['parallel_rules'])
        self.assertNotIn('movie.start',delta['rules'])

    def test_quality_gate_does_not_apply_picture_control(self):
        for build in nb.BUILDS:
            state = dict(mode='movie',frame_mode='1080p30',quality='high')
            for extra in [dict(active_tone='nlog'),dict(state='raw_recording',recorder='ninja_v')]:
                effects = nb.transition(self.rules,dict(state,**extra),build)['effects']
                self.assertEqual(effects['movie_midrange_sharpening_format_condition'],'met')
                self.assertNotIn('movie_midrange_sharpening_effect',effects)
            for mode in ['1080p120','1080p30_x4']:
                effects = nb.transition(self.rules,dict(state,frame_mode=mode,quality='normal'),build)['effects']
                self.assertEqual(effects['fixed_quality'],'high')
                self.assertNotIn('movie_midrange_sharpening_format_condition',effects)

    def test_adjacent_warning_does_not_inherit_the_previous_warning(self):
        html = ('<h3 id="advanced">A</h3><div><div><div id="ten" class="e__title">B</div>'
                '<p>First</p></div><div><div class="e__title">C</div><p>Second</p></div></div>'
                '<h3><a id="third"></a>D</h3><p>Third</p>')
        anchors = [key for node,key in nb.section_nodes(nb.parse(html),{'advanced','ten','third'})
                   if node.tag=='p']
        self.assertEqual(anchors,['ten','advanced','third'])
        self.assertTrue(self.rules['hdmi.high-setting']['urls'][1].endswith('#3840x2160_60p50p'))

    def test_notice_adapter_pins_trace_and_does_not_read_card_from_record_byte(self):
        import hashlib
        import json
        from tempfile import TemporaryDirectory
        # Synthetic rows exercise the projection, not evidence for the card.
        sample = {}
        for build in nb.BUILDS:
            sample[build] = {case:dict(result=dict(record=1,work=[[2,0],[2,19]],dispatch=[],
                             live=[0,0,int(case=='connected' and build=='C1.70')]))
                             for case in ('connected','no_request','depth1','queued')}
        with TemporaryDirectory() as d:
            path = Path(d)/'trace.json'
            path.write_text(json.dumps(sample))
            with self.assertRaises(ValueError):
                nb.notice_comparison(path,'C1.70')
            with patch.object(nb,'NOTICE_SHA',hashlib.sha256(path.read_bytes()).hexdigest()):
                for b in nb.BUILDS:
                    result = nb.notice_comparison(path,b)
                    self.assertEqual(result['outcome'],'refuted' if b=='C1.70' else 'open')
                    self.assertIn('card_movie',result['unknown'])
                    self.assertIn('pc_applied',result['unknown'])
                    self.assertNotIn('record',result['rows']['connected'])

    def test_scoped_parameters_and_pinned_evidence_edges(self):
        for build in nb.BUILDS:
            edges = list(nb.relations(self.rules,build))
            for item in ('en.09_menu_guide_03_03','en.09_menu_guide_04_02'):
                self.assertIn([item,'parameter',item+':prefix'],edges)
            self.assertIn(['hdmi.depth','compare_only','claim.nikon-depth-alone'],edges)
            self.assertIn(['claim.nikon-depth-alone','compared_at',nb.NOTICE_SOURCE], edges)
            self.assertIn(['hdmi.high-setting','source_url',self.rules['hdmi.high-setting']['urls'][1]],edges)
