"""Join #99 readback AUs to the existing #41 native callback/staging/submit probes."""

import argparse
import json
from pathlib import Path
import re
import subprocess

from check_nikon_drain import EXPECTED, Write, capture, expected_access_units, fidelity, ledger, require
from check_w8_finalization import LAYOUT
from run_nikon_drain_stage import TAGS
from run_w8_finalization import SITES


def same_recording(archived, observed):
    prior_cfg, prior_movie, prior = archived
    cfg, movie, report = observed
    keys = ('build', 'master', 'pin', 'schedule', 'initial', 'sites', 'lane', 'settings')
    require(all(cfg[k] == prior_cfg[k] for k in keys) and cfg['binary'] == prior_cfg['binary']
            and movie == prior_movie and report['publication'] == prior['publication'] == 'FAIL',
            'native probes changed the pinned input or publication differential')
    keys = ('source_fe', 'source_fe_ns', 'source_w1_ns', 'hold', 'diagnostic_sha256', 'vcl_sha256')
    require(len(prior['frames']) == len(report['frames']) and all(
        all(a[k] == b[k] for k in keys) for a, b in zip(prior['frames'], report['frames'])),
        'native probes changed the source or VCLs')


def device_descriptors(lines):
    """Use actual values from the verified output descriptor writes as identities."""
    grouped = {}
    for line in lines:
        if line.startswith('DR W '):
            w = Write.parse(line)
            if w.kind == 'D':
                packed = int(w.signature[8:], 16)
                grouped.setdefault(w.frame, []).append((packed >> 27, packed & 0x7ffffff, int(w.signature[:8], 16)))
    identities = {tuple(entries): frame for frame, entries in grouped.items()}
    require(len(identities) == len(grouped), 'duplicate output descriptor identity')
    return identities


def native_times(lines, events, build):
    aliases = {'signal': 'result', 'other': 'notice'}
    index = int(build == 'C1.62')
    tags = {str(SITES[tag][index]): tag for tag in TAGS}
    stamps = [(tags[m[3]], int(m[1])) for line in lines
              if (m := re.fullmatch(r'TP (\d+) stop (\d+) (\d+) 0', line)) and m[3] in tags]
    require([tag for tag, _ in stamps] == [aliases.get(row[0], row[0]) for row in events]
            and all(a[1] <= b[1] for a, b in zip(stamps, stamps[1:])),
            'native trace does not match the recorded probe clock/order')
    grouped = {}
    for (_, ns), row in zip(stamps, events):
        grouped.setdefault(row[0], []).append(ns)
    selected = ('result', 'stage', 'tail', 'rounded', 'return', 'notice', 'writer', 'queued', 'request', 'container', 'stored')
    return {tag: [values[0], values[-1]] for tag in selected if (values := grouped.get(tag))}


def staging(events, raw, expected, descriptors, build):
    def seen(tag):
        return [r[1:] for r in events if r[:1] == [tag]]

    require(not seen('probe_error'), 'native observer error')
    report = {}
    cursor = 0
    callback = []
    for records, in seen('result'):
        identity = tuple((kind & 255, size, addr) for kind, size, addr in records)
        require(identity in descriptors, 'native callback has no device descriptor witness')
        i = descriptors[identity]
        au = expected[i].data
        require(raw[cursor:cursor+len(au)] == au, 'guest callback bytes differ from device AU')
        cursor += len(au)
        callback.append(i+1)
    require(cursor == len(raw) and callback == sorted(set(callback)), 'incomplete callback bytes or repeated ordinal')
    require(callback == list(range(1, 64)), 'not all three missing samples reach the native callback')
    report['callback'] = callback
    base, resume = LAYOUT[build]
    copies = seen('stage')
    require(copies == [[base+i % 15*196, 196, r] for i, (r,) in enumerate(seen('result'))],
            'different destination or payload of staged copy')
    copied = []
    for _, size, records in copies:
        identity = tuple((kind & 255, n, addr) for kind, n, addr in records)
        require(size == 196 and identity in descriptors, 'wrong staging copy')
        number = descriptors[identity]+1
        require(number in callback, 'stage copy has no callback witness')
        copied.append(number)
    require(copied == callback and seen('threshold') == [[i % 15+1, 15, i % 15+1] for i in range(63)],
            'stage copy, threshold register or resident count changed')
    require(seen('tail') == [[3, 3, resume]] and seen('rounded') == [[3]] and seen('return') == [[0]]
            and [r for r in seen('signal') if r[0] in (7, 8)] == [[7, 3], [8, 3]], 'wrong native drain decision')
    report['copied'] = copied
    order = [r[0] for r in events if r[0] in ('result', 'stage', 'threshold')]
    require(order == [tag for i in callback for tag in
                      (('result', 'stage', 'threshold') if i in copied else ('result',))],
            'unjoined callback, copy and threshold order')
    report['thresholds'] = seen('threshold')
    report['signals'] = seen('signal')
    for tag in ('tail', 'rounded', 'return'):
        report[tag] = seen(tag)
    notice, writers, submits = (seen(tag) for tag in ('notice', 'writer', 'request'))
    report['notice_groups'] = [len(members) for _, members in notice]
    report['writer_groups'] = [len(members) for _, members in writers]
    report['file_groups'] = [len(members) for members, in submits]
    report['published'] = verify_delivery(events, expected, descriptors, copied, notice, writers, submits)
    report['container_count'] = len(seen('container'))
    report['container_success'] = sum(r == [0] for r in seen('stored'))
    require(not seen('stored') or report['container_count'] == len(seen('stored')), 'missing container return')
    return report


def verify_delivery(events, expected, descriptors, copied, notice, writers, submits):
    require([len(members) for _, members in notice] == [15, 15, 15, 15, 3]
            and len(writers) == 5 and [len(table) for table, in submits] == [15]*4,
            'wrong native writer/FS group counts')
    frame_spans = {frame+1: [records[0][2], len(expected[frame].data), 0, 0]
                   for records, frame in descriptors.items()}
    cursor = 0
    for (header, members), (writer, sent) in zip(notice, writers):
        start, cursor = cursor, cursor+len(members)
        require(header[0] == 1 and writer == [0, header[1]] and header[1] > sum(row[1] for row in members)
                and members == sent == [frame_spans[i] for i in copied[start:cursor]],
                'mismatched output notice/writer spans')
    published = []
    tables = []
    for (table,) in submits:
        start = len(published)
        indexes = copied[start:start+len(table)]
        for number, entry in zip(indexes, table):
            au, span = expected[number-1], frame_spans[number]
            packed = au.nal_sizes[0]+au.nal_sizes[-1]
            expected_entry = [span[0]+span[1]-packed, packed, int((number-1) % 15 == 0)]
            require(entry[:3] == expected_entry and entry[-2:] == [0, 0], 'FS sample differs from expected AU')
        published.extend(indexes)
        tables.extend(table)
    require([r[1] for r in events if r[0] == 'container'] == tables, 'different container submission sequence')
    for tag, outcome, count in (('accepted', 1, 5), ('queued', 1, 5), ('file', 0, 4), ('stored', 0, 60)):
        require([r[1] for r in events if r[0] == tag] == [outcome]*count, 'failed native delivery or return')
    require([r[0] for r in events if r[0] in ('container', 'stored')] == ['container', 'stored']*60,
            'container and return sequence differ')

    def indexes(tag):
        return [i for i, row in enumerate(events) if row[0] == tag]

    names = ('notice', 'accepted', 'writer', 'queued', 'request', 'file', 'container', 'stored')
    location = {tag: indexes(tag) for tag in names}
    for i in range(5):
        chain = [location[tag][i] for tag in names[:4]]
        if i < 4:
            chain += [location['request'][i], location['file'][i],
                      location['container'][15*i], location['stored'][15*i+14]]
        require(all(a < b for a, b in zip(chain, chain[1:])), 'native delivery probes out of causal order')
    signal7 = events.index(['signal', 7, 3])
    signal8 = events.index(['signal', 8, 3])
    return0, = indexes('return')
    tail, = indexes('tail')
    rounded, = indexes('rounded')
    closed, = [i for i, r in enumerate(events) if r == ['other', 0x420c0001, 0]]
    require(indexes('threshold')[-1] < signal7 < signal8 < tail < rounded < location['notice'][-1]
            < location['accepted'][-1] < return0 < closed < location['writer'][-1] < location['queued'][-1],
            'native closing-tail causal order differs')
    return published


def verify(drain_directory, staging_directory, reference_movie):
    drain = capture(drain_directory, 'preroll', binary=EXPECTED)
    native = capture(staging_directory, 'preroll', binary=EXPECTED)
    same_recording(drain, native)
    report = native[2]
    cfg, folder, lines = fidelity.envelope(staging_directory/'replay', staging_directory.with_suffix('.log'))
    expected = expected_access_units(reference_movie, report['frames'])
    readback = ledger(lines, report['frames'], report['banks']['terminal_sync_ns'], expected)
    require(readback['measurement'] == 'PASS', 'readback differs with native observer')
    events = [json.loads(row) for row in (folder/'stage.jsonl').read_text().splitlines()]
    raw = (folder/'stage.264').read_bytes()
    pipeline = staging(events, raw, expected, device_descriptors(lines), cfg['build'])
    times = native_times(lines, events, cfg['build'])
    require(times['stage'][-1] < times['tail'][0] < times['writer'][-1] < times['queued'][-1]
            < report['observed']['fs_close'] and times['stored'][-1] < report['observed']['fs_close'],
            'native closing boundaries not joined to the current movie')
    require(pipeline['container_count'] == pipeline['container_success'] == report['movie']['coded']
            and pipeline['published'] == list(range(1, report['movie']['coded']+1)),
            'container probes do not cover the closed file')
    return dict(build=cfg['build'], measurement='PASS', publication=report['publication'],
                host=report['host'], emitted=report['emitted'], coded=report['movie']['coded'],
                log_sha256=report['log_sha256'], stage_sha256=fidelity.digest(raw),
                native_times=times, **pipeline)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('drain', type=Path, help='matched readback-only negative guest')
    parser.add_argument('staging', type=Path, help='readback plus native staging observer guest')
    parser.add_argument('reference_movie', type=Path, help='same-build independent compressed AU reference')
    args = parser.parse_args()
    try:
        result = verify(args.drain, args.staging, args.reference_movie)
    except (AssertionError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f'Native staging observation not established: {error}\n')
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
