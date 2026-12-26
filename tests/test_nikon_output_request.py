"""Public counterexamples to request attribution; these do not run the ROM."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1]/'scripts'), *sys.path]):
    import check_nikon_output_request as check


# Independent transcription of the two boundary summaries, not a local trace.
CASES = {
    'C1.70': (0x1042fb79, 0xc20986a0, 0xc181c584, 0x10541c65, 0x10541d75, 0x10543d15),
    'C1.62': (0x1042ec91, 0xc2095a60, 0xc181c324, 0x1053e155, 0x1053e265, 0x1054019d),
}


def fixture(build):
    retry, channel, signal, start, stop, connect = CASES[build]
    pending = (1, retry, channel)
    rows = [check.Boundary(r, 2, 0, pending, ()) for r in (6, 6, 7, 5, 0)]
    rows += [check.Boundary(0, 4, 1, (0, 0, 0), ((signal, 0x2000),))]*2
    return rows, [(start, 1), (stop, 0), (connect, 0)], [(0, 3, 1), (0, 16, 0), (1, 16, 0)]


class RequestTests(unittest.TestCase):
    def test_scoped_replay(self):
        self.assertEqual(set(CASES), set(check.SITES))
        for build in CASES:
            check.validate(build, *fixture(build))
            with self.assertRaises(ValueError):
                check.replay(b'not the stock master', build)

    def test_retry_not_an_early_worker_event(self):
        for build in CASES:
            rows, calls, outputs = fixture(build)
            wake = rows[-1].signals
            for index, change in (
                    (0, dict(slot=(0, 0, 0))), (1, dict(signals=wake)),
                    (2, dict(mode=1)), (3, dict(channel=4)), (4, dict(slot=rows[-1].slot)),
                    (5, dict(slot=rows[0].slot)), (5, dict(signals=())),
                    (5, dict(signals=((wake[0][0], 0x80),))), (6, dict(signals=wake*2))):
                altered = rows.copy()
                altered[index] = rows[index]._replace(**change)
                with self.subTest(build=build, index=index, change=change), self.assertRaises(ValueError):
                    check.validate(build, altered, calls, outputs)

    def test_stop_and_connect_have_matching_arguments_not_origins(self):
        for build in CASES:
            rows, calls, outputs = fixture(build)
            start, stop, connect = calls
            for other in ([start, connect, stop], [start, stop, stop], [start, connect],
                          [(start[0], 0), stop, connect], [(start[0] & ~1, 1), stop, connect]):
                with self.assertRaises(ValueError):
                    check.validate(build, rows, other, outputs)

    def test_stop_change_does_not_require_3300(self):
        for build in CASES:
            rows, calls, outputs = fixture(build)
            for stop in ((1, 16, 0), (0, 3, 0), (0, 16, 1)):
                with self.assertRaises(ValueError):
                    check.validate(build, rows, calls, [outputs[0], stop, outputs[2]])
