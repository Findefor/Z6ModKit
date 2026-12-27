import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_launch as launch
from check_nikon_launch import route


def setup_rows(build, lane):
    tags = ('pool', 'job_input', 'refresh', 'job_input', 'stream_init', 'stream_builder', 'stream_publish')
    rows = [dict(tag=tag, t=t, regs=[0]*16, cpu=0) for t, tag in enumerate(tags)]
    pool, prep, refresh, select, init, builder, publish = (r['regs'] for r in rows)
    _, call, after, entry, stream = route.STREAM[build]
    job = route.CALLER[build].input_job
    rows[0]['mode'] = 10
    rows[2]['frame34'] = [0x3000, 1, 10, 0, 0, 1, 0x9000, lane, 1, 1]
    pool[4] = prep[4] = select[4] = init[4] = publish[4] = 0x3000
    prep[0] = select[0] = 10
    prep[14], select[14] = route.LINKS[build][0], route.LINKS[build][3]
    prep[5] = select[9] = init[9] = 0x5000
    refresh[:3] = [0x5000, route.CALLBACKS[build][1], route.OPS[build][1][0]]
    init[:2], init[8], init[14] = [9, job], 9, after+1
    builder[:3] = [job, stream+0x88, stream+0x48]
    builder[9], builder[14:] = 9, [entry+0xb3, route.BUILDER[build]]
    publish[:4], publish[14] = [9, 0, 0, job], call+0x2d
    for row, value in zip(rows[4:], (0, 0, 1)):
        row['registered9'] = value
    return rows


class LaunchTests(unittest.TestCase):
    def test_both_lanes_require_new_registration(self):
        for build, lane in [('C1.70', 5), ('C1.70', 1), ('C1.62', 1)]:
            rows = setup_rows(build, lane)
            self.assertEqual(launch.setup(rows, build, lane)['publish'], 6)
            for i, key, value in ((4, 'registered9', 1), (6, 'registered9', 0), (5, 'cpu', 1)):
                other = copy.deepcopy(rows)
                other[i][key] = value
                with self.assertRaises(ValueError):
                    launch.setup(other, build, lane)
            with self.assertRaises(ValueError):
                launch.setup(rows[:2]+rows[3:], build, lane)

    def test_wrong_frame_or_generation(self):
        rows = setup_rows('C1.70', 5)
        for k, value in ((0, 7), (1, 2), (2, 21), (7, 1), (8, launch.LOG)):
            other = copy.deepcopy(rows)
            other[2]['frame34'][k] = value
            with self.assertRaises(ValueError):
                launch.setup(other, 'C1.70', 5)
        other = rows[:3]+[dict(rows[4], tag='stream_end')]+rows[3:]
        with self.assertRaises(ValueError):
            launch.setup(other, 'C1.70', 5)

    def test_prepared_frame_is_not_a_running_frame(self):
        rows = [dict(tag='accepted', t=1),
                dict(tag='refresh', t=2, frame34=[7, 170, 21, 1, 20, 1, 0xc3c5a040]),
                dict(tag='pool', t=3, regs=[0]*4+[7], mode=10, phase=3),
                dict(tag='w8', t=4, regs=[0, 2016, 1130]),
                dict(tag='w8', t=5, regs=[0, 2016, 1130]),
                dict(tag='key', t=7, phase=3), dict(tag='finished', t=8, phase=4),
                dict(tag='refresh', t=9, frame34=[7, 1, 29, 0, 0, 1, 0xc3c5a040])]
        self.assertEqual(launch.no_launch(rows)['stop'], 8)
        for tag in ('job_input', 'stream_init', 'rgb_init', 'stream_publish'):
            with self.assertRaises(ValueError):
                launch.no_launch(rows[:5]+[dict(tag=tag, t=6, regs=[10])]+rows[5:])
        with self.assertRaises(ValueError):
            launch.no_launch(rows[:3]+rows[4:])


if __name__ == '__main__':
    unittest.main()
