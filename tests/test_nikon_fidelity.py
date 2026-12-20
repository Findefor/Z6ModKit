"""Small public counterexamples; no private traces or images."""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nikon_fidelity import (STEADY, bind_scope, binding, compare, developer_coverage, digest,
                                  join_developer, mark, publication, source_status)


class FidelityTest(unittest.TestCase):
    def test_polarity_is_not_a_brightness_threshold(self):
        for white, black in [(68, 3), (248, 14)]:
            for n in range(1, 255):
                self.assertEqual(mark([white if n >> i & 1 else black for i in range(8)], False), n)
                self.assertEqual(mark([black if n >> i & 1 else white for i in range(8)], True), n)
        for bad in ([0]*8, [50, 80]*4, [30, 60, 90, 90]*2, [10, 250]):
            self.assertIsNone(mark(bad, False))

    def test_same_payload_is_not_enough(self):
        pair = ['81000000', '82000000']
        w = dict(time=10, pair=pair, planes=['a', 'b'])
        self.assertIs(binding([w], pair, w['planes'], 11), w)
        for changes in (dict(pair=['81000040', '83000000']), dict(planes=['a', 'd']), dict(time=11)):
            with self.assertRaises(ValueError):
                binding([w, dict(w, **changes)], pair, w['planes'], 11)

    def test_scope_and_marker_independently_required(self):
        bus = dict(base='aa', time=4, bytes=[STEADY]+[0]*6+[164696, 0])
        job = dict(raw=7, stores=[dict(y='aa', time=3, rows=[1130, 565])])
        self.assertEqual(source_status(job, bus, 7), 'matched_scope')
        self.assertEqual(source_status(job, bus, 8), 'ambiguous_marker')
        self.assertEqual(source_status(job, dict(bus, time=2), 7), 'no_same_develop_store')
        for index in range(9):
            edited = deepcopy(bus)
            edited['bytes'][index] += 1
            self.assertEqual(source_status(job, edited, 7), 'partial_or_different_reader')

    def test_movie_binding_excludes_unpublished_slices(self):
        packet = lambda n: struct.pack('>I', len(n))+n
        stream = b''
        slices, samples = [], []
        for i, nal in enumerate((b'\x65a', b'\x01b', b'\x01c')):
            encoded = packet(b'\x09\xf0') + packet(nal)
            slices.append((i+15, digest(nal)))
            samples.append(dict(index=i+1, pts=1001*i, pos=len(stream), size=len(encoded),
                                presented=i != 0, kind='P_SKIP' if i else 'I_PCM', reference_idr=1,
                                planes={'y': {'sha256': 'x'}}, nv12_chroma_sha256='y'))
            stream += encoded
        reads = {0: dict(generation=7, planes=['x', 'y'])}
        timeline = publication(samples[:2], stream, reads, slices)
        self.assertEqual([(s['source_read'], s['generation']) for s in timeline], [(1, 7), (1, 7)])
        for k, v in [('kind', 'I_PCM'), ('index', 1), ('reference_idr', 2)]:
            with self.assertRaises(ValueError):
                publication([samples[0], dict(samples[1], **{k: v})], stream, reads, slices)
        with self.assertRaisesRegex(ValueError, 'NAL differs'):
            publication(samples, stream[:-1]+b'd', reads, slices)

    def test_pairs_never_fill_missing_witnesses(self):
        a = dict(binary='elf', initial={'card':'x'}, build='C1.70', observer='plain', inverse=False,
                 movie=dict(sha256='a'), summary=dict(unpublished=3),
                 timeline=[dict(sample=1, kind='I_PCM', generation=85)],
                 reads={0: dict(writer=0, generation=85, planes=['y']), 15: dict(generation=100)},
                 writes=[dict(marker=85, taps=[250, 10]*4)])
        b = deepcopy(a)
        b['inverse'] = True
        b['reads'][15]['generation'] = None
        b['reads'][0]['planes'][0] = 'z'
        with self.assertRaisesRegex(ValueError, 'inversion'):
            compare(a, b)
        b['writes'][0]['taps'].reverse()
        self.assertEqual(compare(a, b)['checked_inverse'], 1)
        for wrong in [dict(binary='other'), dict(initial={}), dict(build='C1.62'), dict(observer='state')]:
            with self.assertRaises(ValueError):
                compare(a, dict(b, **wrong))
        missing = dict(a, observer='state', movie=None)
        self.assertIsNone(compare(a, missing)['same_generation_sequence'])

    def state_arm(self, inverse=False, generations=(11, 26, 4, 48)):
        arm = dict(binary='elf', initial={'card': 'x'}, build='C1.70', observer='state', inverse=inverse,
                   host='PASS', movie=dict(sha256=str(inverse), coded=60), summary=dict(unpublished=3),
                   log_sha256='log'+str(inverse), timeline=[], jobs={}, reads={}, writes=[])
        replay = dict(status='PASS', log_sha256=arm['log_sha256'], fixtures=[])
        for i, g in enumerate(generations):
            taps = [250 if bool(g >> j & 1) != inverse else 10 for j in range(8)]
            dev = g+3
            planes = [str((g, inverse)), 'chroma']
            arm['jobs'][dev] = dict(raw=g, time=i, registers='r', hashes=['f','y','c'])
            arm['writes'].append(dict(develop=dev, marker=g, taps=taps, planes=planes, status='matched_scope'))
            arm['reads'][15*i] = dict(writer=i, generation=g, planes=planes)
            arm['timeline'].extend(dict(kind='P_SKIP' if n else 'I_PCM', generation=g, sample=15*i+n+1)
                                   for n in range(15))
            replay['fixtures'].append(dict(generation=g, develop_generation=dev, time_ns=i,
                                           registers_sha256='r', raw_sha256='f', y_sha256='y', c_sha256='c',
                                           negative_y_bytes=100, next_raw_swap=dict(matches=False)))
        return arm, replay

    def test_strict_state_requires_four_inversions_and_two_complete_replays(self):
        a, ra = self.state_arm()
        b, rb = self.state_arm(True)
        a['developer'] = join_developer(a, ra)
        with self.assertRaises(ValueError):
            compare(a, b, strict_state=True)
        b['developer'] = join_developer(b, rb)
        self.assertEqual(compare(a, b, strict_state=True)['checked_inverse'], 4)
        changed = deepcopy(b)
        changed['developer'][1]['develop'] = 999
        with self.assertRaisesRegex(ValueError, 'different W1 developer'):
            compare(a, changed, strict_state=True)
        b['developer'][1]['published_idrs'] = []
        with self.assertRaises(ValueError):
            compare(a, b, strict_state=True)
        for wrong in (dict(movie=None), dict(timeline=b['timeline'][:-1])):
            with self.assertRaises(ValueError):
                compare(a, dict(b, **wrong))
        with self.assertRaisesRegex(ValueError, 'polarity match'):
            compare(a, self.state_arm(True, (11, 26, 5, 48))[0])
        for idx in (0, 15, 30, 45):
            arm = deepcopy(b)
            arm['timeline'][idx]['generation'] = None
            with self.assertRaises(ValueError):
                compare(a, arm)
            with self.assertRaises(ValueError):
                join_developer(arm, rb)
            arm = deepcopy(b)
            arm['reads'][idx]['writer'] = None
            with self.assertRaises(ValueError):
                compare(a, arm)

    def test_unmatched_and_duplicate_replays_are_not_four_witnesses(self):
        arm, replay = self.state_arm()
        rows = replay['fixtures']
        for fixtures in ([], rows[:-1], rows[:3]+[rows[0]], rows+[rows[-1]]):
            with self.assertRaises(ValueError):
                join_developer(arm, dict(replay, fixtures=fixtures))
        # A different valid guest job is not evidence for the missing fourth IDR.
        arm['jobs'][59] = dict(arm['jobs'][51], raw=56)
        shifted = dict(replay, fixtures=rows[:3]+[dict(rows[3], develop_generation=59, generation=56)])
        with self.assertRaises(ValueError):
            join_developer(arm, shifted)
        arm['observer'] = 'fields'
        joined = join_developer(arm, shifted)
        self.assertEqual(developer_coverage(arm, joined),
                         dict(confirmed=[1, 16, 31], missing=[46], complete=False))
        other, _ = self.state_arm(True)
        other['observer'] = 'fields'
        arm['timeline'][30]['generation'] = other['timeline'][30]['generation'] = None
        self.assertFalse(compare(arm, other)['complete_inverse'])
        with self.assertRaises(ValueError):
            compare(arm, other, strict_state=True)

    def test_guest_vs_scratch_census(self):
        bus = dict(develop=7, bytes=[STEADY]+[0]*6+[164696, 0])
        writes = [dict(develop=7, bus=bus)]
        census = 'VS 7 0 5343106 0 0 0 0 5442816 0 0 32 163864 800 0 3110400'
        r = bind_scope([census], writes)[7]
        self.assertEqual((r['inside']['pixels'], r['outside']['pixels']), (STEADY, 0))
        self.assertEqual(r['scratch_w1'], 1920*1620)
        self.assertIsNone(bind_scope([], writes))
        for bad in ([census, census], [census.replace('VS 7', 'VS 9')], [census.replace('800 ', '799 ')],
                    [census.replace('0 5442816', '1 5442815')]):
            with self.assertRaises(ValueError):
                bind_scope(bad, writes)

    def test_blank_control_does_not_invent_a_writer(self):
        pair = ['9107e000', '9127de00']
        zero = [digest(bytes(1920*h)) for h in (1080, 540)]
        with self.assertRaisesRegex(ValueError, 'no measured writer'):
            binding([], pair, zero, 2)
        self.assertIsNone(binding([], pair, zero, 2, blank_control=True))
        with self.assertRaisesRegex(ValueError, 'nonblank'):
            binding([], pair, [zero[0], 'other'], 2, blank_control=True)
        conflict = dict(time=1, planes=['a', 'b'], pair=pair)
        with self.assertRaisesRegex(ValueError, 'overwrite'):
            binding([conflict], pair, zero, 2, blank_control=True)

    def test_color_replay_cannot_borrow_a_frame(self):
        result = dict(log_sha256='a', jobs={7: dict(raw=4, time=23, registers='r', hashes=['f','y','c'])},
                      writes=[dict(develop=7)], reads={0: dict(writer=0)},
                      timeline=[dict(kind='I_PCM', generation=4, sample=1),
                                dict(kind='P_SKIP', generation=4, sample=2),
                                dict(kind='I_PCM', generation=None, sample=16)])
        witness = dict(generation=4, develop_generation=7, time_ns=23,
                       registers_sha256='r', raw_sha256='f', y_sha256='y', c_sha256='c',
                       negative_y_bytes=100, next_raw_swap=dict(matches=False))
        replay = dict(status='PASS', log_sha256='a', fixtures=[witness])
        self.assertEqual(join_developer(result, replay)[0]['published_idrs'], [1])
        for bad in (dict(log_sha256='b'), dict(fixtures=[dict(witness, generation=5)]),
                    dict(fixtures=[dict(witness, c_sha256='bad')]),
                    dict(fixtures=[dict(witness, next_raw_swap=dict(matches=True))])):
            with self.assertRaises(ValueError):
                join_developer(result, dict(replay, **bad))
