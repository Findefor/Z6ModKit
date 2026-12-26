"""Private guests are not needed to reject changed or missing input instances."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_nikon_stream_wire import DELAY, TARGET, PUSH_ID, phase, schedule


class StreamWireTest(unittest.TestCase):
    def manifest(self, due):
        return dict(observer='wire', deadline=due//1_000_000, timed=[
            [due if ns == TARGET else ns, list(PUSH_ID), phase.origin.PUSH_SHA]
            for ns in range(11_600_000_000, 48_000_000_000, 2_000_000_000)])

    def test_move_only_one_instance(self):
        for due in (TARGET, DELAY):
            case = self.manifest(due)
            self.assertEqual(schedule(case)[0], due)
            for column, value in ((0, 38_200_000_000), (1, [9, 2, 1]), (2, '0'*64)):
                changed = self.manifest(due)
                changed['timed'][13][column] = value
                with self.assertRaises(ValueError):
                    schedule(changed)

    def test_no_missing_or_duplicate_instance(self):
        case = self.manifest(DELAY)
        packet = case['timed'].pop(13)
        with self.assertRaises(ValueError):
            schedule(case)
        case['timed'][13:13] = [packet, packet]
        with self.assertRaises(ValueError):
            schedule(case)
