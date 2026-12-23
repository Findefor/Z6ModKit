"""Join #99 VCL-bank and descriptor writes, W1C/terminal readbacks and the FAT file."""

import argparse
from collections import deque
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess

from check_nikon_preroll_tail import avc, capture, differential, fidelity, require
from relink_nikon_drain import EXPECTED


OUTPUT = re.compile(r'DR ([WAT]) (\d+) (\d+) (\d+) ([BD]) ([0-9a-f]{8}) (\d+) (-?\d+) (-?\d+) ([01]) ([0-9a-f]+)')


@dataclass(frozen=True)
class Write:
    phase: str
    ns: int
    frame: int
    index: int
    kind: str
    addr: int
    size: int
    write_result: int
    read_result: int
    equal: bool
    signature: str

    @classmethod
    def parse(cls, line):
        match = OUTPUT.fullmatch(line)
        require(match, 'invalid or incomplete DMA observer row')
        phase, ns, frame, index, kind, addr, size, wrote, read, equal, signature = match.groups()
        require(len(signature) == (64 if kind == 'B' else 16) and int(size) > 0
                and int(addr, 16)+int(size) <= 1 << 32, 'invalid write extent or signature')
        return cls(phase, int(ns), int(frame), int(index), kind, int(addr, 16), int(size),
                   int(wrote), int(read), equal == '1', signature)

    def identity(self):
        return (self.frame, self.index, self.kind, self.addr, self.size, self.write_result, self.signature)

    def verified(self):
        return self.write_result == self.read_result == 0 and self.equal


@dataclass(frozen=True)
class AccessUnit:
    data: bytes
    nal_sizes: tuple


def descriptor_coverage(writes, frame, expected):
    """Follow the actual eight-byte records into this frame's one or two programmed bank parts."""
    require(writes and all(w.frame == frame and w.index == i and w.phase == 'W'
                           for i, w in enumerate(writes)), 'missing, reordered or duplicate write')
    bank = [w for w in writes if w.kind == 'B']
    descriptors = [w for w in writes if w.kind == 'D']
    require(len(bank) in (1, 2) and writes == bank+descriptors and all(w.size == 8 for w in descriptors),
            'invalid output-bank/descriptor write sequence')
    bank_bytes = sum(b.size for b in bank)
    require(bank_bytes == len(expected.data), 'written length differs from independently reconstructed AU')
    offset = 0
    for b in bank:
        require(b.signature == fidelity.digest(expected.data[offset:offset+b.size]),
                'written bytes differ from independently reconstructed AU')
        offset += b.size
    spans = sorted((w.addr, w.addr+w.size) for w in writes)
    require(all(end <= start for (_, end), (start, _) in zip(spans, spans[1:])), 'overlapping output writes')
    types = []
    cursor = 0
    require(len(descriptors) == len(expected.nal_sizes), 'wrong descriptor count')
    for w, expected_size in zip(descriptors, expected.nal_sizes):
        start = int(w.signature[:8], 16)
        word = int(w.signature[8:], 16)
        length, kind = word & 0x7ffffff, word >> 27
        require(length == expected_size and cursor+length <= bank_bytes, 'wrong NAL descriptor length')
        logical = cursor
        for b in bank:
            if logical < b.size:
                require(start == b.addr+logical, 'descriptor has wrong output-bank address')
                break
            logical -= b.size
        cursor += length
        types.append(kind)
    require(types == ([9, 7, 8, 5] if frame % 15 == 0 else [9, 5])
            and cursor == bank_bytes, 'descriptor type/coverage mismatch')
    return dict(bank_writes=len(bank), descriptors=len(descriptors), bytes=cursor, nal_types=types)


def resample(lines, reference, phase, ns):
    observed = [Write.parse(line) for line in lines]
    require(len(observed) == len(reference) and all(a.phase == phase and a.ns == ns
            and a.identity() == b.identity() for a, b in zip(observed, reference)), 'detached ACK or terminal readback')
    return observed


def ledger(lines, frames, terminal, expected):
    """Read log order as well as time; equal virtual time does not imply the same phase."""
    require(len(expected) == len(frames), 'independent payload reference is incomplete')
    pending = deque(s for s in lines if s.startswith('DR ') or re.match(r'^(TP \d+ sync |VF \d+ nal |OW \d+ ack )', s))

    def pop():
        require(pending, 'missing output observation')
        return pending.popleft()

    def snap(phase, reference, ns):
        return resample([pop() for _ in reference], reference, phase, ns)

    before_ack = []
    during_ack = []
    report = []
    for i, frame in enumerate(frames):
        ns = frame['sync_ns']
        require(pop().split()[:5] == ['TP', str(ns), 'sync', str(i), '0'] and
                pop().split() == ['VF', str(ns), 'nal', str(i), '1', '1', frame['vcl_sha256']],
                'output write not anchored to its emitted VCL')
        written = []
        while pending and pending[0].startswith('DR W '):
            written.append(Write.parse(pop()))
        require(all(w.ns == ns for w in written), 'different write clock')
        coverage = descriptor_coverage(written, i, expected[i])
        report.append(dict(sample=i+1, **coverage, write_ns=ns,
                           immediate_ok=all(w.verified() for w in written)))
        before_ack.extend(written)
        if i % 3 == 2:
            require(pending and pending[0].startswith('DR A '), 'no bank receipt readback')
            ack_ns = Write.parse(pending[0]).ns
            during_ack = snap('A', before_ack, ack_ns)
            row = pop().split()
            require(len(row) == 6 and row[:4] == ['OW', str(ack_ns), 'ack', str(i+1)]
                    and ns < ack_ns < (frames[i+1]['sync_ns'] if i+1 < len(frames) else terminal),
                    'ACK readback not ordered at this triple W1C')
            for k in range(i-2, i+1):
                report[k].update(ack_ns=ack_ns, ack_ok=all(w.verified() for w in during_ack if w.frame == k))
            before_ack.clear()
    require(not before_ack and pop().split()[:6] == ['TP', str(terminal), 'sync', str(len(frames)), '1', '0'],
            'missing terminal sync or partial final triple')
    ending = snap('T', during_ack, terminal)
    require(not pending, 'orphan output observations')
    for row in report[-3:]:
        row.update(terminal_ns=terminal, terminal_ok=all(w.verified() for w in ending if w.frame == row['sample']-1))
    checks = dict(immediate_ok=all(r['immediate_ok'] for r in report), ack_ok=all(r['ack_ok'] for r in report),
                  terminal_ok=all(r['terminal_ok'] for r in report[-3:]))
    return dict(samples=report, measurement='PASS' if all(checks.values()) else 'FAIL', **checks)


def expected_access_units(path, frames):
    """Use a separate same-build writer MOV only as a compressed byte reference."""
    data = path.read_bytes()
    packets, pcm = avc.tracks(path, True)
    _, sps, pps, _ = avc.sample_tables(data, packets, pcm)
    require(len(packets) >= len(frames), 'reference has no independently stored tail')
    prefix = b'\0\0\0\1'
    result = []
    for i, (packet, frame) in enumerate(zip(packets, frames)):
        start, size = int(packet['pos']), int(packet['size'])
        sample = data[start:start+size]
        avc.verify_packet(sample, frame['vcl_sha256'], i)
        aud, nal = avc.mov._nal_parts(sample)
        nals = (aud, sps, pps, nal) if i % 15 == 0 else (aud, nal)
        result.append(AccessUnit(b''.join(prefix+part for part in nals),
                                 tuple(len(prefix)+len(part) for part in nals)))
    return result


def compare_replay(original, observed):
    old_cfg, old_mov, old = original
    new_cfg, new_mov, new = observed
    keys = ('build', 'master', 'pin', 'schedule', 'initial', 'sites', 'lane', 'settings')
    require(all(old_cfg[k] == new_cfg[k] for k in keys) and old_cfg['binary'] != new_cfg['binary'],
            'not the matched readback-only replay')
    require(old_mov == new_mov and old['publication'] == new['publication'] == 'FAIL'
            and all(old[k] == new[k] for k in ('emitted', 'observed', 'banks', 'frames')),
            'observer changed guest timing, slots, source, VCL or publication')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('early', type=Path, help='archived 41.96 s #99 positive')
    parser.add_argument('late', type=Path, help='archived 42.00 s #99 negative')
    parser.add_argument('drain', type=Path, help='new 42.00 s readback-observed guest')
    parser.add_argument('reference_movie', type=Path, help='same-build #98 writer MOV for AU bytes, not source lineage')
    args = parser.parse_args()
    try:
        early, late = capture(args.early, 'preroll_early'), capture(args.late, 'preroll')
        baseline = differential(early, late)
        live = capture(args.drain, 'preroll', binary=EXPECTED)
        compare_replay(late, live)
        report = live[2]
        cfg, _, lines = fidelity.envelope(args.drain/'replay', args.drain.with_suffix('.log'))
        expected = expected_access_units(args.reference_movie, report['frames'])
        result = ledger(lines, report['frames'], report['banks']['terminal_sync_ns'], expected)
    except (AssertionError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f'Drain observation not established: {error}\n')
    print(json.dumps(dict(**result, build=cfg['build'], publication=report['publication'],
                          host=report['host'], baseline_host=baseline['late']['host'],
                          log_sha256=report['log_sha256'], movie_sha256=report['movie']['sha256'],
                          emitted=report['emitted'], coded=report['movie']['coded']), indent=2, sort_keys=True))
    return 1 if result['measurement'] == 'PASS' else 2


if __name__ == '__main__':
    raise SystemExit(main())
