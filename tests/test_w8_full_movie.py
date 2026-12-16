"""Public contract and counterexamples; no external model or media required."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_w8_full_movie as check


def sample(case='record', build='C1.70'):
    return next(r for r in json.loads(check.TRACE.read_text())
                if (r['case'], r['build']) == (case, build))


class FullMovie(unittest.TestCase):
    def test_reference(self):
        check.check_reference()

    def test_missing_stages(self):
        for build in check.MASTERS:
            for tag in ('outer', 'expand', 'append', 'batch', 'key4', 'rule', 'snapshot',
                        'kind', 'reply', 'space', 'slot', 'gate', 'request', 'admit',
                        'start', 'enqueue', 'stop', 'fs_close', 'switch', 'moov', 'join', 'joined'):
                with self.subTest(build=build, tag=tag), self.assertRaises(AssertionError):
                    r = sample(build=build)
                    r['events'] = [e for e in r['events'] if e[0] != tag]
                    check.validate(r)

    def test_wrong_live_fields(self):
        for tag, field in [('key4', 3), ('snapshot', 4), ('admit', 2), ('admit', 6),
                           ('admit', 8), ('start', 1), ('start', 2), ('stop', 1),
                           ('guard', 2), ('enqueue', 1), ('joined', 1)]:
            with self.subTest(tag=tag, field=field), self.assertRaises(AssertionError):
                r = sample()
                next(e for e in r['events'] if e[0] == tag)[field] ^= 1
                check.validate(r)

    def test_misplaced_submission_and_drain(self):
        for build in check.MASTERS:
            for tag in ('enqueue', 'guard'):
                with self.subTest(build=build, tag=tag), self.assertRaises(AssertionError):
                    r = sample(build=build)
                    rows = r['events']
                    if tag == 'enqueue':
                        i = rows.index(['enqueue', 1])
                        rows[:] = rows[i-1:i+1]+rows[:i-1]+rows[i+1:]
                    else:
                        rows.append(rows.pop(rows.index(['guard', 3, check.ACTIVE])))
                    check.validate(r)

    def test_first_close_is_not_the_movie(self):
        r = sample()
        rows = r['events']
        r['events'] = rows[:rows.index(['joined', 0])+1]
        self.assertIn(['close', 0], r['events'])
        with self.assertRaises(AssertionError):
            check.validate(r)

    def test_wrong_identity_or_probe_error(self):
        for key, value in [('build', 'C1.62'), ('master', check.MASTERS['C1.62']),
                           ('pin', 'not-pinned'), ('keys', ''), ('files', [])]:
            with self.subTest(key=key), self.assertRaises(AssertionError):
                check.validate(dict(sample(), **{key: value}))
        r = sample()
        r['events'].append(['probe_error', 'gate'])
        with self.assertRaises(AssertionError):
            check.validate(r)

    def test_negatives(self):
        for case, extra in [('absent', ['kind', 1]), ('full', ['space', 0, check.FREE]),
                            ('unformatted', ['slot', 0, 5, check.FREE]),
                            ('lever', ['request', 1, 0]), ('still', ['key4', 1]),
                            ('plain', ['gate', 1, 1, 1])]:
            with self.subTest(case=case), self.assertRaises(AssertionError):
                r = sample(case)
                r['events'].append(extra)
                check.validate(r)

    def test_wrong_decode_summary(self):
        for key, value in [('samples', 50), ('played', 51), ('audio', 0), ('skips', 45),
                           ('ctts', 51), ('edited_out', []), ('last', '0'*64)]:
            with self.subTest(key=key), self.assertRaises(AssertionError):
                r = sample()
                r['clip'][key] = value
                check.validate(r)
