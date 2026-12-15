"""L1 safety-policy fixture. No Nikon protocol, firmware or device interfaces."""

import argparse
from dataclasses import dataclass, field
from hashlib import sha256
import json
import struct
from zlib import crc32


HEADER = struct.Struct('>4sBB')
CHECKSUM = struct.Struct('>I')
SCHEMA = 1  # Synthetic schema, not a camera version.
MAX_CONFIG_PAYLOAD = 16
PRIOR = b'last verified artifact'
TIMEOUTS = {'worker': (3, 'WORKER_TIMEOUT'), 'peer': (5, 'IPC_TIMEOUT')}


def fixture(payload=b'\x02', version=SCHEMA):
    body = HEADER.pack(b'Z6SM', version, len(payload)) + payload
    return body + CHECKSUM.pack(crc32(body))


def admit(raw):
    """Distinguish framing, integrity, compatibility and semantic failure."""
    if len(raw) < HEADER.size + CHECKSUM.size:
        return 'INCOMPLETE', None
    magic, version, count = HEADER.unpack_from(raw)
    if magic != b'Z6SM' or count > MAX_CONFIG_PAYLOAD:
        return 'FORMAT', None
    size = HEADER.size + count + CHECKSUM.size
    if len(raw) < size:
        return 'INCOMPLETE', None
    if len(raw) != size:
        return 'FORMAT', None
    if crc32(raw[:-CHECKSUM.size]) != CHECKSUM.unpack_from(raw, size - CHECKSUM.size)[0]:
        return 'CHECKSUM', None
    if version != SCHEMA:
        return 'INCOMPATIBLE', None
    payload = raw[HEADER.size:-CHECKSUM.size]
    if len(payload) != 1 or not 1 <= payload[0] <= 4:
        return 'INVALID_DATA', None
    return 'EXPERIMENT', payload[0]


@dataclass
class MemoryMedia:
    """Synthetic card; commit is atomic by assumption, not by measurement."""

    present: bool = True
    read_fault: bool = False
    write_fault: bool = False
    committed: bytes = PRIOR
    staged: bytearray = field(default_factory=bytearray)

    def write(self, block):
        if not self.present or self.write_fault:
            raise OSError('synthetic write failed')
        self.staged.extend(block)

    def read(self):
        if not self.present or self.read_fault:
            raise OSError('synthetic read failed')
        return bytes(self.staged)

    def publish(self, verified):
        if not self.present or self.write_fault:
            raise OSError('synthetic publish failed')
        self.committed = verified
        self.staged.clear()


@dataclass(frozen=True)
class Request:
    epoch: int
    sequence: int
    deadline: int
    timeout: str

    @property
    def token(self):
        return self.epoch, self.sequence


class Session:
    """One local lifetime; counters do not survive replacement of this object."""

    def __init__(self, media, *, capacity=4, enabled=True):
        self.media = media
        self.capacity = capacity
        self.enabled = enabled
        self.phase = 'idle'
        self.epoch = self.sequence = self.tick = self.written = 0
        self.pending = self.gain = self.error = None
        self.witness = sha256()

    def snapshot(self):
        return {
            'phase': self.phase, 'tick': self.tick, 'epoch': self.epoch,
            'pending': list(self.pending.token) if self.pending else None,
            'deadline': self.pending.deadline if self.pending else None,
            'gain': self.gain, 'error': self.error, 'bytes_received': self.written,
            'enabled': self.enabled, 'capacity': self.capacity, 'media_present': self.media.present,
            'read_fault': self.media.read_fault, 'write_fault': self.media.write_fault,
            'staged_hex': self.media.staged.hex(),
            'committed_hex': self.media.committed.hex(),
        }

    def start(self, raw=None):
        if self.phase != 'idle':
            return 'ORDER'
        if not self.media.present:
            return 'NO_MEDIA'
        outcome, gain = ('STOCK', 1) if raw is None or not self.enabled else admit(raw)
        if gain is None:
            return outcome
        self.epoch += 1
        self.sequence = 0
        self.gain = gain
        self.phase = 'active'
        return outcome

    def request(self, channel='worker'):
        if self.phase != 'active':
            return 'ORDER'
        wait, timeout = TIMEOUTS[channel]
        self.sequence += 1
        self.pending = Request(self.epoch, self.sequence, self.tick + wait, timeout)
        self.phase = 'waiting'
        return 'REQUESTED'

    def reply(self, token, block):
        if self.pending is None or self.pending.token != token:
            return 'STALE_REPLY'
        if not block:
            return self.fail('EMPTY_BLOCK')
        if len(block) > self.capacity - self.written:
            return self.fail('MEMORY_LIMIT')
        result = bytes(min(255, value * self.gain) for value in block)
        try:
            self.media.write(result)
        except OSError:
            return self.fail('WRITE_ERROR')
        self.written += len(result)
        self.witness.update(result)
        self.pending = None
        self.phase = 'active'
        return 'STAGED'

    def advance(self, ticks):
        if ticks < 0:
            raise ValueError('virtual time cannot go backwards')
        self.tick += ticks
        if self.pending is not None and self.tick >= self.pending.deadline:
            return self.fail(self.pending.timeout)
        return 'TICK'

    def stop(self):
        if self.phase != 'active' or self.written == 0:
            return 'ORDER'
        try:
            readback = self.media.read()
        except OSError:
            return self.fail('READ_ERROR')
        if len(readback) != self.written or sha256(readback).digest() != self.witness.digest():
            return self.fail('READBACK_MISMATCH')
        try:
            self.media.publish(readback)
        except OSError:
            return self.fail('WRITE_ERROR')
        self.clear_session('idle')
        return 'COMMITTED'

    def clear_session(self, phase):
        self.phase = phase
        self.pending = self.gain = None
        self.written = 0
        self.witness = sha256()

    def fail(self, reason):
        self.media.staged.clear()
        self.error = reason
        self.clear_session('fault')
        return reason

    def interrupt(self):
        if self.phase not in ('active', 'waiting'):
            return 'ORDER'
        # Simulated abrupt halt: no graceful STOP, publish or stage cleanup.
        self.error = 'INTERRUPTED'
        self.clear_session('fault')
        return self.error

    def reinitialize(self):
        if self.phase != 'fault':
            return 'ORDER'
        if not self.media.present:
            return 'NO_MEDIA'
        self.media.staged.clear()
        self.error = None
        self.clear_session('idle')
        return 'READY'


@dataclass(frozen=True)
class Scenario:
    name: str
    steps: tuple
    final: tuple
    options: dict = field(default_factory=dict)


def scenarios():
    """Expected results are fixtures, not derived from model transitions."""
    valid = fixture()
    bad_crc = valid[:-1] + bytes([valid[-1] ^ 1])
    start = ('start', 'EXPERIMENT', valid)
    request = ('request', 'REQUESTED')
    chunk = ('reply', 'STAGED', (1, 1), b'\x02\x03')
    stop = ('stop', 'COMMITTED')
    ready = ('reinitialize', 'READY')
    idle = ('idle', b'', PRIOR, None)
    experiment = ('idle', b'', b'\x04\x06', None)
    stock = ('idle', b'', b'\x02\x03', None)

    def rejected(name, status, raw):
        return Scenario(name, (('start', status, raw),), idle)

    def fault(reason):
        return ('fault', b'', PRIOR, reason)

    return (
        Scenario('positive_commit', (start, request, chunk, stop), experiment),
        rejected('incomplete_input', 'INCOMPLETE', valid[:-2]),
        rejected('semantic_corruption_valid_crc', 'INVALID_DATA', fixture(b'\x09')),
        rejected('schema_version_mismatch', 'INCOMPATIBLE', fixture(version=2)),
        rejected('checksum_mismatch', 'CHECKSUM', bad_crc),
        Scenario('missing_data_stock_fallback', (('start', 'STOCK'), request, chunk, stop), stock),
        Scenario('disabled_feature_ignores_invalid_data',
                 (('start', 'STOCK', bad_crc), request, chunk, stop), stock, {'enabled': False}),
        Scenario('missing_media', (('start', 'NO_MEDIA', valid),), idle, {'present': False}),
        Scenario('media_read_error',
                 (start, request, chunk, ('read_fault', 'INJECTED'), ('stop', 'READ_ERROR')),
                 fault('READ_ERROR')),
        Scenario('media_write_error_rolls_back_first_block',
                 (start, request, chunk, request, ('write_fault', 'INJECTED'),
                  ('reply', 'WRITE_ERROR', (1, 2), b'\x06')), fault('WRITE_ERROR')),
        Scenario('staged_readback_corruption',
                 (start, request, chunk, ('corrupt_stage', 'INJECTED'), ('stop', 'READBACK_MISMATCH')),
                 fault('READBACK_MISMATCH')),
        Scenario('memory_limit_rolls_back_first_block',
                 (start, request, chunk, request, ('reply', 'MEMORY_LIMIT', (1, 2), b'\x01\x02\x03')),
                 fault('MEMORY_LIMIT')),
        Scenario('memory_exact_limit', (start, request, chunk, request,
                 ('reply', 'STAGED', (1, 2), b'\x01\x02'), stop),
                 ('idle', b'', b'\x04\x06\x02\x04', None)),
        Scenario('interrupted_partial_operation',
                 (start, request, chunk, request, ('interrupt', 'INTERRUPTED')),
                 ('fault', b'\x04\x06', PRIOR, 'INTERRUPTED')),
        Scenario('worker_hang',
                 (start, request, ('advance', 'TICK', 2), ('advance', 'WORKER_TIMEOUT', 1)),
                 fault('WORKER_TIMEOUT')),
        Scenario('peer_timeout',
                 (start, ('request', 'REQUESTED', 'peer'), ('advance', 'TICK', 4),
                  ('advance', 'IPC_TIMEOUT', 1)), fault('IPC_TIMEOUT')),
        Scenario('reinitialize_after_ipc_stale_reply',
                 (start, ('request', 'REQUESTED', 'peer'), ('advance', 'IPC_TIMEOUT', 5), ready,
                  start, ('request', 'REQUESTED', 'peer'), ('late_reply', 'STALE_REPLY', (1, 1), b'\x02'),
                  ('reply', 'STAGED', (2, 1), b'\x05'), stop),
                 ('idle', b'', b'\x0a', None)),
        # Falsification control: only the local state is reset, not the peer.
        # The same late block displaces the intended fresh block in this run.
        Scenario('lost_epoch_retained_peer',
                 (start, ('request', 'REQUESTED', 'peer'), ('advance', 'IPC_TIMEOUT', 5),
                  ('replace_local', 'REPLACED'), start, ('request', 'REQUESTED', 'peer'),
                  ('late_reply', 'STAGED', (1, 1), b'\x02'),
                  ('reply', 'STALE_REPLY', (1, 1), b'\x05'), stop),
                 ('idle', b'', b'\x04', None)),
        Scenario('reinitialize_after_interruption',
                 (start, request, chunk, ('interrupt', 'INTERRUPTED'), ready, start, request,
                  ('reply', 'STAGED', (2, 1), b'\x04'), stop),
                 ('idle', b'', b'\x08', None)),
        Scenario('invalid_start_stop_order',
                 (('stop', 'ORDER'), start, ('start', 'ORDER'), ('stop', 'ORDER'), request,
                  ('stop', 'ORDER'), ('request', 'ORDER'), chunk, stop, ('stop', 'ORDER')),
                 experiment),
    )


def apply_step(session, action, args):
    # All fault injection is limited to this in-memory fixture.
    if action in ('read_fault', 'write_fault'):
        setattr(session.media, action, True)
    elif action == 'corrupt_stage':
        session.media.staged[0] ^= 1
    else:
        return getattr(session, action)(*args)
    return 'INJECTED'


def run_case(scenario):
    options = dict(scenario.options)
    session = Session(MemoryMedia(present=options.pop('present', True)), **options)
    before = session.snapshot()
    steps = []
    accepted = True
    late_rejection = None
    for action, expected, *args in scenario.steps:
        previous = session.snapshot()
        if action == 'replace_local':
            session = Session(session.media, **options)
            actual = 'REPLACED'
        elif action == 'late_reply':
            actual = session.reply(*args)
            late_rejection = 'PASS' if actual == 'STALE_REPLY' else 'FAIL'
        else:
            actual = apply_step(session, action, args)
        after = session.snapshot()
        unchanged = expected in ('ORDER', 'STALE_REPLY', 'NO_MEDIA', 'INCOMPATIBLE',
                                 'INCOMPLETE', 'FORMAT', 'CHECKSUM', 'INVALID_DATA')
        invariant = (not unchanged or previous == after) and (
            expected == 'COMMITTED' or previous['committed_hex'] == after['committed_hex'])
        steps.append(dict(action=action, expected=expected, actual=actual, before=previous,
                          after=after, invariant=invariant))
        accepted &= actual == expected and invariant
    phase, staged, committed, error = scenario.final
    expected_final = dict(phase=phase, staged_hex=staged.hex(), committed_hex=committed.hex(),
                          error=error, pending=None,
                          gain=None, deadline=None, bytes_received=0)
    final = session.snapshot()
    accepted &= all(final[key] == expected for key, expected in expected_final.items())
    return dict(name=scenario.name, status='PASS' if accepted else 'FAIL',
                before=before, steps=steps, expected_final=expected_final, after=final,
                stale_rejection=late_rejection)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true', help='include all state snapshots')
    args = parser.parse_args()
    reports = [run_case(case) for case in scenarios()]
    if args.json:
        print(json.dumps(dict(scope='synthetic host only', cases=reports), indent=2))
    else:
        for report in reports:
            expected = ' > '.join(step['expected'] for step in report['steps'])
            actual = ' > '.join(step['actual'] for step in report['steps'])
            if report['stale_rejection']:
                actual += f"; stale rejection: {report['stale_rejection']}"
            print(f"{report['status']} {report['name']}: {report['before']['phase']} -> "
                  f"{report['after']['phase']}; expected {expected}; observed {actual}")
    return int(any(report['status'] != 'PASS' for report in reports))


if __name__ == '__main__':
    raise SystemExit(main())
