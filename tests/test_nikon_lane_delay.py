import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_lane_delay as delay


def call_fixture(build):
    """Synthetic register witnesses with TP and bus clock brackets."""
    sp = 0x9000
    caller = delay.lane.CALLERS[build][0]
    lines = ['TP 100']

    def outer(stage, value):
        lines.append(f'LN wait 0 {stage} {value:x} 0 {sp:x} {caller:x}')

    def probe(tag, frame, r0=0, r1=0, r2=0, index=0):
        words = (r0, r1, r2, 0, index, 0, frame, 0)
        lines.append(f'LD {tag} 0 ' + ' '.join(f'{word:x}' for word in words))

    outer('1b', 2)
    lines.append('LN bus 110')
    caller_frame = sp - 16
    for tag, value in (('3a00-r', 0), ('3a01-r', 0), ('state-pre', 2),
                       ('state-ret', 3), ('sanitize-ret', 0), ('mode-ret', 0)):
        probe(tag, caller_frame, value)
    probe('dispatch', caller_frame, 3, 1)
    pipeline_frame = 0x8800
    probe('pipeline', pipeline_frame, 2, 1)
    apply_frame = pipeline_frame - 0x58
    for tag in ('lock', 'lock-ret', 'pre-config', 'pre-config-ret', 'apply'):
        probe(tag, apply_frame)

    for index in range(5):
        if index == 1:
            lines.extend(('TP 200', 'TP 8700000000'))
        for tag in ('try', 'try-ret', 'post', 'post-ret'):
            probe(tag, apply_frame - 0xc8, 2, index, index=index)
        if index == 1:
            lines.append('LN bus 8700000010')

    probe('apply-ret', apply_frame)
    probe('dispatch-ret', caller_frame)
    outer('1c', 1)
    lines.append('TP 8700000100')
    return lines


def control_arm(edge_ms, hpd=True):
    start = edge_ms * 1_000_000 + 90
    end = start + 8_700_000_000
    return dict(build='C1.70', inputs={'scene.bin': 'fixture'}, binary='model',
                edge_ms=edge_ms, hpd=hpd, class1=hpd, selector0=hpd,
                call={'outer-1b': (start, start + 10), 'outer-1c': (end, end + 30)}
                if hpd else None)


class LaneDelay(unittest.TestCase):
    def test_virtual_clock_brackets_and_gap(self):
        for build in delay.lane.CALLERS:
            with self.subTest(build=build):
                result = delay.continued_call(delay.subcalls(call_fixture(build)), build)
                self.assertEqual(result['outer-1b'], (100, 110))
                self.assertEqual(result['outer-1c'], (8_700_000_010, 8_700_000_100))
                self.assertEqual(result['post0'], (110, 200))
                self.assertEqual(result['route1'], (8_700_000_000, 8_700_000_010))
                self.assertEqual(result['gap_ns'], (8_699_999_800, 8_699_999_900))
        self.assertIsNone(delay.continued_call(delay.subcalls(['TP 100']), 'C1.70'))

    def test_clock_and_record_errors(self):
        probe = 'LD resource 0 0 0 0 0 0 0 0 0'
        for lines, reason in (
            (['TP 200', probe, 'LN bus 199'], 'regressing clock'),
            (['TP 100', probe], 'unbounded tail'),
            (['LN wait 1 1b 2 0 9000 123'], 'bad outer TCG witness'),
            ([probe.replace('resource 0', 'resource 1')], 'bad lane-delay TCG witness'),
            (['TP '], 'missing TP clock'),
            (['LN bus '], 'missing bus clock'),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                delay.subcalls(lines)

    def test_missing_duplicate_wrong_stack_or_index(self):
        rows = delay.subcalls(call_fixture('C1.70'))
        for i, row in enumerate(rows):
            with self.subTest(dropped=row.tag, index=i), self.assertRaises(ValueError):
                delay.continued_call(rows[:i] + rows[i+1:], 'C1.70')
        with self.assertRaisesRegex(ValueError, 'expected one outer-1b'):
            delay.continued_call(rows + rows, 'C1.70')
        for tag, index in (('dispatch', 6), ('apply', 6), ('post', 4), ('outer-1c', 3)):
            i = next(i for i, row in enumerate(rows) if row.tag == tag)
            args = list(rows[i].args)
            args[index] ^= 1
            mutated = rows[:i] + [rows[i]._replace(args=tuple(args))] + rows[i+1:]
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                delay.continued_call(mutated, 'C1.70')
        with self.assertRaisesRegex(ValueError, 'mixed outer call'):
            delay.continued_call(rows, 'C1.62')

    def test_shift_control_and_sham(self):
        early, late, sham = control_arm(21000), control_arm(23000), control_arm(22000, False)
        self.assertEqual(delay.controls(early, late, sham), {
            'entry_shift_ns': (1_999_999_990, 2_000_000_010),
            'return_shift_ns': (1_999_999_970, 2_000_000_030),
            'edge_shift_ms': 2000,
        })
        for change, reason in (
            (dict(build='C1.62'), 'changed control inputs'),
            (dict(binary='other'), 'changed control inputs'),
            (dict(inputs={}), 'changed control inputs'),
            (dict(edge_ms=21000), 'wrong control schedule'),
            (dict(hpd=True), 'wrong control schedule'),
            (dict(class1=True), 'sham changed lane'),
            (dict(selector0=True), 'sham changed lane'),
            (dict(call=early['call']), 'sham changed lane'),
        ):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, reason):
                delay.controls(early, late, dict(sham, **change))
        with self.assertRaisesRegex(ValueError, 'missing qualifying enable'):
            delay.controls(early, dict(late, call=None), sham)
        with self.assertRaisesRegex(ValueError, 'entry did not shift'):
            delay.controls(early, dict(late, call=early['call']), sham)
        frozen = dict(late['call'], **{'outer-1c': early['call']['outer-1c']})
        with self.assertRaisesRegex(ValueError, 'return did not shift'):
            delay.controls(early, dict(late, call=frozen), sham)

    def test_guest_requires_complete_ordered_end_markers(self):
        build = 'C1.70'
        digest = delay.MASTERS[build]
        config = dict(build=build, master=digest, pin=delay.PIN, arm='late',
                      schedule='preview', observer='state', medium='record', case='record',
                      settings=list(map(list, delay.request(1, 10, 'off'))),
                      lane='170', quit_resets=False)
        cases = ['Case: C1.70 defaults', 'Case: C1.70 record']
        markers = ['  VTIME-AT 34', '  VTIME-END']
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'capture'
            replay = path / 'replay'
            replay.mkdir(parents=True)
            serialized = json.dumps(config)
            (replay / 'fixture.json').write_text(serialized)
            (replay / 'lane-delay-inputs.json').write_text(serialized)
            for lines in (
                cases + markers[:1] + [serialized],
                cases + markers[::-1] + [serialized],
                cases + markers + [markers[0], serialized],
                cases + markers + ['  VTIME-ERROR', serialized],
                cases[:1] + markers + [serialized],
                cases + markers,
            ):
                path.with_suffix('.log').write_text('\n'.join(lines))
                with self.subTest(lines=lines[:-1]), patch.object(delay, 'checksum', return_value=digest):
                    with self.assertRaisesRegex(ValueError, 'mixed or incomplete guest|Expecting value'):
                        delay.guest(path, Path(temp) / 'unused-master')


class OutputCompletion(unittest.TestCase):
    def records(self, build):
        caller, callback, lr, ret = delay.CALLBACK[build]
        sp = 0x9000
        out, helper, svc = sp-0xa8, sp-0xe0, sp-0xb8
        obj = out+0x3c
        event = (0xc18107dc, 64)
        rows = []

        def emit(tag, frame, *args, lr=0):
            t = 10 if tag not in ('route-signal', 'wait-done', 'complete-ret', 'apply-output-ret') else 100
            rows.append(delay.Witness(tag, (*args, *([0]*(6-len(args))), frame, lr), t, t+1))

        for name, result in (('check', 1), ('ready', 3)):
            emit(name, sp)
            emit(name+'-ret', sp, result)
        emit('direct-rebuild', sp)
        for name, result in (('rebuild-lock', 0), ('resource', 12), ('rebuild-mode', 1),
                             ('register-config', 0), ('submit-4', 0), ('unlock', 0)):
            emit(name, helper)
            emit(name+'-ret', helper, result)
        emit('direct-rebuild-ret', sp, 1)
        for name, result in (('mask-b', 1), ('post-ready', 3)):
            emit(name, sp)
            emit(name+'-ret', sp, result)
        emit('apply-output', sp, 2, 0)
        emit('mask-clear', out, *event)
        emit('mask-clear-ret', out)
        emit('send-b', out, obj)
        emit('send-b-ret', out)
        emit('complete', out, *event, out)
        emit('wait-api', svc, 0x100015e, 64, 0, out, lr=caller)
        emit('route-signal', 0x7600, *event, callback, 0, obj, lr=lr)
        emit('wait-done', svc, lr=ret)
        emit('complete-ret', out, 1)
        emit('apply-output-ret', sp, 1)
        return rows

    def test_completion_requires_each_call_and_the_same_message(self):
        for build in delay.CALLBACK:
            rows = self.records(build)
            check = lambda trace: delay.completion(trace, build, 0x9000)
            self.assertEqual(check(rows)['elapsed_ns'], (89, 91))
            for i, row in enumerate(rows):
                with self.subTest(dropped=row.tag), self.assertRaises(ValueError):
                    check(rows[:i]+rows[i+1:])
            idx = next(i for i, r in enumerate(rows) if r.tag == 'route-signal')
            sig = rows[idx]
            with self.assertRaises(ValueError):
                check(rows[:idx]+[sig._replace(low=50, high=51)]+rows[idx+1:])
            wrong = rows[idx-1].args
            with self.assertRaises(ValueError):
                check(rows[:idx-1]+[rows[idx-1]._replace(args=(wrong[0]+1, *wrong[1:]))]+rows[idx:])
            with self.assertRaises(ValueError):
                check(rows[:idx]+[sig._replace(args=(*sig.args[:6], wrong[6], sig.args[7]))]+rows[idx+1:])
            for field in (0, 1, 2, 4, 7):
                fields = list(sig.args)
                fields[field] ^= 1
                with self.subTest(signal_field=field), self.assertRaises(ValueError):
                    check(rows[:idx]+[sig._replace(args=tuple(fields))]+rows[idx+1:])
            with self.assertRaises(ValueError):
                check(rows[:idx]+rows[idx-1:])  # duplicate submission/wait
            with self.assertRaises(ValueError):
                check(rows[:idx-1]+[sig, rows[idx-1]]+rows[idx+1:])
