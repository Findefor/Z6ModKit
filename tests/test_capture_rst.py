import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

from scripts import read_capture_rst as rst


ANALYZER = Path(os.environ.get('XIOI_RST_ANALYZER', rst.DEFAULT_ANALYZER))
SCRIPT = Path(rst.__file__)
ROW_BYTES = 260
WORD_MASK = 0xFFFFFFFF
ADDRESS = 0x01230000


def words(*values):
    return struct.pack(f'<{len(values)}I', *values)


def attempt(notification, *, result=0, stages=1, index_before=1, index_after=1,
            source_hash=0xABCDEF21, copy_hash=0xABCDEF21, slot=0, states=0,
            write_ticks=0):
    # Capturing a sample and observing a DMA return are independent signals.
    base = words(notification, 0xFFFFFFC0, 0, 0x1000, ADDRESS, ADDRESS, 0xFFFFFFE0,
                 ADDRESS, source_hash, copy_hash, 0x20, notification, ADDRESS, result, 1, 1)
    start = (0, 0, 0, 0, 0, index_before, ADDRESS, 0, index_before)
    end = (0, 0, 0, 0, 0, index_after, ADDRESS, 0, index_after)
    frontend = words(*start, *end, *([0] * 14))
    pipeline = words(stages, slot, 0x100, 0x200, 0, 0x300, 0x300 + write_ticks,
                     0, 0xFFFFFFF0, 1024, states, 0, 0, write_ticks, 0, 0)
    return base + frontend + pipeline + words(4)


def fixture(*, version=7, benchmark=True):
    origin = 0xFFFFFFFE
    rows = (
        attempt(0xFFFFFFFF, stages=15, write_ticks=131 * 48_000),
        attempt(0, result=0x3307, index_after=2),
        attempt(1, result=0x3307, copy_hash=0xDEADBEEF),
        attempt(2, result=0x55),
        attempt(3, result=0x3309, stages=16, slot=3, states=4 << 12),
    )
    header = bytearray(ROW_BYTES)
    header[:76] = words(0x31545352, version, ROW_BYTES, len(rows), 7, 48_000_000, origin,
                        1, 1, 1, 4, 0, 12, 0, 0, 3, 4, 0, 0)
    header[236:260] = words(0x314D4350, 10, 480, 1, 2, 1)
    data = bytes(header) + b''.join(rows)
    if benchmark:
        magic = 0x4E454257
        data += words(magic, 1, 16, 2, 0, 12, 32 << 20, 2 << 20, 256 << 10,
                      1, 2, 3, 0, 0, 0, magic ^ WORD_MASK)
        for index, chunk in enumerate((256 << 10, 2 << 20)):
            data += words(index, chunk, 256 << 10, 32 << 20, 42, 2, 3, 0, 32 << 20,
                          ord('A'), 5, 6, 9, 10, index, 100)
    return data


class RstPinTests(unittest.TestCase):
    def test_refuses_missing_or_modified_analyzer(self):
        with tempfile.TemporaryDirectory() as temporary:
            candidate = Path(temporary) / 'analyze_zrv_source.py'
            with self.assertRaisesRegex(ValueError, 'pinned xioi analyzer missing'):
                rst.load_reader(candidate)
            sentinel = candidate.parent / 'unsafe-source-ran'
            candidate.write_text(f'open({str(sentinel)!r}, "w").close()\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                rst.load_reader(candidate)
            self.assertFalse(sentinel.exists())


@unittest.skipUnless(ANALYZER.is_file(), 'optional pinned xioi analyzer is not present')
class RstPinnedReplayTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.trace = Path(temporary.name) / 'synthetic.RST'

    def cli(self):
        return subprocess.run([sys.executable, str(SCRIPT), str(self.trace), '--analyzer',
                               str(ANALYZER)], capture_output=True, text=True)

    def test_replays_baseline_crossed_index_mismatch_dma_error_and_busy_slot(self):
        self.trace.write_bytes(fixture())
        result = self.cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['analyzer_commit'], rst.UPSTREAM_COMMIT)
        self.assertEqual(report['trace']['attempts_over_capacity'], 7)
        self.assertEqual(report['trace']['audio']['pcm_sample_frames'], 480)
        self.assertTrue(report['trace']['benchmark_trailer_present'])
        self.assertEqual(report['trace']['write_benchmark']['cases'][1]['chunk_bytes'], 2 << 20)
        self.assertEqual(report['blocked_by_selected_slot'], {'writing': 1})
        self.assertEqual(report['successful_writes_by_slot'], {'0': 1})
        self.assertEqual(report['maximum_write_us'], 131_000)
        baseline, crossed, mismatch, dma_error, busy = report['rows']
        self.assertEqual([row['notification'] for row in report['rows']], [0xFFFFFFFF, 0, 1, 2, 3])
        self.assertEqual([row['trace_row_key'] for row in report['rows']], [1, 2, 3, 4, 5])
        self.assertEqual(baseline['dma_call_us'], 1.0)
        self.assertEqual(baseline['write_us'], 131_000)
        self.assertFalse(baseline['frontend_index_changed_at_dma_return'])
        self.assertTrue(baseline['source_sample_matches_copy'])
        self.assertTrue(crossed['frontend_index_changed_at_dma_return'])
        self.assertTrue(crossed['source_sample_matches_copy'])
        self.assertEqual(crossed['capture_result'], 0x3307)
        self.assertFalse(mismatch['source_sample_matches_copy'])
        self.assertEqual(mismatch['copy_sample'], 'deadbeef')
        self.assertTrue(dma_error['dma_return_observed'])
        self.assertEqual(dma_error['capture_result'], 0x55)
        self.assertIsNone(dma_error['source_sample_matches_copy'])
        self.assertFalse(busy['dma_return_observed'])
        self.assertIsNone(busy['source_sample_matches_copy'])
        self.assertEqual(busy['slot_states'][busy['slot']], 'writing')

        self.assertEqual(busy['slot_notifications'][3], 2)

    def test_v6_and_missing_v7_benchmark(self):
        for version in (6, 7):
            with self.subTest(version=version):
                self.trace.write_bytes(fixture(version=version, benchmark=False))
                report = rst.report_rst(self.trace, ANALYZER)
                self.assertEqual(report['trace']['version'], version)
                self.assertEqual(report['trace']['audio']['pcm_sample_frames'], 480)
                self.assertEqual(report['rows'][-1]['slot_notifications'][3], 2)
                self.assertNotIn('write_benchmark', report['trace'])
                if version == 7:
                    self.assertFalse(report['trace']['benchmark_trailer_present'])

    def test_rejects_truncation_of_header_row_and_trailer(self):
        cases = ((b'RST1', 'Truncated RST header'),
                 (fixture(benchmark=False)[:-1], 'Invalid RST header or length'),
                 (fixture()[:-1], 'Invalid RST trailer length'))
        for data, message in cases:
            with self.subTest(message=message):
                self.trace.write_bytes(data)
                result = self.cli()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertNotIn('Traceback', result.stderr)
