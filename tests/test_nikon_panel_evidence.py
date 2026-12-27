import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_panel_evidence as panel


class PanelEvidence(unittest.TestCase):
    def test_same_prefix_different_boot(self):
        log = panel.BOOTS['162R'] + '0' * 52
        mov = '1' * 64
        fixture = dict(build='C1.62', master=panel.MASTER['162'], binary=panel.OBSERVER,
                       final={'DSC_0001.MOV': mov})
        frame = dict(case='R', build=fixture['build'], master=fixture['master'],
                     observer=fixture['binary'], log=log, media=dict(sha256=mov))
        dispatch = dict(run='162R', log=log, binary=panel.OBSERVER, master=fixture['master'])
        panel.bind('162R', frame, fixture, log, mov, dispatch)
        dispatch['log'] = log[:-1] + '1'
        with self.assertRaisesRegex(ValueError, 'cross-boot'):
            panel.bind('162R', frame, fixture, log, mov, dispatch)

    def test_same_slot_does_not_extend_registration(self):
        first = dict(slot='0x10', init=1, publish=2, release=5)
        frame = dict(case='B', producer=first, start=3, stop=4)
        display = dict(job=first.copy(), start=3, handler=3.5, stop=4, idle=6, fall=7, restart=8,
                       replacement=dict(slot='0x10', init=8, publish=9, release=12),
                       lane=dict(disable=[10, 11]))
        panel.check_job(frame, display, dict(report=3.5, write=7))
        frame['producer']['release'] = 12
        with self.assertRaisesRegex(ValueError, 'job epoch'):
            panel.check_job(frame, display, dict(report=3.5, write=7))

    def test_missing_chroma(self):
        source = dict(index=15, load=9, pair=['a', 'b'], verified=True, raw=3, develop=6, w1_ns=8)
        lease = dict(packet=18, index=15, load=9, pair=['a', 'b'], planes=['a' * 64, 'b' * 64],
                     consumed=dict(fe=3, dev=6, ns=8), last_take=dict(wrote=True, ns=8, y=10))
        panel.check_lease(lease, source, 18)
        lease['planes'].pop()
        with self.assertRaisesRegex(ValueError, 'Y/C'):
            panel.check_lease(lease, source, 18)

    def setUp(self):
        self.frame = dict(case='H', host='PASS', guest='PASS', start=1, stop=4, close=5,
                          media=dict(coded=30, presented=29), skips=28, visible_verified=2,
                          worker=dict(file_entries=30, staged=30, ring16=[2, 3]),
                          sources=[dict(index=0, raw=228, digest='a', verified=True,
                                        shown=14, idr_presented=False),
                                   dict(index=15, raw=251, digest='b', verified=True,
                                        shown=15, idr_presented=True)],
                          continuity=dict(status='FAIL', first_nonadvancing_sample=3,
                                          presentations=29, generations=2, verified_presentations=29))
        self.assertEqual(panel.check_publication(self.frame), 2)

    def test_ring_without_staging(self):
        self.frame['worker']['staged'] = 15
        with self.assertRaisesRegex(ValueError, 'file or source'):
            panel.check_publication(self.frame)

    def test_hidden_second_source(self):
        self.frame['sources'][1].update(shown=0, idr_presented=False)
        with self.assertRaisesRegex(ValueError, 'hidden source'):
            panel.check_publication(self.frame)

    def test_repeats_are_not_fresh(self):
        self.frame['continuity']['status'] = 'PASS'
        with self.assertRaisesRegex(ValueError, 'repetition'):
            panel.check_publication(self.frame)
