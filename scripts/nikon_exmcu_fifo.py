"""Replay the counted Ex MCU queue observer; no native firmware inference."""
from collections import Counter
import hashlib
import re

from check_nikon_cold import require


PAUSE = 'z6ii: EMU_PAUSE_AT: pausing at virtual '
CHECKPOINTS_MS = (10_000, 48_000)
CAPACITY = 8
ZERO_SHA = hashlib.sha256(bytes(256)).hexdigest()
HEX_SHA = re.compile(r'[0-9a-f]{64}')


def _schedule(entries):
    require(isinstance(entries, (list, tuple)), 'invalid timed Ex MCU manifest')
    scheduled = Counter()
    for entry in entries:
        require(isinstance(entry, (list, tuple)) and len(entry) == 3,
                'invalid timed Ex MCU manifest entry')
        ns, fields, sha = entry
        require(type(ns) is int and 0 <= ns < CHECKPOINTS_MS[-1] * 1_000_000
                and isinstance(fields, (list, tuple)) and len(fields) == 3
                and all(type(value) is int and 0 <= value <= 255 for value in fields)
                and isinstance(sha, str) and HEX_SHA.fullmatch(sha),
                'invalid timed Ex MCU manifest entry')
        scheduled[ns, sha] += 1
    return scheduled


def ledger(lines, timed_exmcu):
    """Return one packet per enqueue and separate rlast attempts.

    Line positions use the caller's full post-case slice. RX means the
    observer saw a full same-digest transfer, not that firmware used it.
    """
    scheduled = _schedule(timed_exmcu)
    packets, requests, reuse, checkpoints = [], [], [], []
    head = tail = count = xp_count = clock = 0
    due = dropped_at = tx = request = last = transfer = pending_total = None

    for line_no, line in enumerate(lines):
        if line.startswith(PAUSE):
            match = re.fullmatch(PAUSE + r'(\d+) ms', line)
            require(match and pending_total and len(checkpoints) < len(CHECKPOINTS_MS),
                    'unexpected pause or missing XQ totals')
            ms = int(match[1])
            require(ms == CHECKPOINTS_MS[len(checkpoints)] and clock <= ms * 1_000_000,
                    'wrong XQ checkpoint time')
            checkpoints.append(dict(ms=ms, xq=count, xp=xp_count))
            pending_total = None
            continue

        fields = line.split()
        if not fields or fields[0] not in ('XP', 'XT', 'XQ'):
            continue
        require(not pending_total and len(checkpoints) < len(CHECKPOINTS_MS),
                'trace row outside XQ checkpoints')
        if fields[0] == 'XP':
            require(len(fields) == 16 and fields[1] == str(xp_count)
                    and all(re.fullmatch(r'[0-9a-f]{1,8}', item) for item in fields[2:]),
                    'missing, malformed or duplicate XP row')
            xp_count += 1
            continue
        if fields[0] == 'XT':
            require(len(fields) == 4 and tx is not None and fields[1] == str(count-1)
                    and re.fullmatch(r'[0-9a-f]{4}', fields[2])
                    and re.fullmatch(r'[0-9a-f]{2}|100', fields[3]),
                    'missing, malformed or duplicate XT request')
            ns, tx_line, words = tx
            op, subtype = (int(value, 16) for value in fields[2:])
            require(op & 0xFF and words > 0 and (subtype == 256) == (words <= 4),
                    'invalid XT request operands')
            request = dict(ns=ns, line=tx_line, op=op, subtype=subtype, reply=None)
            requests.append(request)
            tx = None
            continue

        # In these captures, every TX is a request. Without its XT row
        # we cannot tell an omitted request from an unsupported non-request.
        require(tx is None, 'missing XT after TX')
        if fields[1:2] == ['total']:
            require(fields == ['XQ', 'total', str(count), str(xp_count)]
                    and due is None and dropped_at is None, 'wrong or incomplete XQ totals')
            pending_total = True
            continue
        require(len(fields) == 8 and fields[1] == str(count)
                and all(re.fullmatch(r'[0-9]+', fields[i]) for i in (2, 4, 5, 6)),
                'missing, malformed or duplicate XQ row')
        ns, observed_head, observed_tail, data = (int(fields[i]) for i in (2, 4, 5, 6))
        tag, sha = fields[3], fields[7]
        require(clock <= ns <= CHECKPOINTS_MS[-1] * 1_000_000
                and (not checkpoints or ns >= checkpoints[-1]['ms'] * 1_000_000)
                and (observed_head, observed_tail) == (head, tail),
                'XQ time or FIFO position mismatch')
        has_bytes = tag not in ('due', 'abort') and not (tag == 'reuse' and data == 0)
        require(HEX_SHA.fullmatch(sha) if has_bytes else sha == '-', 'invalid XQ SHA field')
        require(due is None or (tag in ('drop', 'push') and ns == due[1]),
                'due without synchronous push')
        require(dropped_at is None or (tag in ('push', 'reply') and ns == dropped_at),
                'drop without synchronous enqueue')

        if tag == 'tx':
            require(1 <= data <= 128, 'invalid TX word count')
            tx = (ns, line_no, data)
        elif tag == 'due':
            require(data <= ns, 'scheduled push before due time')
            due = (data, ns)
        elif tag in ('push', 'reply'):
            require(tail-head < CAPACITY, 'enqueue into full Ex MCU FIFO')
            due_ns = None
            if tag == 'reply':
                require(request and request['ns'] == ns and request['op'] == data
                        and request['reply'] is None, 'unbound synchronous reply')
                request['reply'] = tail
            else:
                require(data == 0, 'unexpected push operand')
                if due is not None:
                    due_ns = due[0]
                    require(scheduled[due_ns, sha] > 0, 'unexpected due time or scheduled push SHA')
                    scheduled[due_ns, sha] -= 1
                    due = None
            packets.append(dict(id=tail, sha=sha, due_ns=due_ns, push_ns=ns,
                                take_ns=None, rx_ns=None, rx_line=None, drop_ns=None,
                                abort_ns=None, reuse=[]))
            tail += 1
            dropped_at = None
        elif tag in ('take', 'drop'):
            require(data == 0 and head < tail and sha == packets[head]['sha'],
                    'wrong Ex MCU FIFO head or SHA')
            packet = packets[head]
            head += 1
            if tag == 'take':
                require(transfer is None, 'new take before RX or abort')
                packet['take_ns'] = ns
                last = packet
                transfer = packet
            else:
                require(tail-head == CAPACITY-1, 'drop before FIFO is full')
                packet['drop_ns'] = ns
                dropped_at = ns
        elif tag == 'reuse':
            require(transfer is None and head == tail and data == int(last is not None)
                    and sha == (last['sha'] if last else '-'), 'invalid rlast reuse')
            transfer = dict(id=last['id'] if last else None, sha=last['sha'] if last else ZERO_SHA,
                            ns=ns, rx_ns=None, rx_line=None, abort_ns=None)
            reuse.append(transfer)
            if last:
                last['reuse'].append(transfer)
        elif tag in ('rx', 'abort'):
            require(transfer is not None, 'RX or abort without a transfer start')
            if tag == 'rx':
                require(data == 4 and sha == transfer['sha'], 'incomplete or different RX block')
                transfer.update(rx_ns=ns, rx_line=line_no)
            else:
                require(0 < data < 128, 'invalid partial RX length')
                transfer.update(abort_ns=ns, abort_words=data)
            transfer = None
        else:
            raise ValueError(f'unknown XQ tag: {tag}')
        if tag not in ('tx', 'drop'):
            request = None
        clock = ns
        count += 1

    require(len(checkpoints) == len(CHECKPOINTS_MS), 'missing 48 s terminal XQ checkpoint')
    require(not any(scheduled.values()), 'scheduled Ex MCU packets missing from trace')
    return dict(packets=packets, requests=requests, reuse=reuse, checkpoints=checkpoints)
