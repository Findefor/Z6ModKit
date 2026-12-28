import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_manager_gap as manager


def tail_rows():
    def row(tag, time, **kw):
        return dict(tag=tag, t=time, regs=[0]*16, **kw)

    rows = [row('stream_publish', 1, registered9=1), row('job_input', 2),
            row('stream_end', 3, registered9=1), row('refresh', 4, frame34=[11, 169, 21, 1, 19]),
            row('submit34', 5), row('refill_gate', 6, registered9=0), row('job_input', 7),
            row('refresh', 8, frame34=[12, 170, 21, 1, 20])]
    for k in (0, 2):
        rows[k]['regs'][0] = 9
    rows[2]['regs'][4] = 21
    for p, r, work in ((1, 3, 500), (6, 7, 600)):
        rows[p]['regs'][4:6] = [rows[r]['frame34'][0], work]
        rows[p]['regs'][14] = manager.route.LINKS['C1.62'][0]
        rows[r]['regs'][0] = work
    rows[4]['regs'][4] = 11
    rows[5]['regs'][4] = 500
    return rows


class ManagerTests(unittest.TestCase):
    def test_reused_frame_and_cfg_do_not_imply_generation(self):
        factory = dict(regs=[0]*15, mode=10, task=[1, 10, 0, 0], registered=0)
        factory['regs'][4:9] = [1, 0, 123, 0, 10]
        manager.generation(factory, 1, 123)
        for mode in (29, 21):
            other = copy.deepcopy(factory)
            other['regs'][8] = other['mode'] = other['task'][1] = mode
            with self.assertRaises(ValueError):
                manager.generation(other, 1, 123)
        for key, value in (('task', [4, 10, 2, 21]), ('registered', 1)):
            with self.assertRaises(ValueError):
                manager.generation(dict(factory, **{key: value}), 1, 123)

    def test_draining_is_not_refill_or_submission(self):
        rows = tail_rows()
        self.assertEqual(manager.terminal(rows, 10)['last_submit'], 5)
        for i, key, value in ((5, 'registered9', 1), (2, 'registered9', 0),
                              (7, 'frame34', [12, 170, 29, 1, 20])):
            bad = copy.deepcopy(rows)
            bad[i][key] = value
            with self.assertRaises(ValueError):
                manager.terminal(bad, 10)
        extra = dict(rows[4], t=9, regs=[0]*16)
        extra['regs'][4] = 12
        with self.assertRaises(ValueError):
            manager.terminal(rows+[extra], 10)
        with self.assertRaises(ValueError):
            manager.terminal(rows[:4]+rows[5:], 10)
        wrong = copy.deepcopy(rows)
        wrong[7]['regs'][0] = 500
        with self.assertRaises(ValueError):
            manager.terminal(wrong, 10)


if __name__ == '__main__':
    unittest.main()
