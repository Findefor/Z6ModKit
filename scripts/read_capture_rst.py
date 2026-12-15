#!/usr/bin/env python3
"""Read an xioi RST trace with the exact, optional upstream analyzer."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct


UPSTREAM_COMMIT = '1b161125ebc66ec5cbcb8794e89c3878051abc1c'
ANALYZER_SHA256 = '45270278344d454eeffad884f4ef902de35bfd9114f558cb5df56c6a80e5eee3'
DEFAULT_ANALYZER = (Path(__file__).resolve().parents[1] /
                    'work/vendor/integration-20261204/xioi/tools/analyze_zrv_source.py')
ZRV_IMPORT = b'from zrv_to_dng import PAGE_BYTES, Z62_TARGET, ZRV_MAGIC, stream_frames'


def load_reader(path):
    """Use xioi/z6iifw_patch tools/analyze_zrv_source.py:read_trace, without its ZRV dependency."""
    try:
        source = path.read_bytes()
    except FileNotFoundError as error:
        raise ValueError(f'pinned xioi analyzer missing: {path}; use --analyzer with commit '
                         f'{UPSTREAM_COMMIT}') from error
    if hashlib.sha256(source).hexdigest() != ANALYZER_SHA256:
        raise ValueError(f'xioi analyzer SHA-256 mismatch; expected {ANALYZER_SHA256}')
    # Apply only these exact source edits to the verified pin. Both v6 and v7
    # writers use the same 260-byte row with a fourth ordinal and optional PCM
    # header. v7 appends a separately framed WBEN trailer after the rows.
    edits = (
        (ZRV_IMPORT, b'# ZRV-only import omitted'),
        (b'if version == 6:', b'if version in (6, 7):'),
        (b'if version == 6 and struct.unpack_from', b'if version in (6, 7) and struct.unpack_from'),
    )
    for before, after in edits:
        if source.count(before) != 1:
            raise ValueError('pinned RST source differs from the compatibility edits')
        source = source.replace(before, after)
    namespace = {'__name__': '_pinned_xioi_rst'}
    exec(compile(source, str(path), 'exec'), namespace)
    return namespace['read_trace']


def report_rst(trace_path, analyzer_path=DEFAULT_ANALYZER):
    summary, trace_rows = load_reader(analyzer_path)(trace_path)
    if summary['version'] == 7:
        summary['benchmark_trailer_present'] = 'write_benchmark' in summary
    rows = []
    blocked_states = Counter()
    successful_writes = Counter()
    write_times = []
    for key, row in trace_rows.items():
        start = row.get('frontend_start')
        end = row.get('frontend_end')
        index_changed = None
        if start and end and start['index_stable'] and end['index_stable']:
            index_changed = start['index'] != end['index']
        sample_matches = None
        if row['source_sample'] is not None and row['copy_sample'] is not None:
            sample_matches = row['source_sample'] == row['copy_sample']
        if row.get('blocked'):
            blocked_states[row['slot_states'][row['slot']]] += 1
        if row.get('write_result') == 0:
            successful_writes[row['slot']] += 1
        if row.get('write_us') is not None:
            write_times.append(row['write_us'])
        rows.append(dict(trace_row_key=key, frontend_index_changed_at_dma_return=index_changed,
                         dma_return_observed=(row['capture_to_dma_return_us'] is not None
                                              if summary['version'] >= 3 else None),
                         source_sample_matches_copy=sample_matches, **row))
    return dict(analyzer_commit=UPSTREAM_COMMIT, analyzer_sha256=ANALYZER_SHA256,
                trace=summary, rows=rows, blocked_by_selected_slot=dict(blocked_states),
                successful_writes_by_slot=dict(sorted(successful_writes.items())),
                maximum_write_us=max(write_times, default=None))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path, help='local RST1 trace')
    parser.add_argument('--analyzer', type=Path, default=DEFAULT_ANALYZER,
                        help='path to the pinned upstream analyze_zrv_source.py')
    args = parser.parse_args(argv)
    try:
        report = report_rst(args.trace, args.analyzer)
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
