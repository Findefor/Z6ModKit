"""L1 counterexamples for backup coverage and recovery-path dependence; no device data."""

import argparse
from hashlib import sha256
import json

from check_safety_restart import GUARD, NEW, durability


# The oracle's complete scope and specimen binding are supplied by construction.
SPECIMEN = 'fixture-a'
BASELINE = dict(program=b'code', settings=b'pref', identity=b'id-a', adjustment=b'adj1')
ROUTE = {
    'entry': ('supply', 'entrypoint'),
    'restore': ('writer',),
    'verify': ('observer',),
}


def manifest(regions):
    return {name: sha256(value).hexdigest() for name, value in regions.items()}


def compare_backup(regions, declared, specimen, baseline):
    """Check a producer's manifest separately from an independent closed inventory."""
    copied = manifest(regions)
    manifest_matches = copied == declared
    binding_matches = specimen == SPECIMEN
    comparison = None
    if baseline is not None:
        common = baseline.keys() & regions.keys()
        comparison = dict(missing=sorted(baseline.keys() - regions.keys()),
                          extra=sorted(regions.keys() - baseline.keys()),
                          changed=sorted(name for name in common if regions[name] != baseline[name]))
    verdict = 'matched'
    if not manifest_matches or not binding_matches:
        verdict = 'rejected'
    elif comparison is None:
        verdict = 'unverified'
    elif any(comparison.values()):
        verdict = 'rejected'
    return dict(copied=copied, declared=declared, manifest_matches=manifest_matches,
                specimen=specimen, binding_matches=binding_matches,
                comparison=comparison, verdict=verdict)


def assess_route(requirements, availability):
    """Evaluate declared dependencies, not firmware or a performed restore."""
    reached = []
    for stage, required in requirements.items():
        failed = sorted(name for name in required if availability.get(name) is False)
        unknown = sorted(name for name in required
                         if availability.get(name) is not True and name not in failed)
        if failed or unknown:
            return dict(reached=reached, first_incomplete=stage, unavailable=failed,
                        unknown=unknown, verdict='blocked' if failed else 'unverified')
        reached.append(stage)
    return dict(reached=reached, first_incomplete=None, unavailable=[], unknown=[],
                verdict='reachable')


def reset_views():
    """Which retained views can mask a failed restore, even with a known inventory?

    Reuse the Stage 2 acknowledged medium states. Split the synthetic cache
    into two independently retained observer domains. Not camera reset logic.
    """
    goal = dict(BASELINE, settings=NEW, adjustment=GUARD)
    pinned = manifest(goal)
    outcomes = {}
    for retain in ((), ('settings',), ('adjustment',), ('settings', 'adjustment')):
        cases = []
        for mask in range(1 << len(NEW)):
            for disturb in (False, True):
                state = durability(mask, True, disturb)
                raw = bytes.fromhex(state['reopened'])
                cache = bytes.fromhex(state['cached_read'])
                media = dict(goal, settings=raw[:len(NEW)], adjustment=raw[len(NEW):])
                visible = media.copy()
                if 'settings' in retain:
                    visible['settings'] = cache[:len(NEW)]
                if 'adjustment' in retain:
                    visible['adjustment'] = cache[len(NEW):]
                result = compare_backup(visible, pinned, SPECIMEN, goal)
                matched = result['verdict'] == 'matched'
                assert (raw == NEW+GUARD) == state['exact']
                assert matched == (('settings' in retain or state['data'] == 'new') and
                                   ('adjustment' in retain or not disturb))
                cases.append(dict(mask=mask, disturbed=disturb, reopened=state['reopened'],
                                  visible=(visible['settings']+visible['adjustment']).hex(),
                                  matched=matched, exact=state['exact']))
        outcomes['+'.join(retain) or 'none'] = cases
    return outcomes


def run():
    full_manifest = manifest(BASELINE)
    menu_only = {'settings': BASELINE['settings']}
    prefix = {name: BASELINE[name] for name in ('program', 'settings')}
    wrong_adjustment = dict(BASELINE, adjustment=b'adj2')
    backups = {
        'complete': compare_backup(BASELINE, full_manifest, SPECIMEN, BASELINE),
        'menu_only': compare_backup(menu_only, manifest(menu_only), SPECIMEN, BASELINE),
        'interrupted_before_identity': compare_backup(prefix, full_manifest, SPECIMEN, BASELINE),
        'unknown_inventory': compare_backup(BASELINE, full_manifest, SPECIMEN, None),
        'wrong_specimen': compare_backup(BASELINE, full_manifest, 'fixture-b', BASELINE),
        'corrupt_payload': compare_backup(wrong_adjustment, full_manifest, SPECIMEN, BASELINE),
        'changed_and_rehashed': compare_backup(wrong_adjustment, manifest(wrong_adjustment),
                                               SPECIMEN, BASELINE),
    }
    needs_main = dict(ROUTE, restore=('writer', 'main'))
    verify_needs_main = dict(ROUTE, verify=('observer', 'main'))
    normal = dict(supply=True, entrypoint=True, writer=True, observer=True, main=True)
    main_unavailable = dict(normal, main=False)
    route_cases = {
        'independent_intact': (ROUTE, normal),
        'dependent_intact': (needs_main, normal),
        'independent_main_unavailable': (ROUTE, main_unavailable),
        'dependent_main_unavailable': (needs_main, main_unavailable),
        'verify_depends_on_main': (verify_needs_main, main_unavailable),
        'common_supply_unavailable': (ROUTE, dict(main_unavailable, supply=False)),
        'writer_dependency_unresolved': (ROUTE, dict(main_unavailable, writer=None)),
    }
    routes = {
        name: dict(requirements=requirements, availability=availability,
                   outcome=assess_route(requirements, availability))
        for name, (requirements, availability) in route_cases.items()
    }
    independent = routes['independent_main_unavailable']['outcome']
    dependent = routes['dependent_main_unavailable']['outcome']
    assert routes['independent_intact']['outcome'] == routes['dependent_intact']['outcome']
    assert independent['reached'] == ['entry', 'restore', 'verify']
    assert dependent['reached'] == ['entry'] and dependent['unavailable'] == ['main']
    assert backups['menu_only']['manifest_matches'] and backups['menu_only']['comparison']['missing']
    assert backups['changed_and_rehashed']['manifest_matches']
    assert backups['changed_and_rehashed']['comparison']['changed'] == ['adjustment']

    views = reset_views()
    false_matches = {key: sum(row['matched'] and not row['exact'] for row in cases)
                     for key, cases in views.items()}
    assert false_matches == {'none': 0, 'settings': 15, 'adjustment': 1, 'settings+adjustment': 31}
    summary = dict(
        false_matches=false_matches,
        backups={name: row['verdict'] for name, row in backups.items()},
        routes={name: row['outcome']['verdict'] for name, row in routes.items()},
    )
    return dict(scope='host-only synthetic evidence model; no firmware build',
                baseline=dict(specimen=SPECIMEN, inventory=full_manifest),
                summary=summary, backups=backups, routes=routes, reset_views=views)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', action='store_true', help='include witnesses and dependencies')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    report = run()
    print(json.dumps(report if args.trace else report['summary'], indent=2, sort_keys=True))
