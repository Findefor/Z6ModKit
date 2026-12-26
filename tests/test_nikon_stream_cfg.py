"""Public controls for cold lane provenance, not substitutes for the private guests."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_lane import Event
import check_nikon_stream_cfg as cfg


def event(tag, *args):
    return Event(tag, args, cfg.EDGE+1, cfg.EDGE+2)


class TestStreamCfg(unittest.TestCase):
    def test_mask_and_handler(self):
        for build, (call, *_) in cfg.LINK.items():
            s = cfg.LANE[build]
            rows = [event('api', 0, call, 0, 1, 0), event('callback', 0, 0x3000, 2),
                    event('packet', 0, 0x4000, s.disable | 1, 2),
                    event('update', s.disable+0x53, 2, 0),
                    event('template', 10, s.template, 2, 0, 5, 1), event('stored', s.template, 1)]
            self.assertEqual(cfg.disable(rows, build), (rows[0], rows[-1]))
            for invalid in (rows[:-1], rows+[rows[-1]], rows[:1]+rows[2:],
                            rows[:2]+[event('packet', 0, 0x4000, s.enable | 1, 2)]+rows[3:],
                            rows[:1]+[event('callback', 0, 0x3000, 1)]+rows[2:],
                            rows[:-1]+[event('stored', s.template, 5)]):
                with self.assertRaises(ValueError):
                    cfg.disable(invalid, build)

    def test_snapshot_and_reverse_transfer(self):
        new, old, template = 0x6000, 0x3000, 0x10000
        sig = (1, 0, 1, 0x04040104, 1080)
        group = [event('copy', new+0xac, template, 0x428, 1), event('copied', new+0xac, 1),
                 event('snapshot', 13, new, *sig), event('snapshot', 14, new, *sig)]
        cfg.block(group, new, template, 1, 1)
        for arguments in ((new, template, 5, 1), (old, template, 1, 1), (new, template, 1, cfg.LOG)):
            with self.assertRaises(ValueError):
                cfg.block(group, *arguments)
        restored = (1, 0, cfg.LOG, *sig[3:])
        pair = [event('bridge', 29, new, old, 0x2f90, *restored),
                event('bridge', 30, new, old, 0x200, *restored)]
        cfg.restore(pair, new, old, 1, 0x220)
        for arguments in ((old, new, 1, 0x220), (new, new, 1, 0x220), (new, old, 1, 0x200)):
            with self.assertRaises(ValueError):
                cfg.restore(pair, *arguments)
        with self.assertRaises(ValueError):
            cfg.restore(pair[:1], new, old, 1, 0x220)

    def test_runtime_history_not_an_assumed_zero(self):
        new, old, history = 0x9000, 0x6000, 0x3000
        rows = [dict(tag=tag, t=i, regs=[0]*16, cpu=0, tone35=0, control35=[21, 21, 0, 0, 0, 0],
                     history35=[history, 0, 0, old, 5 if i < 2 else 1, cfg.LOG],
                     new35=[new, 1, cfg.LOG if i == 3 else 1])
                for i, tag in enumerate(('mode_input', 'merge35', 'restore35', 'mode_input'))]
        a, m, r, b = rows
        m['regs'][4] = b['regs'][4] = r['regs'][8] = history
        m['regs'][7] = a['regs'][0] = new
        r['regs'][:2] = [old, new]
        cfg.witness(rows, a, b, old, 1)
        for i, name, j in ((1, 'history35', 1), (1, 'history35', 2), (2, 'history35', 4),
                           (2, 'regs', 0), (3, 'new35', 2), (0, 'new35', 1)):
            altered = copy.deepcopy(rows)
            altered[i][name][j] ^= 1
            with self.assertRaises(ValueError):
                cfg.witness(altered, altered[0], altered[-1], old, 1)

    def test_passive_tcg_requires_both_directions(self):
        new, old, h, d = 0x9000, 0x6000, 0xc1868670, 0xc18685f0
        fields = [(0x10321c76, 0, 0, h, d, 0), (0x10321918, 1, 0, new, old, 0),
                  (0x10321ce4, old, new, 0, d, h), (0x10321d34, 10, 21, h, d, h)]
        rows = ['TP 17']
        for i, regs in enumerate(fields):
            values = [0, *regs, 0x150a if i == 3 else 0x1515, 0, 0, 0, 0, 0,
                      old, 5 if i < 2 else 1, cfg.LOG, new, 1, cfg.LOG if i == 3 else 1, 0]
            rows.append('CG35 cfg '+' '.join(format(n, 'x') for n in values))
        with self.assertRaises(ValueError):
            cfg.cg_rows(rows)
        group = cfg.cg_rows(rows+['TP 18'])
        self.assertEqual((group[0].low, group[-1].high), (17, 18))
        cfg.cg_pair(group, old, new, 1, True)
        for i, j in ((0, 11), (1, 2), (1, 4), (1, 5), (2, 2), (2, 3), (2, 14), (3, 7)):
            altered = group[:]
            args = list(altered[i].args)
            args[j] ^= 1
            altered[i] = altered[i]._replace(args=tuple(args))
            with self.assertRaises(ValueError):
                cfg.cg_pair(altered, old, new, 1, True)

    def test_tail_needs_work_store_and_both_skips(self):
        work, frame = 0x3000, [0x5000, 170, 21, 1, 20]
        marked = dict(frame34=frame, regs=[work])

        def sequence(error):
            return [event('work', 1, pc, work, error, 0, *frame, work, 0, 0)
                    for pc in (0x1026aed6, 0x1026b0a4)]

        store = event('work', 1, 0x1026a8e4, work, 0, 0, *frame, 0xa0400000, 1, 0)
        cfg.cg_nodes(sequence(0), marked, False)
        cfg.cg_nodes([store]+sequence(1), marked, True)
        for group in (sequence(1), [store]+sequence(0), [store]+sequence(1)[::-1],
                      [store]+sequence(1)[:-1], [store, store]+sequence(1)):
            with self.assertRaises(ValueError):
                cfg.cg_nodes(group, marked, True)
        for pos in (0, 2, 3, 5, 6, 10, 11):
            args = list(store.args)
            args[pos] ^= 1
            with self.assertRaises(ValueError):
                cfg.cg_nodes([store._replace(args=tuple(args))]+sequence(1), marked, True)

    def test_wait_success_is_not_a_positive_output_word(self):
        frame, work, event, handle = 0x3000, 0x5000, 0x7000, 0x80
        marked = dict(frame34=[frame, 170, 21], regs=[work])
        sp, output, result = 0x9000, 0x9430, 0xa0400000

        def sample(pc, args, svc, lr, addr, value):
            return (pc, 1, 0xa0401, 0, 3, 3, *args, frame, work, 1, 0, 0, 0, 0, 0,
                    svc, sp, lr, addr, 1, value)

        samples = [sample(0x1026a8bc, (event, 0x82000000, output, 1000), 0, 0x1029a553, event, handle),
                   sample(0x1026a8c0, (1, 0, 0, 0), cfg.WAIT, 0, output, result),
                   sample(0x1026a8dc, (0, 0, 0, 0), cfg.CLEAR, 0, output, result)]
        cfg.event_wait(samples, marked, result, event, handle)
        for row, col in ((0, 7), (0, 8), (0, 23), (1, 6), (1, 10), (1, 23), (2, 11),
                         (2, 19), (2, 21), (2, 23)):
            altered = samples[:]
            args = list(altered[row])
            args[col] ^= 1
            altered[row] = tuple(args)
            with self.assertRaises(ValueError):
                cfg.event_wait(altered, marked, result, event, handle)

    def test_manager_handoff_needs_stack_and_later_state(self):
        for build, phase, target, request, caller, relay in (
                ('C1.70', 0, 21, 0xc237a754, 0x103d3045, 0x10321f1b),
                ('C1.62', 3, 10, 0xc2377ad4, 0x103d2215, 0x103215a7)):
            tags = ['mode_input', 'post34', 'take34', 'mode34', 'teardown34', 'stream_end']
            rows = [dict(t=i, tag=k, cpu=0, phase=phase, regs=[0]*16, task34=[4, target, 2, 21])
                    for i, k in enumerate(tags)]
            select, post, take, mode, _, release = rows
            select['regs'][0] = 0x8000
            select['regs'][13:15] = [0x2050, cfg.LINK[build][3]]
            post['task34'] = [2, 21, 2, 21]
            post['regs'][:2] = [request, 0x8000]
            post['regs'][13] = 0x2000
            stack = post['task_stack'] = [0]*21
            stack[9:11] = [caller, 0x8000]
            stack[12] = stack[20] = target
            stack[19] = relay
            take['regs'][4] = 0x8000
            mode['regs'][:2] = [21, 1]
            self.assertEqual(cfg.manager_handoff(rows, release, build)['target'], target)
            for i, name, j in ((0, 'regs', 0), (1, 'task_stack', 10), (1, 'task_stack', 12),
                               (1, 'task_stack', 20), (2, 'task34', 1), (3, 'regs', 1),
                               (4, 'task34', 3)):
                altered = copy.deepcopy(rows)
                altered[i][name][j] ^= 1
                with self.assertRaises(ValueError):
                    cfg.manager_handoff(altered, altered[-1], build)

    def test_preview_tail_requires_unmarked_work(self):
        tags = ['stream_end', 'refresh', 'node77_35', 'job_input', 'refresh', 'node77_35']
        rows = [dict(t=cfg.EDGE+i, tag=tag, cpu=int(tag in ('node77_35', 'job_input')),
                     phase=0, regs=[0]*16) for i, tag in enumerate(tags)]
        release, first, x, wait, last, y = rows
        for i, (frame, cb) in enumerate(((first, x), (last, y))):
            work = frame['regs'][0] = 0x4000+i*0x100
            frame['frame34'] = [0x8000+0x800*i, 131+i, 21, 0, 0, 1, 0x5000, 5, cfg.LOG, 1]
            cb['regs'][:3] = [work, 0x1026b013, 0xc2bb10ac]
            cb['node35'] = frame['frame34'][:5]+[i, 0]
        wait['regs'][14] = cfg.LINKS['C1.70'][1]
        wait['regs'][5:7] = [first['frame34'][0], first['regs'][0]]
        restart = dict(tag='refresh', t=y['t']+1, frame34=[0x9000, 1, 10, 0, 0])
        rows.append(restart)
        self.assertEqual(cfg.preview_tail(rows, release, True)['skipped'], y['t'])
        self.assertNotIn('skipped', cfg.preview_tail([release, first, wait, last, restart], release, False))
        for i, name, j in ((1, 'frame34', 3), (2, 'regs', 0), (3, 'regs', 5), (4, 'frame34', 4),
                           (5, 'node35', 5), (5, 'node35', 6), (6, 'frame34', 2)):
            altered = copy.deepcopy(rows)
            altered[i][name][j] ^= 1
            with self.assertRaises(ValueError):
                cfg.preview_tail(altered, altered[0], True)
