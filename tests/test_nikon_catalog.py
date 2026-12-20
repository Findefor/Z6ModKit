"""Cross-check Nikon's public catalog, model and Reference Guide without local manuals."""
from collections import Counter, defaultdict
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import nikon_behavior as nb


# Nikon Reference Guide (EN 09), printed pp. 169–170. A dash in one quality
# column means the other quality is fixed, not a zero or unknown bitrate.
# resolution: width, height; table entry: playback rate, speed factor,
# maximum bitrate at High quality, maximum bitrate at Normal quality.
MOVIE_TABLE = {
    (3840, 2160): (
        (60, None, None, 360), (50, None, None, 360),
        (30, None, 144, None), (25, None, 144, None), (24, None, 144, None),
    ),
    (1920, 1080): (
        (120, None, 144, None), (100, None, 144, None),
        (60, None, 56, 28), (50, None, 56, 28),
        (30, None, 28, 14), (25, None, 28, 14), (24, None, 28, 14),
        (30, 4, 36, None), (25, 4, 36, None), (24, 5, 29, None),
    ),
}
FILE_FPS = {
    120: '119.88', 100: '100', 60: '59.94', 50: '50',
    30: '29.97', 25: '25', 24: '23.976',
}
DEFAULT_ROWS = {'playback': 20, 'photo': 94, 'movie': 38, 'custom': 118, 'setup': 110}
MENU_LOCALES = ('en', 'ru')


class NikonCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.menu = nb.read('menu.json')
        cls.pages = nb.read('manual.json')
        cls.base_url = nb.read('sources.json')['manual']
        cls.catalog = nb.catalog()
        cls.rules = nb.load()

    def assert_manual_source(self, source, locale):
        self.assertTrue(source.startswith(f'{self.base_url}{locale}/'), source)
        page, _, anchor = source.removeprefix(self.base_url).partition('#')
        self.assertIn(page, self.pages)
        if anchor:
            self.assertIn(anchor, self.pages[page]['anchors'])

    def test_default_rows_keep_bilingual_identity_and_catalog_links(self):
        expected_ids = {(group, row) for group, count in DEFAULT_ROWS.items()
                        for row in range(1, count + 1)}
        by_locale = {}
        for locale in MENU_LOCALES:
            rows = self.menu['defaults'][locale]
            by_row = {(row['group'], row['row']): row for row in rows}
            self.assertEqual(len(rows), len(expected_ids), locale)
            self.assertEqual(by_row.keys(), expected_ids, locale)
            by_locale[locale] = by_row
            for row in rows:
                with self.subTest(locale=locale, group=row['group'], row=row['row']):
                    self.assert_manual_source(row['source'], locale)
                    self.assertTrue(row['setting'].startswith(f'{locale}.'))
                    entry = self.catalog[row['setting']]
                    self.assertEqual(entry['group'], row['group'])
                    if row.get('applies_to') == 'Z7 II only':
                        self.assertNotIn(row, entry['defaults'])
                    else:
                        self.assertIn(row, entry['defaults'])
                    self.assert_manual_source(entry['source'], locale)

        en, ru = (by_locale[locale] for locale in MENU_LOCALES)
        pairs = defaultdict(set)
        for key in expected_ids:
            a, b = en[key], ru[key]
            pairs[a['setting']].add(b['setting'])
            with self.subTest(group=key[0], row=key[1]):
                self.assertEqual(a.get('legacy_code'), b.get('legacy_code'))
                self.assertEqual(a.get('applies_to'), b.get('applies_to'))
                self.assertEqual(len(a['path']), len(b['path']))
        # Every translated setting has exactly the same group of default rows.
        self.assertEqual(len(pairs), len({row['setting'] for row in ru.values()}))
        self.assertTrue(all(len(translations) == 1 for translations in pairs.values()))

    def test_movie_menu_and_capture_match_reference_table(self):
        menu_table = self.menu['movie_frame_size_rate']
        self.assert_manual_source(menu_table['source'], 'en')
        self.assertTrue(menu_table['guard_review_required'])
        expected_modes = [(width, height, fps, factor)
                          for (width, height), rows in MOVIE_TABLE.items()
                          for fps, factor, _, _ in rows]
        catalog_modes = [(r['width'], r['height'], r['nominal_fps'], r['slow_factor'])
                         for r in menu_table['rows']]
        self.assertCountEqual(catalog_modes, expected_modes)

        for build in nb.BUILDS:
            capture = list(nb.capture_matrix(self.rules, build))
            requested_modes = Counter((r['inputs']['size'], r['inputs']['fps'], r['inputs']['slow'])
                                      for r in capture)
            self.assertEqual(requested_modes, {
                (str(h), str(fps), 'on' if factor else 'off'): 8
                for _, h, fps, factor in expected_modes
            }, build)
            cases = {(r['inputs']['size'], r['inputs']['fps'], r['inputs']['slow'],
                      r['inputs']['area'], r['inputs']['quality'], r['inputs']['lens']): r
                     for r in capture}
            self.assertEqual(len(cases), len(capture), build)
            for row in capture:
                if row['status'] in {'forced', 'blocked'}:
                    with self.subTest(build=build, **row['inputs']):
                        self.assertTrue({'nominal_width_mm', 'nominal_height_mm', 'max_mbps'}
                                        .isdisjoint(row['constraints']))
            for (_, height), rows in MOVIE_TABLE.items():
                for fps, factor, high, normal in rows:
                    self.check_movie_rates(cases, build, height, fps, factor, high, normal)

    def check_movie_rates(self, cases, build, height, fps, factor, high, normal):
        area = 'dx' if height == 2160 and fps in (50, 60) else 'fx'
        for quality, bitrate in (('high', high), ('normal', normal)):
            with self.subTest(build=build, size=height, fps=fps, factor=factor, quality=quality):
                slow = 'on' if factor else 'off'
                row = cases[str(height), str(fps), slow, area, quality, 'fx']
                effects = row['constraints']
                self.assertFalse(row['conflicts'])
                self.assertEqual(effects['file_fps'], FILE_FPS[fps])
                if bitrate is None:
                    self.assertEqual(row['status'], 'forced')
                    self.assertIn('quality', row['forced'])
                    self.assertEqual(effects['fixed_quality'], 'normal' if high is None else 'high')
                else:
                    self.assertEqual(row['status'], 'no_known_exclusion')
                    self.assertEqual(effects['max_mbps'], str(bitrate))
                if factor:
                    self.assertEqual(effects['slow_factor'], str(factor))
                    self.assertEqual(effects['read_nominal_fps'], str(fps * factor))
                else:
                    self.assertNotIn('slow_factor', effects)
                if factor or fps in (100, 120):
                    dx_lens = cases[str(height), str(fps), slow, area, quality, 'dx']
                    self.assertEqual(dx_lens['status'], 'blocked')

    def test_movie_area_dimensions_and_forced_dx(self):
        # Nikon online manual, "Choose Image Area": nominal dimensions, not
        # exact raster aspect ratios nor sensor row-readout measurements.
        for build in nb.BUILDS:
            for area, width, height in (('fx', '35.9', '20.1'), ('dx', '23.4', '13.1')):
                with self.subTest(build=build, size='1080', area=area):
                    result = nb.evaluate(self.rules, dict(mode='movie', area=area,
                                         size='1080', fps='60', slow='off'), build)
                    effects = result['effects']
                    self.assertNotIn('fixed_area', effects)
                    self.assertEqual((effects['nominal_width_mm'], effects['nominal_height_mm']),
                                     (width, height))
            capture = list(nb.capture_matrix(self.rules, build))
            for fps in ('50', '60'):
                with self.subTest(build=build, size='2160', fps=fps):
                    rows = [r for r in capture if r['inputs'] == dict(
                        mode='movie', size='2160', fps=fps, slow='off',
                        area='fx', quality='normal', lens='fx')]
                    self.assertEqual(len(rows), 1)
                    self.assertEqual(rows[0]['status'], 'forced')
                    self.assertEqual(rows[0]['forced'], ['area'])
                    self.assertEqual(rows[0]['constraints']['fixed_area'], 'dx')

    def test_hdmi_reset_catalog_matches_model_without_granting_output(self):
        hdmi_settings = {'en': 'en.09_menu_guide_06_23', 'ru': 'ru.sum_hdmi_203'}
        translations = {'Auto': 'auto', 'Авто': 'auto',
                        'Off': 'off', 'Выкл.': 'off', '8 bit': '8', '8 бит': '8'}
        fields = {
            47: 'resolution_default', 49: 'range_default', 50: 'external_control_default',
            51: 'depth_default', 52: 'tone_default', 53: 'assist_default',
        }
        for locale, setting in hdmi_settings.items():
            defaults = {fields[r['row']]: translations[r['default']]
                        for r in self.catalog[setting]['defaults'] if r['row'] in fields}
            self.assertEqual(defaults, dict(resolution_default='auto', range_default='auto',
                             external_control_default='off', depth_default='8',
                             tone_default='off', assist_default='off'), locale)
            for build in nb.BUILDS:
                result = nb.evaluate(self.rules, {'event': 'setup_defaults'}, build)
                self.assertEqual(result['effects'], defaults, (locale, build))

    def test_photo_5_to_4_is_z7_only_and_iso_defaults_are_mode_specific(self):
        for locale in MENU_LOCALES:
            entries = self.menu['defaults'][locale]
            index = {(entry['group'], entry['row']): entry for entry in entries}
            with self.subTest(locale=locale):
                row = index['custom', 53]
                self.assertIn('5:4', row['path'][-1])
                self.assertEqual(row['applies_to'], 'Z7 II only')
                self.assertIsNone(row['default'])
                photo_area = self.catalog[index['photo', 9]['setting']]
                for setting in (self.catalog[row['setting']], photo_area):
                    tokens = setting['option_tokens'] or []
                    self.assertFalse(any('5:4' in token['label'] for token in tokens))
                self.assertEqual(index['photo', 9]['default'], 'FX (36×24)')
                self.assertIsNone(index['photo', 18]['default'])
                self.assertEqual(index['photo', 18]['default_by_mode'],
                                 {'auto': 'auto', 'P': 100, 'S': 100, 'A': 100, 'M': 100})
                self.assertEqual(index['photo', 20]['default'], '51200')
                self.assertEqual(index['movie', 11]['default'], '100')
        for build in nb.BUILDS:
            result = nb.evaluate(self.rules, dict(mode='photo', photo_image_area='aspect_5_4'), build)
            self.assertEqual(result['effects']['photo_image_area_option'], 'unavailable', build)
