"""Offline Nikon Z6 II documentation queries. Never negotiate a device or infer permission."""
import argparse
from collections import defaultdict
import hashlib
from itertools import product
import json
from pathlib import Path
import re
import sys

import research_graph as graph

DATA = graph.ROOT / 'docs/nikon'
BUILDS = ('C1.70', 'C1.62')
HDMI = '11_connecting_to_computers_and_hdmi_devices_02.html'
RU = 'connecting_to_hdmi_devices_244.html'
PARALLEL = {'output_range': 'advanced', 'caution_hdmi_output': 'no_hdmi_output',
            'caution_10_bit_selected_for_output_data_depth': '10_bit_selected_for_output_data_depth',
            'hlg_output': 'hlg_output', 'caution_zoom': 'zoom'}


def read(name):
    return json.loads((DATA / name).read_text(encoding='utf-8'), object_pairs_hook=graph.unique_keys)


def inventory(root):
    """Fingerprint local snapshots. No download, prose or machine paths in the index."""
    result = {}
    for lang in ('en', 'ru'):
        pages = {p.name: p for p in (root/lang).glob('*.html')}
        graph.require('index.html' in pages, 'missing index: ' + lang)
        for name, path in sorted(pages.items()):
            raw = path.read_bytes()
            text = raw.decode('utf-8-sig')
            code = re.search(r'<!--\s*(6M[A-Za-z0-9_-]+)\s*-->', text)
            graph.require('<h1' in text and f'<html lang="{lang}' in text and code,
                          'not a manual page: ' + name)
            links = set(re.findall(r'href="(?:\./)?([\w-]+\.html)(?:#[^"]*)?"', text))
            graph.require(links <= pages.keys(), f'{name}: missing {sorted(links-pages.keys())}')
            body = re.split(r'id="questionnaire"|</main>|<footer', text.split('<h1', 1)[1])[0]
            anchors = sorted(set(re.findall(r'\bid="([^"]+)"', body)))
            result[lang+'/'+name] = dict(sha256=hashlib.sha256(raw).hexdigest(),
                                         edition=code[1], anchors=anchors)
    return result


def choices(value):
    return value if isinstance(value, list) else [value]


def resolve(meta, pages, rule):
    page, section = rule['source'].split('#', 1)
    graph.string(section)
    if page in meta['external']:
        url = meta['external'][page]['url']
        return [url + ('#' + section if section.startswith('page=') else '')]
    graph.require(section in pages['en/'+page]['anchors'], 'unknown anchor: ' + rule['source'])
    urls = [meta['manual']+'en/'+rule['source']]
    if page == HDMI:
        anchor = PARALLEL[section]
        graph.require(anchor in pages['ru/'+RU]['anchors'], 'missing Russian section')
        urls.append(meta['manual']+'ru/'+RU+'#'+anchor)
    return urls


def load():
    meta, pages = read('sources.json'), read('manual.json')
    graph.require(meta['model'] == 'Z6 II' and meta['targets'] == list(BUILDS)
                  and meta['evidence'] == 'documented', 'invalid scope')
    rules = {}
    for name in meta['files']:
        for rule in graph.array(read(name)):
            graph.fields(rule, ('id', 'source', 'when', 'then'), ('since',))
            rid = graph.string(rule['id'])
            graph.require(rid not in rules, 'duplicate rule: ' + rid)
            for part in ('when', 'then'):
                block = rule[part]
                graph.require(isinstance(block, dict) and block, 'empty ' + rid)
                for key, value in block.items():
                    graph.require(re.fullmatch('[a-z][a-z0-9_]*', key), 'invalid field: '+key)
                    vals = choices(value)
                    graph.require(vals and len(set(vals)) == len(vals) and
                                  (part == 'when' or isinstance(value, str)), 'bad domain: '+rid)
                    for item in vals:
                        graph.string(item)
            since = rule.get('since', 'C0.00')
            graph.require(re.fullmatch(r'C1\.\d{2}', since) or 'since' not in rule, rid)
            targets = [b for b in BUILDS if b >= since]
            graph.require(targets, rid + ': out of scope')
            rules[rid] = dict(rule, model=meta['model'], targets=targets,
                              evidence=meta['evidence'], urls=resolve(meta, pages, rule))
    return rules


def matches(rule, state, build):
    return build in rule['targets'] and all(state.get(k) in choices(v)
                                            for k, v in rule['when'].items())


def evaluate(rules, state, build):
    """One simultaneous step: a consequence never silently becomes another premise."""
    graph.require(build in BUILDS, 'unsupported build')
    outputs = defaultdict(lambda: defaultdict(list))
    for rule in rules.values():
        if matches(rule, state, build):
            for key, val in rule['then'].items():
                outputs[key][val].append(rule['id'])
    return dict(build=build, inputs=state, evidence='documented',
                effects={k: next(iter(v)) for k, v in outputs.items() if len(v) == 1},
                conflicts={k: v for k, v in outputs.items() if len(v) > 1}, reasons=outputs)


def matrix(rules, build):
    # Scenarios, not observed signals. Never assume a selected tone was applied.
    for size, fps, depth, tone in product(('1080', '2160'), ('24','25','30','50','60'),
                                           ('8', '10'), ('off','nlog','hlg')):
        state = dict(mode='movie', size=size, fps=fps, slow='off', depth=depth, tone=tone,
                     hdmi='active', sink_10bit='yes', preselected='yes', pc_request='standard')
        result = evaluate(rules, state, build)
        v = result['effects']
        yield dict(build=build, **state, combination=v.get('combination','unknown'),
                   card_movie=v.get('card_movie','unknown'), pc_applied=v.get('pc_applied','unknown'),
                   conflicts=result['conflicts'], rules=sorted({r for m in result['reasons'].values()
                                                               for ids in m.values() for r in ids}))


def checks(rules, build):
    """Generate bounded positive, missing-premise and out-of-domain witnesses per rule."""
    for r in rules.values():
        for vals in product(*(choices(v) for v in r['when'].values())):
            state = dict(zip(r['when'], vals))
            yield r, state, build in r['targets']
            for key in state:
                yield r, {k:v for k,v in state.items() if k != key}, False
                yield r, dict(state, **{key:'__outside__'}), False


def verify(rules, build):
    count = 0
    for r, state, expected in checks(rules, build):
        graph.require(matches(r, state, build) == expected, r['id'] + ': match failed')
        if expected:
            view = evaluate(rules, state, build)
            for k, v in r['then'].items():
                graph.require(r['id'] in view['reasons'][k][v], r['id'] + ': lost effect')
        count += 1
    return dict(build=build, host_checks=count, status='PASS',
                rules=sum(build in rule['targets'] for rule in rules.values()))


def capture_matrix(rules, build):
    """Use Nikon rows, not a Cartesian product of impossible sizes and rates."""
    for row in read('menu.json')['movie_frame_size_rate']['rows']:
        for area, quality, lens in product(('fx', 'dx'), ('high', 'normal'), ('fx', 'dx')):
            state = dict(size=str(row['height']), fps=str(row['nominal_fps']),
                         slow='on' if row['slow_factor'] else 'off', area=area,
                         quality=quality, lens=lens, mode='movie')
            result = evaluate(rules, state, build)
            e = result['effects']
            wrong = [k for k in ('area', 'quality') if e.get('fixed_'+k, state[k]) != state[k]]
            # Do not advertise physical crop/bitrate of a rejected request.
            verdict = ('blocked' if e.get('combination') == 'blocked' else
                       'forced' if wrong else 'no_known_exclusion')
            if wrong or verdict == 'blocked':
                for field in ('nominal_width_mm', 'nominal_height_mm', 'max_mbps'):
                    e.pop(field, None)
            yield dict(inputs=state, status=verdict, forced=wrong, constraints=e,
                       conflicts=result['conflicts'])


def collisions(rules, build):
    """Minimal intersecting premises with incompatible conclusions (candidate, not fact)."""
    by_output = defaultdict(list)
    for rule in rules.values():
        if build not in rule['targets']:
            continue
        for key, value in rule['then'].items():
            for old in by_output[key]:
                if old['then'][key] == value:
                    continue
                a, b = old['when'], rule['when']
                overlap = {k: sorted(set(choices(a[k])) & set(choices(b[k]))) for k in a.keys() & b.keys()}
                if all(overlap.values()):
                    case = {k: choices(v)[0] for k, v in {**a, **b, **overlap}.items()}
                    yield dict(kind='check_overlap', field=key, inputs=case, rules=[old['id'],rule['id']])
            by_output[key].append(rule)


def catalog():
    m = read('menu.json')
    pages, meta = read('manual.json'), read('sources.json')
    graph.require(not m['missing_pages'] and m['model'] == meta['model'], 'incomplete menu')
    ids = {}
    for locale, entries in m['settings'].items():
        for item in entries:
            key = item['id']
            graph.require(key not in ids and key.startswith(locale+'.'), 'duplicate setting '+key)
            ids[key] = dict(item, defaults=[], domains=[])
        for row in m['defaults'][locale]:
            if row.get('setting'):
                item = ids[row['setting']]
                graph.require(row['group'] == item['group'], 'wrong defaults group')
                if row.get('applies_to') != 'Z7 II only':
                    item['defaults'].append(row)
    for domain in read('domains.json'):
        graph.fields(domain, ('setting', 'parameter', 'source', 'scope'), ('range','values','kind','input','mapping'))
        graph.require(len(domain.keys() & {'range','values','kind'}) == 1, 'expected one domain type')
        if 'kind' in domain:
            graph.require(domain['kind'] in ('action','editor','display','selector'), 'bad parameter kind')
        elif 'range' in domain:
            lo, hi = domain['range']
            graph.require(type(lo) in (int,float) and type(hi) in (int,float) and lo <= hi, 'invalid range')
        else:
            values = graph.array(domain['values'])
            graph.require(values and len(values) == len(set(values)), 'invalid domain')
        ids[domain['setting']]['domains'].append(dict(domain, urls=resolve(meta, pages, domain)))
    return ids


def tasks(rules, build):
    yield from collisions(rules, build)
    for r in matrix(rules, build):
        if r['depth'] != '10':
            continue
        scenario = {k:r[k] for k in ('depth','size','fps','tone','pc_request','hdmi','preselected')}
        if r['tone'] == 'off' and r['card_movie'] == 'unknown':
            yield dict(kind='trace_card_admission_and_effective_pc', inputs=scenario,
                       focus='question.nikon-standard', rules=r['rules'])
        if 'hdmi.high-setting' in r['rules'] and any(k.startswith('hdmi.ten-') for k in r['rules']):
            yield dict(kind='resolve_menu_vs_wire_resolution', inputs=scenario, rules=r['rules'])
    for ident, record in catalog().items():
        for d in record['domains']:
            if d.get('kind') in ('selector','editor'):
                yield dict(kind='review_unbounded_parameter', setting=ident,
                           parameter=d['parameter'], source=d['source'])
        if ident.startswith('en.') and not record['domains'] and not record['option_tokens']:
            yield dict(kind='classify_action_or_extract_domain', setting=ident, source=record['source'])
    if 'hdmi.depth' in rules and 'hdmi.fhd-vr' in rules:
        yield dict(kind='resolve_fhd_evr_scope', rules=['hdmi.depth','hdmi.fhd-vr'])
    for focus in ['gyro_sample_provenance', 'sensor_row_readout', 'sdk_movie_commands']:
        yield dict(kind='missing_evidence', field=focus)


def relations(rules, build):
    # Reuse the repository graph IDs; these joins are research questions, not evidence edges.
    knowledge = graph.Graph(graph.ROOT)
    links = {
        'hdmi.menu': ['claim.nikon-fhd'],
        'hdmi.depth': ['condition.nikon-fhd'],
        'hdmi.uhd': ['question.nikon-standard'],
        'hdmi.no-card': ['question.nikon-standard'],
        'hdmi.log': ['question.nikon-standard', 'claim.avc-w8-selector-zero'],
        'nlog.record': ['question.nikon-standard', 'question.tone-to-card-generation'],
        'nlog.restrictions': ['claim.mipu-tone-bank0-pixels'],
        'movie.start': ['claim.avc-w8-full-start'],
        'movie.stop': ['claim.avc-w8-full-closure'],
        'movie.codec': ['claim.avc-w8-source', 'claim.avc-w8-fresh'],
        'raw.output': ['question.frontend-slot-owner'],
    }
    for key, peers in links.items():
        graph.require(key in rules, 'unknown rule '+key)
        for focus in peers:
            graph.require(build in knowledge.nodes[focus]['runs'], 'missing evidence ' + focus)
    for rid, rule in rules.items():
        if build not in rule['targets']:
            continue
        for field, value in rule['when'].items():
            for choice in choices(value):
                yield [field+'='+choice, 'premise_of', rid]
        for field, value in rule['then'].items():
            yield [rid, 'consequence', field+'='+value]
        yield [rid, 'documented_at', rule['source']]
        if 'next_state' in rule['then']:
            yield ['state='+rule['when']['state'], rid, 'state='+rule['then']['next_state']]
        for peer in links.get(rid, []):
            yield [rid, 'compare_only', peer]
    for ident, record in catalog().items():
        yield [ident, 'described_at', record['source']]
        for domain in record['domains']:
            yield [ident, 'parameter', domain['parameter']]
            if 'input' in domain:
                yield [domain['parameter'], 'binds_to', domain['input']]
        for url in record['parameter_refs']:
            yield [ident, 'manual_reference', url]


def external_changes(directory, rules):
    for name, info in read('sources.json')['external'].items():
        suffix = '.pdf' if info['url'].endswith('.pdf') else '.html'
        path = directory / (name+suffix)
        digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        if digest != info['sha256']:
            yield dict(kind='review_document_change' if digest else 'missing_snapshot',
                       source=name, before=info['sha256'], after=digest,
                       rules=[r['id'] for r in rules.values() if r['source'].startswith(name+'#')])


def changes(root, rules):
    before, after = read('manual.json'), inventory(root)
    for path in sorted(before.keys() | after.keys()):
        if before.get(path) == after.get(path):
            continue
        impacted = [k for k, r in rules.items() if any(
            url.split('#')[0].endswith('/'+path) for url in r['urls'])]
        yield dict(kind='review_document_change', page=path, rules=impacted,
                   before=before.get(path, {}).get('sha256'), after=after.get(path, {}).get('sha256'),
                   regenerate='nikon_menu.py' if any(s in path for s in ('menu','msm_','psm_','csm','sum_','pbm_','rtm_','firmware')) else None)


def replay_cases(rules, build, rows):
    """Compare separately supplied, normalized observations; never assume missing output means off."""
    for case in graph.array(rows):
        graph.fields(case, ('id','build','inputs','observed','provenance'))
        graph.string(case['id'])
        graph.string(case['provenance'])
        graph.require(case['build'] == build, 'wrong witness build')
        graph.require(isinstance(case['observed'], dict) and isinstance(case['inputs'], dict),
                      'invalid observation')
        result = transition(rules, case['inputs'], build)
        checks = {}
        for field in sorted(result['reasons'].keys() | case['observed'].keys()):
            expected = result['effects'].get(field)
            actual = case['observed'].get(field)
            status = ('BLOCKED' if expected is None or actual is None else
                      'PASS' if expected == actual else 'FAIL')
            checks[field] = dict(expected=expected, observed=actual, status=status,
                                 rules=result['reasons'].get(field, {}))
        yield dict(id=case['id'], build=build, provenance=case['provenance'], checks=checks,
                   tasks=[dict(kind='reconcile' if v['status']=='FAIL' else 'supply_missing_side',
                               field=k, inputs=case['inputs']) for k,v in checks.items() if v['status']!='PASS'])


def scan(root, pages, rules):
    """Local-only review queue, not evidence. Keep whole sections available to reviewers."""
    from nikon_menu import parse
    markers = {'en': r'\b(if|when|only|except|unless|cannot|disabled|unavailable|automatically|not available|not supported|not apply|will end|fixed at|limited to)\b',
               'ru': r'\b(если|когда|только|кроме|нельзя|автоматически|будет завершена|недоступ\w*|отключ\w*|не поддерж\w*)\b'}
    for rel, page in pages.items():
        path = root / rel
        raw = path.read_bytes()
        graph.require(hashlib.sha256(raw).hexdigest() == page['sha256'], 'review changes first: '+rel)
        lang, name = rel.split('/')
        body = re.split(r'id="questionnaire"|</main>|<footer', raw.decode('utf-8-sig').split('<h1', 1)[1])[0]
        anchor = ''
        terms = re.compile(markers[lang], re.I)
        for node in parse('<h1'+body).nodes():
            if node.attrs.get('id') in page['anchors']:
                anchor = node.attrs['id']
            if node.tag not in ('p','li','td') or next(node.nodes('p','li','td'), None):
                continue
            text = node.text()
            if not terms.search(text):
                continue
            source = name + ('#'+anchor if anchor else '')
            yield dict(kind='review_candidate', locale=lang, source=source,
                       section_rules=[r['id'] for r in rules.values() if lang=='en' and r['source']==source],
                       digest=hashlib.sha256(text.encode()).hexdigest())


def coverage(rules, build):
    pages, m, settings = read('manual.json'), read('menu.json'), catalog()
    active = [r for r in rules.values() if build in r['targets']]
    sources = {r['source'].split('#')[0] for r in active}
    report = dict(build=build, rules=len(active), indexed_pages=len(pages),
                  en_pages_with_direct_rule=len([p for p in sources if 'en/'+p in pages]),
                  overlays=[o for o in m['firmware_overlay'] if o['introduced'] <= build],
                  locales={})
    for lang in ('en','ru'):
        items = [i for i in settings.values() if i['id'].startswith(lang+'.')]
        report['locales'][lang] = dict(pages=sum(k.startswith(lang+'/') for k in pages),
            settings=len(items), option_token_pages=sum(bool(i['option_tokens']) for i in items),
            default_rows=len(m['defaults'][lang]),
            unmatched=sum(not r.get('setting') for r in m['defaults'][lang]),
            other_model=sum(r.get('applies_to')=='Z7 II only' for r in m['defaults'][lang]),
            explicit_domains=sum(any('kind' not in d for d in i['domains']) for i in items))
    return report


def bind_parameters(rules, state):
    """Expand unambiguous menu tokens. Never convert requested values into observed state."""
    fields = {k for rule in rules.values() for k in rule['when']} | {'pc_request','target'}
    domains = {d['parameter']:d for d in read('domains.json') if 'kind' not in d}
    graph.require(state and all(isinstance(v,str) and v for v in state.values()),
                  'missing input or empty value')
    bound, unmodeled = {}, {}

    def put(key, value):
        graph.require(key not in bound or bound[key] == value, 'inconsistent field: '+key)
        bound[key] = value

    for key, value in state.items():
        if key in fields:
            put(key, value)
            continue
        graph.require(key in domains, 'unknown input: '+key)
        domain = domains[key]
        if 'values' in domain:
            graph.require(value in domain['values'], 'unlisted token: '+key+'='+value)
        else:
            lo, hi = domain['range']
            graph.require(lo <= float(value) <= hi, 'outside documented bounds: '+key)
        if key == 'frame_mode':
            mode, _, factor = value.partition('_x')
            size, fps = mode.split('p')
            put('size', size)
            put('fps', fps)
            put('slow', 'on' if factor else 'off')
        elif key == 'photo_quality':
            quality = 'nef_jpeg' if value.startswith('nef_jpeg') else value.split('_')[0]
            put('photo_image_quality', quality)
            if quality == 'nef':
                put('photo_image_format','nef')
        elif 'input' in domain:
            put(domain['input'], domain.get('mapping', {}).get(value, value))
        else:
            unmodeled[key] = value
    return bound, unmodeled


def transition(rules, state, build):
    state, unmodeled = bind_parameters(rules, state)
    graph.require(state.get('target') in (None, 'external', 'card'), 'unknown recording target')
    result = evaluate(rules, state, build)
    if unmodeled:
        result['unmodeled_parameters'] = unmodeled
    effects = result['effects']
    # Ready is a caller premise, not a conclusion about media or HDMI negotiation.
    if effects.get('next_state') != 'recording':
        return result
    blockers = [k for k in ('start_recording','combination') if effects.get(k)=='blocked']
    unresolved = []
    # Diagnostics can defeat the supplied readiness premise without establishing
    # a new camera rule (a second card or an external power source may exist).
    if effects.get('camera_operation_before_cooling') == 'blocked':
        blockers.append('camera_operation_before_cooling')
    if effects.get('camera_recharge_error') == 'shown' or state.get('power_switch') == 'off':
        unresolved.append('operating_power')
    if state.get('target') != 'external' and state.get('state') != 'recording':
        for field in ('camera_no_card_error','camera_card_format_error','camera_card_locked_error'):
            if effects.get(field) == 'shown':
                unresolved.append(field)
        if state.get('card_write_protection') == 'on':
            unresolved.append('destination_writable')
        if effects.get('card_movie') == 'blocked':
            blockers.append('card_movie')
    if state.get('state') == 'recording':
        if state.get('event') == 'still_captured' and effects.get('movie_stills') == 'blocked':
            unresolved.append('inconsistent_still_event')
    elif state.get('target') == 'external':
        for key in ('hdmi_available','nlog_recording','signal_10bit'):
            if effects.get(key) in ('no','blocked') and (key!='nlog_recording' or state.get('tone')=='nlog'):
                blockers.append(key)
        # A camera command, even when enabled, is not recorder readback.
        unresolved.append('external_recorder_confirmation')
    elif state.get('target') == 'card':
        if state.get('cards') == 'none':
            blockers.append('missing_target_card')
        if state.get('hdmi') == 'active':
            unresolved.append('joint_card_admission')
        elif state.get('tone') in ('nlog','hlg') or state.get('depth') == '10':
            unresolved.append('effective_hdmi_state')
    elif state.get('hdmi') == 'active' or state.get('cards') == 'none':
        unresolved.append('recording_target')
    if blockers or unresolved:
        result['blocked_by' if blockers else 'unresolved'] = blockers or unresolved
        result['withheld'] = result['reasons'].pop('next_state')
        del effects['next_state']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['snapshot','changes','check','query','matrix','capture',
                                            'rules','tasks','graph','cases','compare','settings','scan','coverage','step'])
    parser.add_argument('inputs', nargs='*', metavar='field=value')
    parser.add_argument('--build', choices=BUILDS, default=BUILDS[0])
    parser.add_argument('--root', type=Path, default=Path('work/nikon'))
    parser.add_argument('--observations', type=Path)
    parser.add_argument('--external', type=Path, help='optional local secondary snapshot directory')
    args = parser.parse_intermixed_args()
    if args.inputs and args.action not in ('query','step'):
        parser.error('field=value arguments only apply to query or step')
    action, build = args.action, args.build
    if action == 'snapshot':
        return inventory(args.root)
    rules = load()
    if action == 'scan':
        return list(scan(args.root, read('manual.json'), rules))
    if action == 'coverage':
        return coverage(rules, build)
    if action == 'changes':
        delta = list(changes(args.root, rules))
        if args.external:
            delta.extend(external_changes(args.external, rules))
        return delta
    if action == 'settings':
        return dict(baseline=catalog(), overlays=coverage(rules,build)['overlays'])
    if action == 'capture':
        return list(capture_matrix(rules, build))
    if action == 'tasks':
        return list(tasks(rules, build))
    if action == 'graph':
        return list(relations(rules, build))
    if action == 'cases':
        return [dict(rule=r['id'], inputs=state, should_match=expected,
                     expected=r['then'] if expected else {}) for r,state,expected in checks(rules,build)]
    if action == 'compare':
        if not args.observations:
            parser.error('compare needs --observations FILE')
        return list(replay_cases(rules, build, json.loads(
            args.observations.read_text(encoding='utf-8'), object_pairs_hook=graph.unique_keys)))
    if action == 'check':
        catalog()
        list(relations(rules, build))
        return verify(rules, build)
    if action == 'matrix':
        return list(matrix(rules, build))
    if action == 'rules':
        return {k:v for k,v in rules.items() if build in v['targets']}
    state = graph.unique_keys(x.split('=', 1) for x in args.inputs)
    return transition(rules, state, build)


if __name__ == '__main__':
    try:
        print(json.dumps(main(), indent=2, ensure_ascii=False))
    except (ValueError, KeyError, OSError, TypeError) as error:
        sys.exit(f'nikon behavior: {error}')
