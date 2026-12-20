"""Generate offline documentary contrasts; comparison peers are not confirmations."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

import nikon_behavior as behavior
from nikon_sequence import reconcile_effective
from research_graph import require


# These independent coordinates are not aliases for a measured output.
FRAME_FIELDS = ('size', 'fps', 'slow')
# Complements of explicitly modeled scenario inputs, not invented state values.
COMPLEMENTS = {
    'active_evr': ('no', 'yes'),
    'external_control': ('off', 'on'),
    'hdmi': ('off', 'active'),
    'preselected': ('no', 'yes'),
    'sink_10bit': ('no', 'yes'),
    'sink_hlg': ('no', 'yes'),
    'tone': ('off', 'nlog', 'hlg'),
    'target': ('card', 'external'),
    'view_assist': ('off', 'on'),
}


def topic(rule):
    rid = rule['id']
    fields = rule['when'].keys() | rule['then'].keys()
    source = rule['source']
    if (fields & {'electronic_vr', 'active_evr', 'evr', 'movie_vr_setting',
                  'vr_component', 'gyro_data'} or 'vibration_reduction' in source):
        return 'stabilization'
    if (rid.startswith(('nlog.', 'raw.', 'movie.area-', 'movie.slow-read-'))
            or fields & {'fixed_area', 'raw_bits', 'nominal_width_mm', 'read_nominal_fps',
                         'movie_image_area_effect', 'sensor_readout'}):
        if rid.startswith('nlog.'):
            return 'color'
        if rid == 'raw.card':
            return 'recording'
        return 'sensor'
    if (fields & {'tone', 'active_tone', 'pc_request', 'picture_control', 'preview_pc',
                  'movie_pc_setting', 'photo_picture_control', 'movie_wb_setting', 'view_assist'}
            or source.startswith(('log#', 'spec#'))):
        return 'color'
    if (rid.startswith(('movie.', 'hdmi.'))
            or rule['when'].get('mode') == 'movie'
            or fields & {'card_movie', 'movie_storage', 'selected_movie_slot',
                         'destination_stop', 'movie_continues', 'movie_clip_limit',
                         'movie_recording_continuity'}):
        return 'recording'
    return None


def legal_frame(state, frames):
    """Treat an incomplete coordinate set as a projection of a Nikon menu row."""
    return any(all(key not in state or state[key] == row[key] for key in FRAME_FIELDS)
               for row in frames)


def projection(rule, result):
    """Compare only the named rule's outcomes, with all competing reasons visible."""
    fields = {}
    for key in sorted(rule['then']):
        value = result['effects'].get(key)
        reasons = result['reasons'].get(key, {})
        if key in result['conflicts']:
            status = 'conflict'
        elif value is not None:
            status = 'documented'
        else:
            status = 'unknown'
        fields[key] = dict(status=status, value=value, reasons=reasons,
                           attributed=rule['id'] in reasons.get(rule['then'][key], []))
    return fields


# A binding must be added by review in the same commit as the exact
# experiment. No free-text observation or PASS label can create one.
# Key: (build, rule ID). Value: (claim ID, SHA-256 of the entire scope).
REVIEWED_JOINS = {}


def fingerprint(rule):
    scope = {k: rule[k] for k in ('id', 'source', 'when', 'then', 'model', 'targets', 'urls')}
    return sha256(json.dumps(scope, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def exact_joins(active, build, links):
    import research_graph as graph
    confirmed = []
    for (version, rid), (peer, digest) in sorted(REVIEWED_JOINS.items()):
        if version != build:
            continue
        require(rid in active and digest == fingerprint(active[rid]), 'stale rule scope: ' + rid)
        require(any(row['peer'] == peer for row in links.get(rid, [])), 'missing original join: ' + rid)
        node = graph.Graph(graph.ROOT).nodes[peer]
        require(peer.startswith('claim.') and node.get('hypothesis') == 'supported'
                and 'emulated' in node['evidence'] and node['runs'].get(build, {}).get('status') == 'PASS',
                'not supported in original execution: ' + peer)
        confirmed.append(dict(rule=rid, claim=peer, source=node['source'], scope_sha256=digest))
    return confirmed


def witness_outcomes(roadmap):
    results = defaultdict(list)
    for row in roadmap['witnesses']:
        for field, check in row['checks'].items():
            for value, rules in check['rules'].items():
                for rid in rules:
                    results[rid].append(dict(witness=row['id'], provenance=row['provenance'],
                                             field=field, expected=value, observed=check['observed'],
                                             status=check['status']))
    return results


def report(rules, build, roadmap):
    """Build deterministic, bounded pairs using the existing host rule evaluators.

    A pair varies one coordinate of one applicable witness; it does not
    imply the rest of the camera configuration is compatible. Peer evidence
    is compare-only. No current source supplies a reviewed exact native
    premise/output join for these pairs.
    """
    require(build in behavior.BUILDS, 'unsupported build')
    require(isinstance(roadmap, dict) and roadmap.get('coverage', {}).get('build') == build,
            'missing or wrong roadmap build')
    active = {rid: rule for rid, rule in rules.items() if build in rule['targets']}
    links = roadmap['active_rule_comparisons']
    confirmed = exact_joins(active, build, links)
    outcomes = witness_outcomes(roadmap)
    pins = defaultdict(list)
    for pin in roadmap['pinned_comparisons']:
        pins[pin['rule']].append(pin)
    priorities = {rid: 1 for rid in links}
    for task in roadmap['priorities']:
        if task['priority'] <= 1:
            for rid in task.get('rules', ()):
                priorities[rid] = min(task['priority'], priorities.get(rid, 1))
    topics = {rid: topic(rule) for rid, rule in active.items()}
    for rid in active.keys() & links.keys():
        if not topics[rid]:
            topics[rid] = 'related'
    frames = [dict(size=str(row['height']), fps=str(row['nominal_fps']),
                   slow='on' if row['slow_factor'] else 'off')
              for row in behavior.read('menu.json')['movie_frame_size_rate']['rows']]
    domains = defaultdict(set)
    for rule in active.values():
        for key, values in rule['when'].items():
            domains[key].update(behavior.choices(values))
    for key, values in COMPLEMENTS.items():
        domains[key].update(values)
    for frame in frames:
        for key, value in frame.items():
            domains[key].add(value)

    witnesses = {}
    skipped = defaultdict(list)
    for rule, state, expected in behavior.checks(active, build):
        rid = rule['id']
        if not topics[rid] or rid in witnesses or not expected or not legal_frame(state, frames):
            continue
        require(behavior.matches(rule, state, build), 'missing positive predicate: ' + rid)
        witnesses[rid] = state

    def snapshot(rule, state):
        result = reconcile_effective(rules, dict(state), build)
        return dict(inputs=state, effective_inputs=result['inputs'],
                    outputs=projection(rule, result), forced=result.get('forced', {}),
                    withdrawn=result.get('withdrawn', {}), unresolved=result.get('unresolved', []),
                    withheld=result.get('withheld', {}),
                    withheld_indicators=result.get('withheld_indicators', {}),
                    combination=result['effects'].get('combination'))

    rows = []
    unresolved = []
    def rank(rid):
        return priorities.get(rid, 2), rid not in links, rid

    for rid in sorted(active, key=rank):
        rule = active[rid]
        if not topics[rid]:
            skipped['outside_focus'].append(rid)
            continue
        if rid not in witnesses:
            skipped['no_legal_frame_witness'].append(rid)
            continue
        state = witnesses[rid]
        baseline = snapshot(rule, state)
        peers = [dict(link, scope='compare_only') for link in links.get(rid, [])]
        if not any(field['attributed'] for field in baseline['outputs'].values()):
            unresolved.append(dict(rule=rid, reason='effective_baseline_withheld'))
        controls = []
        for field in sorted(state):
            missing = {key: value for key, value in state.items() if key != field}
            require(not behavior.matches(rule, missing, build), 'missing premise still matches: ' + rid)
            candidate = None
            accepted = set(behavior.choices(rule['when'][field]))
            # Prefer a boundary. If the rule spans the entire documented
            # domain (e.g. MOV/MP4 codec), test invariance instead.
            outside = sorted(domains[field] - accepted)
            if field in ('pc_request', 'photo_picture_control'):
                # Contrast the two ordinary presets before crossing into a
                # creative/custom category with other constraints.
                other_pc = {'standard': 'neutral', 'neutral': 'standard'}.get(state[field])
                if other_pc in outside:
                    outside.remove(other_pc)
                    outside.insert(0, other_pc)
            if field == 'state' and 'idle' in outside:
                outside.remove('idle')
                outside.insert(0, 'idle')
            inside = sorted(accepted - {state[field]})
            for value in outside + inside:
                other = dict(state, **{field: value})
                if not legal_frame(other, frames):
                    continue
                contrast = snapshot(rule, other)
                if (contrast['combination'] != 'blocked'
                        and contrast['effective_inputs'].get(field) == value):
                    candidate = contrast
                    break
            if candidate is None:
                unresolved.append(dict(rule=rid, field=field, reason='no_legal_single_delta'))
            premise_retained = candidate['inputs'][field] in accepted if candidate else None
            changes = None
            if candidate:
                a, b = baseline['effective_inputs'], candidate['effective_inputs']
                changes = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
            controls.append(dict(field=field, missing=snapshot(rule, missing), alternative=candidate,
                                 effective_changes=changes,
                                 alternative_retains_premise=premise_retained))
        rows.append(dict(rule=rid, topic=topics[rid], priority=priorities.get(rid, 2),
                         source=rule['source'], urls=rule['urls'], peers=peers,
                         pinned_peers=pins.get(rid, []), witnesses=outcomes.get(rid, []),
                         baseline_blocked=baseline['combination'] == 'blocked',
                         baseline=baseline, controls=controls))

    # Neither a graph run status nor the user-supplied roadmap "witnesses"
    # has the exact original-input, output and provenance contract needed
    # to confirm a documentary rule. The current reviewed set is empty.
    return dict(build=build, status='PASS', scope='documentary host control, offline',
                coverage=dict(documented=len(active), mapped=len(active.keys() & links.keys()),
                              execution_confirmed=len(confirmed), selected=len(rows),
                              witness_rules_by_status={status: sum(any(v['status'] == status for v in group)
                                                                   for group in outcomes.values())
                                                       for status in ('PASS', 'FAIL', 'BLOCKED')},
                              pinned_rules=len(pins), blocked_baselines=sum(r['baseline_blocked'] for r in rows),
                              indirect_contrasts=sum(len(c['effective_changes'] or []) > 1
                                                     for r in rows for c in r['controls']),
                              legal_alternatives=sum(control['alternative'] is not None
                                                     for row in rows for control in row['controls']),
                              missing_premise_controls=sum(len(row['controls']) for row in rows),
                              topics=dict(Counter(row['topic'] for row in rows))),
                peer_scope=roadmap['firmware_evidence'], execution_confirmed_rules=confirmed,
                transport_cases=list(transport_cases(rules, build)), witness_outcomes=outcomes,
                coverage_limits=[
                    'A pair tests one typed coordinate, not whole-camera compatibility.',
                    'A missing premise is not a denial; another rule may still supply the effect.',
                    'Compare-only mappings and matching model observations do not confirm native execution.',
                    'Only an independently reviewed, build-specific exact join can confirm a rule.',
                ],
                rows=rows, unresolved=unresolved,
                skipped=[dict(reason=reason, rules=ids) for reason, ids in sorted(skipped.items())])


# Pin only the comparative findings, not copies of other branches' analyzers.
# These are explicit semantic joins; never infer equivalence from similar text.
UPSTREAM = {
    'profile-state': {
        'profile-publish': ['hdmi.menu', 'hdmi.log'],
        'profile-insufficient': ['hdmi.sink'],
        'profile-guest': ['hdmi.log', 'movie.start'],
    },
    'display-notice': {
        'display-alone': ['hdmi.depth'],
        'display-fallback': ['hdmi.log', 'hdmi.menu'],
    },
    'observer-phase': {
        'observer-watch': ['movie.codec', 'movie.fps-25'],
        'observer-older': ['movie.codec', 'movie.fps-25'],
        'observer-clock': ['movie.fps-25'],
    },
    'hdmi-hpd': {
        'hdmi-hpd-only': ['hdmi.sink'],
        'hdmi-wait': ['hdmi.sink', 'hdmi.log'],
    },
}


def pin_cards(commit):
    """Refresh from a local full Git object, never fetch or run foreign code."""
    import re
    import subprocess
    from tempfile import TemporaryDirectory
    import research_graph as graph

    require(re.fullmatch('[a-f0-9]{40}', commit), 'expected a full local commit')
    versions = json.loads((graph.ROOT / graph.MANIFEST).read_text())['versions']
    peers = []
    with TemporaryDirectory() as folder:
        for name, joins in UPSTREAM.items():
            card = f'docs/experiments/avc-{name}.md'
            content = subprocess.check_output(['git', 'show', commit + ':' + card], cwd=graph.ROOT)
            copy = Path(folder) / 'card.md'
            copy.write_bytes(content)
            anchors, records = graph.read_card(copy)
            for key, rules in joins.items():
                peer = 'claim.avc-' + key
                (exp, node), = [(exp, n) for exp in records for n in exp['nodes'] if n['id'] == peer]
                runs = graph.resolve_runs(exp['runs'], versions)
                anchor = node.get('anchor', exp['anchor'])
                require(anchors[anchor] == 1, 'missing pinned anchor')
                peers.append(dict(peer=peer, card=card, anchor=anchor, sha256=sha256(content).hexdigest(),
                                  label=node['label'], hypothesis=node['hypothesis'], evidence=node['evidence'],
                                  builds={b: runs[b]['status'] for b in node.get('builds', runs)}, rules=rules))
    return dict(commit=commit, peers=peers)


def comparisons(rules, build):
    records = behavior.read('peers.json')
    for node in records['peers']:
        if build not in node['builds']:
            continue
        url = ('https://github.com/Findefor/Z6ModKit/blob/' + records['commit'] + '/' +
               node['card'] + '#' + node['anchor'])
        for rid in node['rules']:
            require(rid in rules, 'unknown comparison rule: ' + rid)
            if build in rules[rid]['targets']:
                yield dict(rule=rid, scope='pinned_comparison_only', source=url, run=node['builds'][build],
                           **{key: node[key] for key in ('peer', 'label', 'hypothesis', 'evidence')})


def transport_cases(rules, build):
    """Project the existing HDMI matrix onto the reviewed saved-input adapter."""
    rows = [row for row in behavior.matrix(rules, build) if row['fps'] == '30']
    menu = behavior.read('menu.json')['movie_frame_size_rate']['rows']
    sizes = {str(r['height']) for r in menu if r['nominal_fps'] == 30 and not r['slow_factor']}
    cases = {}
    for row in rows:
        require(row['size'] in sizes and not row['conflicts'], 'unreviewed 30p selection')
        key = ({'1080': 1, '2160': 2}[row['size']], {'10': 0, '8': 1}[row['depth']], row['tone'])
        require(key not in cases, 'duplicate saved contrast')
        cases[key] = row
    require(len(cases) == 12, 'incomplete saved contrasts')
    for key in sorted(cases, key=lambda k: (k[0], k[1], ('off','nlog','hlg').index(k[2]))):
        control = cases[key]
        yield dict(request=list(key), scenario=control, peer='claim.nikon-matrix',
                   menu_negative=control['combination'] == 'blocked',
                   recording_verdict='unresolved_without_matched_medium_and_link')
