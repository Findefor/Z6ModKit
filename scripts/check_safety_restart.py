"""L1: separate local epoch loss, retained work and persistence. No EG or device."""

import argparse
from collections import Counter
from itertools import product
import json

from check_safety_model import MemoryMedia, PRIOR, Session, TIMEOUTS, fixture


LOCATIONS = ('peer', 'link', 'inbox')
OLD, NEW, GUARD = b'abcd', b'WXYZ', b'unit'
TIME = TIMEOUTS['peer'][0]


def exchange(location, lose_epoch, clear_peer, clear_link, clear_inbox, stale_first,
             *, send_fresh=True, reuse_payload=False):
    """One old response at exactly one boundary; each purge acts only there."""
    media = MemoryMedia()
    local = Session(media)
    assert local.start(fixture()) == 'EXPERIMENT' and local.request('peer') == 'REQUESTED'
    old = local.pending.token
    queues = {k: [] for k in LOCATIONS}
    queues[location].append((old, b'\x02'))
    assert local.advance(TIME) == 'IPC_TIMEOUT' and media.committed == PRIOR
    before = local.snapshot()
    purge = (clear_peer, clear_link, clear_inbox)
    for k, clear in zip(LOCATIONS, purge):
        if clear:
            queues[k].clear()
    if lose_epoch:
        local = Session(media)
    else:
        assert local.reinitialize() == 'READY'
    assert local.start(fixture()) == 'EXPERIMENT' and local.request('peer') == 'REQUESTED'
    current = local.pending.token
    # Residual peer work can emit after a link purge; transit can arrive after an inbox purge.
    queues['link'].extend(queues['peer'])
    queues['inbox'].extend(queues['link'])
    fresh = [(current, b'\x02' if reuse_payload else b'\x05')] if send_fresh else []
    inbox = queues['inbox']
    deliveries = inbox + fresh if stale_first else fresh + inbox
    replies = [(token, block.hex(), local.reply(token, block)) for token, block in deliveries]
    outcome = local.advance(TIME) if local.pending else local.stop()
    # Oracle is independent of the witness accumulated from *accepted* bytes in Session.
    verdict = {PRIOR: 'not-published', b'\x04': 'stale', b'\x0a': 'current'}[media.committed]
    return dict(location=location, cleared=[k for k, clear in zip(LOCATIONS, purge) if clear],
                before=before, old=old, requested=current, replies=replies, outcome=outcome,
                after=local.snapshot(), verdict=verdict)


def restart_cases():
    for location in LOCATIONS:
        for flags in product((False, True), repeat=5):
            yield exchange(location, *flags)


def durability(mask, acknowledged, disturb_guard):
    """Four independent synthetic byte cells, a volatile cache and a separate witness."""
    if not 0 <= mask < 1 << len(OLD):
        raise ValueError('mask outside fixture')
    medium = bytearray(OLD + GUARD)
    cache = bytearray(medium)
    cache[:len(NEW)] = NEW
    # An injected return code is not an oracle for which cache lines reached storage.
    for i in range(len(NEW)):
        if mask & (1 << i):
            medium[i] = cache[i]
    if disturb_guard:
        medium[-1] ^= 1
    cached_read = bytes(cache)
    del cache
    reopened = bytes(medium)
    payload = reopened[:len(NEW)]
    return dict(mask=mask, before=(OLD + GUARD).hex(), cached_read=cached_read.hex(),
                acknowledged=acknowledged, reopened=reopened.hex(),
                data={OLD: 'old', NEW: 'new'}.get(payload, 'mixed'),
                guard_unchanged=reopened[len(NEW):] == GUARD, exact=reopened == NEW + GUARD)


def run():
    restarts = list(restart_cases())
    quiet = exchange('link', True, True, True, True, True, send_fresh=False)
    mislabeled = exchange('peer', False, True, True, True, True, reuse_payload=True)
    durable = [durability(mask, ack, guard) for mask, ack, guard in
               product(range(1 << len(OLD)), (False, True), (False, True))]
    for row in restarts:
        old_wins = (row['old'] == row['requested'] and row['location'] not in row['cleared']
                    and row['replies'][0][1] == '02')
        assert row['outcome'] == 'COMMITTED'
        assert row['verdict'] == ('stale' if old_wins else 'current')
    assert quiet['outcome'] == 'IPC_TIMEOUT' and quiet['verdict'] == 'not-published'
    assert mislabeled['old'] != mislabeled['requested'] and mislabeled['verdict'] == 'stale'
    assert all(r['cached_read'] == (NEW + GUARD).hex() for r in durable)
    summary = dict(
        exchanges=Counter(r['verdict'] for r in restarts),
        stale_by_location=Counter(r['location'] for r in restarts if r['verdict'] == 'stale'),
        silence=quiet['outcome'], new_token_old_data=mislabeled['verdict'],
        durable={key: dict(data=Counter(r['data'] for r in durable if r['acknowledged'] == ack),
                           exact=sum(r['exact'] for r in durable if r['acknowledged'] == ack))
                 for ack, key in [(True, 'success'), (False, 'error')]})
    assert summary['exchanges'] == {'stale': 12, 'current': 84}
    return dict(summary=summary, exchanges=restarts, silence=quiet, new_token_old_data=mislabeled,
                durable=durable)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', action='store_true', help='include all before/after observations')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    result = run()
    print(json.dumps(result if args.trace else result['summary'], indent=2, sort_keys=True))
