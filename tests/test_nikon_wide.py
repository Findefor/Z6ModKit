"""Public controls for mode-7 byte coverage and generation identity."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_wide import GAP, PITCH, check_movie, check_descriptors
from avc_producer_stream import SOURCE, transfers


class WideTest(unittest.TestCase):
    def test_strides_are_not_a_color_transform(self):
        pair = (0xce000000, 0xce1ffe00)
        bus = list(transfers(pair, pitch=PITCH, gap=GAP))
        self.assertEqual(len(bus), 3240)
        self.assertEqual(bus[2], ('read', SOURCE + 3024, 1920))
        self.assertEqual(bus[3], ('write', pair[0] + 1920, 1920))
        self.assertEqual(bus[2160], ('read', SOURCE + 0x342420, 1920))
        self.assertEqual(bus[-1], ('write', pair[1] + 539 * 1920, 1920))
        self.assertNotEqual(list(transfers(pair))[2], bus[2])

    def test_hdmi_is_not_the_avc_pair(self):
        def plane(width, address, active=(1920, 1080)):
            return dict(tag=1, format=2, pitch=(width, width), planes=(address, address+0x1ffe00),
                        active=active, storage=(1920, 1088))
        data = dict(source=plane(3024, 0x97000000, (2014, 1130)), hdmi=plane(2880, 0x99000000),
                    card=dict(plane(1920, 0xce000000), tag=2, format=0))
        check_descriptors(data, True)
        for key in ('hdmi', 'source'):
            ambiguous = deepcopy(data)
            ambiguous[key]['planes'] = data['card']['planes']
            with self.assertRaises(AssertionError):
                check_descriptors(ambiguous, True)

    def test_reject_120p_generation_or_unchanged_input_sequence(self):
        info = dict(decoded=15, ffprobe_packets=15, timescale=30000, duration=15015, idr_count=1,
                    p_skip_count=14, sha256='7ec1fb484ba994425ed741fa72146a6db01d53ded5c598a99a589efe12379e3b')
        inputs = [dict(y=i*2, c=i*2+1, y_sha256=str(i), c_sha256='gray',
                       fresh=True, transactions=3240, submit=dict(result=1)) for i in range(15)]
        idr = dict(generation=3, reads=[dict(address=4, sha256='2'), dict(address=5, sha256='gray')])
        run = dict(file=info, inputs=inputs, results=[idr]+[dict(generation=None, reads=[])]*14)
        check_movie(run)
        for field, change in [(idr, dict(generation=1)), (inputs[2], dict(y=0)),
                              (inputs[0], dict(y_sha256='1')), (info, dict(timescale=120000))]:
            saved = field.copy()
            field.update(change)
            with self.assertRaises(AssertionError):
                check_movie(run)
            field.update(saved)
