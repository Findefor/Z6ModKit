import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_routes as routes
from collect_nikon_routes import collect
from relink_nikon_routes import header
from run_nikon_routes import inputs


class Routes(unittest.TestCase):
    def test_sink_checksum(self):
        raw = bytearray(256)
        raw[132:134] = bytes([65, 34])
        raw[-1] = -sum(raw[128:-1]) % 256
        with patch.object(Path, 'read_text', return_value='{'+','.join(map(str, raw))+'}'):
            current, changed = [bytes(map(int, header(v).split('{')[1].split('}')[0].split(',')))
                                for v in (34, 32)]
        self.assertEqual(current, raw)
        self.assertEqual([j for j in range(256) if current[j] != changed[j]], [133, 255])
        self.assertEqual(sum(changed[128:]) % 256, 0)
        self.assertEqual(changed[133], 32)

    def test_declaration_is_not_selection(self):
        match = dict(regs=[0]*15, stack=[0]*24)
        match['stack'][4:6] = [34, 1]
        match['stack'][8:10] = [32, 1]
        match['regs'][7] = match['regs'][12] = 32
        result = dict(regs=[0]*15)
        result['regs'][13] = 0xfc
        result['regs'][0] = result['regs'][9] = 32
        published = dict(regs=list(result['regs']))
        routes.check_match(32, 0, match, result, published)
        published['regs'][9] = 34
        with self.assertRaisesRegex(ValueError, 'not selected'):
            routes.check_match(32, 0, match, result, published)
        result['regs'][0] = result['regs'][9] = 34
        match['regs'][7] = match['regs'][12] = 34
        with self.assertRaisesRegex(ValueError, 'not selected'):
            routes.check_match(32, 0, match, result, published)

    def test_only_one_saved_choice(self):
        self.assertEqual(inputs([(3, 5)], 1), [(3, 5), (0x100, 1)])
        with self.assertRaises(ValueError):
            inputs([(0x100, 0)], 1)

    def test_common_stream_does_not_absorb_added_probes(self):
        original = [b'DC36 103220a6 0\n', b'DH36 103220a6 0\n']
        extra = [b'TP 36000000000 stop\n', b'DC36 10657d1e 0\n', b'RC39 0\n']
        dest = io.BytesIO()
        self.assertEqual(collect(original), collect(extra+original, dest))
        self.assertEqual(dest.getvalue(), b''.join(extra+original))
        self.assertNotEqual(collect(original), collect(original[::-1]))

    def test_only_selected_input_may_change(self):
        a = dict(binary='34', settings=[[256, 0]], initial={'flash.img': 'a', 'scene': 's'}, final={})
        b = dict(a, binary='32')
        routes.contrast(a, b, 'sink')
        c = dict(a, settings=[[256, 1]], initial={'flash.img': 'b', 'scene': 's'})
        routes.contrast(a, c, 'choice')
        with self.assertRaisesRegex(ValueError, 'other boot'):
            routes.contrast(a, dict(c, binary='32'), 'choice')
        with self.assertRaisesRegex(ValueError, 'other boot'):
            routes.contrast(a, dict(b, initial=c['initial']), 'sink')
