"""Independent checks for the firmware-free safety fixture."""

from dataclasses import replace
import unittest

from scripts.check_safety_model import MemoryMedia, PRIOR, Session, fixture, run_case, scenarios


class SafetyModelTests(unittest.TestCase):
    def test_scenario_expectations(self):
        for case in scenarios():
            with self.subTest(case=case.name):
                report = run_case(case)
                self.assertEqual(report['status'], 'PASS', report)

    def test_reference_discriminates_wrong_final_state(self):
        positive = scenarios()[0]
        changed = replace(positive, final=('idle', b'', PRIOR, None))
        self.assertEqual(run_case(changed)['status'], 'FAIL')

    def test_interruption_does_not_finalize_old_or_partial_bytes(self):
        media = MemoryMedia()
        model = Session(media)
        self.assertEqual(model.start(fixture()), 'EXPERIMENT')
        self.assertEqual(model.request(), 'REQUESTED')
        self.assertEqual(model.reply((1, 1), b'\x06'), 'STAGED')
        self.assertEqual(model.request('peer'), 'REQUESTED')

        self.assertEqual(model.interrupt(), 'INTERRUPTED')
        self.assertEqual(model.stop(), 'ORDER')
        self.assertEqual((media.committed, bytes(media.staged)), (PRIOR, b'\x0c'))

        self.assertEqual(model.reinitialize(), 'READY')
        self.assertEqual((media.committed, media.staged), (PRIOR, b''))
        self.assertEqual(model.start(), 'STOCK')
        self.assertEqual(model.request('peer'), 'REQUESTED')
        self.assertEqual(model.reply((1, 2), b'old'), 'STALE_REPLY')
        self.assertEqual(model.reply((2, 1), b'new'), 'STAGED')
        self.assertEqual(model.stop(), 'COMMITTED')
        self.assertEqual((media.committed, media.staged), (b'new', b''))

    def test_lost_epoch_counterexample(self):
        cases = {case.name: case for case in scenarios()}
        warm = run_case(cases['reinitialize_after_ipc_stale_reply'])
        reset = run_case(cases['lost_epoch_retained_peer'])
        self.assertEqual((warm['stale_rejection'], reset['stale_rejection']), ('PASS', 'FAIL'))
        self.assertEqual(warm['after']['committed_hex'], '0a')
        self.assertEqual(reset['after']['committed_hex'], '04')
        for result, epoch in ((warm, 2), (reset, 1)):
            late, = [step for step in result['steps'] if step['action'] == 'late_reply']
            self.assertEqual(late['before']['pending'], [epoch, 1])

    def test_deadline_and_request_sequence(self):
        media = MemoryMedia()
        model = Session(media)
        self.assertEqual(model.start(), 'STOCK')
        self.assertEqual(model.request('peer'), 'REQUESTED')
        self.assertEqual(model.advance(4), 'TICK')
        self.assertEqual(model.reply((1, 1), b'a'), 'STAGED')
        self.assertEqual(model.request('peer'), 'REQUESTED')
        before = model.snapshot()
        self.assertEqual(model.reply((1, 1), b'b'), 'STALE_REPLY')
        self.assertEqual(model.snapshot(), before)
        self.assertEqual(model.advance(5), 'IPC_TIMEOUT')
        self.assertEqual(model.reply((1, 2), b'c'), 'STALE_REPLY')
        self.assertEqual((media.committed, media.staged), (PRIOR, b''))

    def test_failed_publication_is_not_a_valid_commit(self):
        media = MemoryMedia()
        model = Session(media)
        self.assertEqual(model.start(), 'STOCK')
        self.assertEqual(model.request(), 'REQUESTED')
        self.assertEqual(model.reply((1, 1), b'ok'), 'STAGED')
        media.write_fault = True
        self.assertEqual(model.stop(), 'WRITE_ERROR')
        self.assertEqual((media.committed, media.staged), (PRIOR, b''))

        self.assertEqual(model.reinitialize(), 'READY')
        self.assertTrue(media.write_fault)  # Reset is not a storage repair.
        self.assertEqual(model.start(), 'STOCK')
        self.assertEqual(model.request(), 'REQUESTED')
        self.assertEqual(model.reply((2, 1), b'ok'), 'WRITE_ERROR')
        self.assertEqual((media.committed, media.staged), (PRIOR, b''))
