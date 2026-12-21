"""Offline Nikon Z6 II documentation queries. Never negotiate a device or infer permission."""
import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import product
import json
from pathlib import Path
import re
import sys

import research_graph as graph
from nikon_menu import HEAD, Node, parse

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


PC_ANCHORS = {
    '07_the_i_menu_02.html#photo_set_picture_control': 'still_images_34.html#set_picture_control',
    '07_the_i_menu_02.html#picture_control_settings': 'still_images_34.html#picture_control_settings',
    '07_the_i_menu_03.html#movie_set_picture_control': 'movies_35.html#set_picture_control',
}


def resolve(meta, pages, rule):
    page, _, section = rule['source'].partition('#')
    if not section and not _:
        graph.require('en/'+page in pages and not pages['en/'+page]['anchors'], 'expected section')
        return [meta['manual']+'en/'+page]
    graph.string(section)
    if page in meta['external']:
        url = meta['external'][page]['url']
        return [url + ('#' + section if section.startswith('page=') else '')]
    graph.require(section in pages['en/'+page]['anchors'], 'unknown anchor: ' + rule['source'])
    urls = [meta['manual']+'en/'+rule['source']]
    if rule['source'] in PC_ANCHORS:
        localized = PC_ANCHORS[rule['source']]
        file, anchor = localized.split('#')
        graph.require(anchor in pages['ru/'+file]['anchors'], 'missing Russian Picture Control section')
        urls.append(meta['manual']+'ru/'+localized)
    if page == HDMI and section in PARALLEL:
        anchor = '3840x2160_60p50p' if rule.get('id') == 'hdmi.high-setting' else PARALLEL[section]
        graph.require(anchor in pages['ru/'+RU]['anchors'], 'missing Russian section')
        urls.append(meta['manual']+'ru/'+RU+'#'+anchor)
    return urls


def parallels(meta, pages):
    """Reviewed topic links, not a claim of sentence-level equivalence."""
    links = defaultdict(list)
    for name, peers in meta['parallel_pages'].items():
        en = 'en/'+name
        graph.require(en in pages and peers, 'missing English topic '+en)
        for peer in peers:
            ru = 'ru/'+peer
            graph.require(ru in pages and ru not in links[en], 'bad Russian topic '+ru)
            links[en].append(ru)
            links[ru].append(en)
    return links


def load():
    meta, pages = read('sources.json'), read('manual.json')
    graph.require(meta['model'] == 'Z6 II' and meta['targets'] == list(BUILDS)
                  and meta['evidence'] == 'documented', 'invalid scope')
    topics = parallels(meta, pages)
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
            topic = 'en/'+rule['source'].split('#')[0]
            if topic in topics:
                rules[rid]['parallel_topics'] = [meta['manual']+peer for peer in topics[topic]]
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
    result = dict(build=build, inputs=state, evidence='documented',
                  effects={k: next(iter(v)) for k, v in outputs.items() if len(v) == 1},
                  conflicts={k: v for k, v in outputs.items() if len(v) > 1}, reasons=outputs)
    # The card icon and access lamp describe actual card recording.
    # A self-contradictory observation is not permission, nor a STOP edge.
    exclusions = []
    effects = result['effects']
    if state.get('cards') == 'none' or effects.get('camera_no_card_error') == 'shown':
        exclusions.append('missing_target_card')
    if effects.get('card_movie') == 'blocked':
        exclusions.append('card_movie')
    if exclusions:
        for field in ('movie_recording_indicator', 'movie_card_time_remaining', 'movie_card_access_lamp'):
            if field in effects:
                del effects[field]
                result.setdefault('withheld_indicators', {})[field] = dict(
                    blocked_by=exclusions, reasons=outputs.pop(field))
    return result


def matrix(rules, build):
    # Scenarios, not observed signals. Never assume a selected tone was applied.
    knowledge = graph.Graph(graph.ROOT)
    for size, fps, depth, tone in product(('1080', '2160'), ('24','25','30','50','60'),
                                           ('8', '10'), ('off','nlog','hlg')):
        state = dict(mode='movie', size=size, fps=fps, slow='off', depth=depth, tone=tone,
                     hdmi='active', sink_10bit='yes', preselected='yes', pc_request='standard')
        result = evaluate(rules, state, build)
        v = result['effects']
        # A modeled counterexample is neither a manual effect nor physical permission.
        compare = []
        if (size, fps, tone) == ('1080', '30', 'off'):
            if depth == '10':
                compare = ['claim.nikon-late-retain', 'claim.nikon-late-hold']
            elif build == 'C1.70':
                compare = ['claim.nikon-late-eight']
            compare.append('claim.nikon-late-simultaneous')
            # Sibling PRs may be absent. These are comparison hooks only.
            peers = ['claim.nikon-precision-stores']
            if depth == '10':
                peers.extend(['claim.nikon-lineage-decoded', 'claim.nikon-lineage-single',
                              'claim.nikon-pcm-simultaneous-tail', 'claim.nikon-hold-drain'])
            compare.extend(p for p in peers if p in knowledge.nodes and build in knowledge.nodes[p]['runs'])
        yield dict(build=build, **state, combination=v.get('combination','unknown'),
                   card_movie=v.get('card_movie','unknown'), pc_applied=v.get('pc_applied','unknown'),
                   model_compare_only=compare,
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
    from nikon_sequence import sequence_cases
    temporal = Counter(row['kind'] for row in sequence_cases(rules, build))
    return dict(build=build, host_checks=count, sequence_cases=temporal, status='PASS',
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
        graph.fields(domain, ('setting', 'parameter', 'source', 'scope'), ('range','values','kind','input','mapping','review'))
        graph.require(len(domain.keys() & {'range','values','kind'}) == 1, 'expected one domain type')
        if 'kind' in domain:
            graph.require(domain['kind'] in ('action','editor','display','selector'), 'bad parameter kind')
        elif 'range' in domain:
            lo, hi = domain['range']
            graph.require(type(lo) in (int,float) and type(hi) in (int,float) and lo <= hi, 'invalid range')
        else:
            values = graph.array(domain['values'])
            graph.require(values and len(values) == len(set(values)), 'invalid domain')
        urls = resolve(meta, pages, domain)
        if 'review' in domain:
            audit = domain['review']
            graph.require(audit['classification'] in ('enum','text','composite','external',
                                                      'contextual','undocumented'), 'bad parameter audit')
            graph.string(audit['detail'])
            for ref in [audit['evidence_source'], *audit.get('additional_evidence', [])]:
                urls.extend(resolve(meta, pages, dict(source=ref)))
            if audit['classification'] == 'enum':
                graph.require(audit['default'] in domain['values'], 'unknown default: '+domain['parameter'])
        ids[domain['setting']]['domains'].append(dict(domain, urls=list(dict.fromkeys(urls))))
    return ids


def tasks(rules, build, *, external=None):
    if external is None:
        from nikon_differentials import external_contrasts
        external = external_contrasts(rules, build)
    for row in external:
        yield dict(kind='compare_external_source', external=row['id'],
                   **{key: row[key] for key in ('scope', 'rules', 'focus', 'source', 'license_source',
                                               'focus_source', 'rule_sources', 'evidence',
                                               'evidence_label', 'discriminator')})
    yield from collisions(rules, build)
    for r in matrix(rules, build):
        if r['depth'] != '10':
            continue
        scenario = {k:r[k] for k in ('depth','size','fps','tone','pc_request','hdmi','preselected')}
        if r['tone'] == 'off' and r['card_movie'] == 'unknown':
            if r['fps'] == '30' and r['size'] == '1080' and r['pc_request'] == 'standard':
                yield dict(kind='resolve_cold_hpd_order', inputs=scenario, rules=r['rules'],
                           focus='question.nikon-rec-delivery', basis='claim.nikon-rec-mask',
                           change='trace the key dispatcher at 1 s versus 2 s lever lead; fix HPD, medium and REC',
                           observe=['sink report', 'key delivery', 'cache writer', 'REC condition', 'intent', 'upper request'])
            else:
                yield dict(kind='trace_card_admission_and_effective_pc', inputs=scenario,
                           focus='question.nikon-standard', rules=r['rules'])
        if 'hdmi.high-setting' in r['rules'] and any(k.startswith('hdmi.ten-') for k in r['rules']):
            yield dict(kind='resolve_menu_vs_wire_resolution', inputs=scenario, rules=r['rules'])
    yield dict(kind='resolve_sample_entry_vs_sps', inputs=dict(size='2160', fps='30', depth='8', tone='off'),
               focus='question.nikon-codec-cold-planes', basis='claim.nikon-codec-guest-geometry', rules=['movie.codec'],
               change='check measured UHD Y/C extents and pitch before host replay; keep original SPS as negative',
               observe=['IIP aperture', 'AVC input', 'SPS crop', 'avc1', 'track DAR', 'decoded dimensions'])
    yield dict(kind='resolve_w1_refill_age', inputs=dict(size='1080', fps='30', depth='10', tone='off'),
               focus='question.nikon-w1-age', basis='claim.nikon-fidelity', rules=['movie.codec','movie.fps-30'],
               change='vary only observation of slot programming; hold RAW polarity and REC timing fixed',
               observe=['last completed W1', 'queue owner', 'slot programmer', 'read generation', 'slice hash'])
    yield dict(kind='resolve_cycle_clock', inputs=dict(size='1080', fps='30', depth='10', tone='off'),
               focus='question.nikon-cycle-clock', basis='claim.nikon-cycle-exact', rules=['movie.stop'],
               change='trace the native last PCM chunk sizing with equal tail counts and different lever history',
               observe=['last coded PTS', 'PCM sample count', 'movie ticks', 'edit', 'close'])
    if build == 'C1.70':
        yield dict(kind='resolve_zrv_capture_clock', focus='question.nikon-raw-clock',
                   basis='question.safety-zrv', rules=['raw.output'],
                   change='contrast independent cues with vs without streaming converter PCM correction',
                   observe=['record ordinal', 'payload reuse', 'PCM group start', 'PCM end', 'WAV impulse'])
    for ident, record in catalog().items():
        for d in record['domains']:
            audit = d.get('review', {})
            kind = audit.get('classification')
            if kind in ('undocumented', 'contextual', 'external') or (
                    not audit and d.get('kind') in ('selector','editor')):
                yield dict(kind='review_'+(kind or 'unbounded')+'_parameter', setting=ident,
                           parameter=d['parameter'], source=d['source'])
        if ident.startswith('en.') and not record['domains'] and not record['option_tokens']:
            yield dict(kind='classify_action_or_extract_domain', setting=ident, source=record['source'])
    if 'hdmi.depth' in rules and 'hdmi.fhd-vr' in rules:
        yield dict(kind='resolve_fhd_evr_scope', rules=['hdmi.depth','hdmi.fhd-vr'])
    for focus, kind in [('question.nikon-assist','trace_assist_preview_and_same_generation_sink'),
                        ('question.nikon-ack','trace_pre_request_veto_before_1906'),
                        ('question.nikon-resume','trace_standby_wake_link_and_movie_admission'),
                        ('question.nikon-wide','trace_packed_mipu_to_w1'),
                        ('question.tone-to-card-generation','trace_ordinary_pc_to_active_tone_bank'),
                        ('question.nikon-trigger','trace_remote_gate_before_movie_start')]:
        yield dict(kind=kind, focus=focus)
    for focus in ['gyro_sample_provenance', 'sensor_row_readout', 'sdk_movie_commands']:
        yield dict(kind='missing_evidence', field=focus)


# Later public evidence on main, not a dependency on an evolving branch.
NOTICE_REV = 'cb735a1b05850d4de58f5d4edcc0d32163ded541'
NOTICE_SHA = '763e7fdd5e53c53b256455162861e37ee3b9c998eabe2a0097020466222ef997'
NOTICE_SOURCE = ('https://github.com/Findefor/Z6ModKit/blob/' + NOTICE_REV +
                 '/docs/experiments/avc-display-notice.md#notice-contrast')


def notice_comparison(path, build):
    """Project the existing check_display_notice.py result; never reinterpret REC+44 as recording."""
    raw = path.read_bytes()
    graph.require(hashlib.sha256(raw).hexdigest() == NOTICE_SHA, 'unreviewed display notice trace')
    trace = json.loads(raw, object_pairs_hook=graph.unique_keys)[build]
    # Scenario defaults and overrides are inputs from trace_display_notice.CASES,
    # not sampled menu state. No HLG, geometry or selected PC observation here.
    inputs = {'connected': ('10',1), 'no_request': ('10',0),
              'depth1': ('8',1), 'queued': ('10',1)}
    rows = {}
    for case, (depth, request) in inputs.items():
        first = trace[case]['result']
        rows[case] = dict(depth_request=depth, nlog_request=request,
                          pass_sizes=[entry[1] for entry in first['work']],
                          live_1688=first['live'][2], dispatch=first['dispatch'])
    pair = [rows[k]['live_1688'] for k in ('connected','no_request')]
    return dict(build=build, evidence='emulated', scope='isolated_display_and_builder',
                source=NOTICE_SOURCE, trace_sha256=NOTICE_SHA, rows=rows,
                hypothesis='10-bit request alone determines live 1688 in this slice',
                outcome='refuted' if pair[0]!=pair[1] else 'open',
                compare_only=['hdmi.menu','hdmi.depth','hdmi.log','question.nikon-standard'],
                unknown=['wire_depth','frame_mode','pc_applied','card_movie','processed_pixels'])


def relations(rules, build, *, knowledge=None, external=None):
    # Reuse the repository graph IDs; these joins are research questions, not evidence edges.
    if knowledge is None:
        knowledge = graph.Graph(graph.ROOT)
    links = {
        'hdmi.menu': ['claim.nikon-report', 'claim.nikon-fhd'],
        'hdmi.depth': ['claim.nikon-lane','claim.nikon-report', 'condition.nikon-fhd','claim.nikon-depth-alone'],
        'hdmi.timeout': ['question.nikon-resume'],
        'hdmi.uhd': ['question.nikon-standard'],
        'hdmi.no-card': ['question.nikon-standard'],
        'hdmi.log': ['claim.nikon-ordinary', 'question.nikon-standard', 'claim.avc-w8-selector-zero'],
        'nlog.record': ['question.nikon-standard', 'question.tone-to-card-generation'],
        'nlog.restrictions': ['claim.mipu-tone-bank0-pixels'],
        'hdmi.high-setting': ['question.nikon-resolution'],
        'hdmi.ten-50': ['question.nikon-resolution'],
        'hdmi.ten-60': ['question.nikon-resolution'],
        'fw.hdmi-motion': ['question.nikon-resolution'],
        'fw.remote-ready': ['question.nikon-trigger'],
        'fw.gimbal': ['question.nikon-trigger'],
        'movie.slot': ['claim.nikon-refusal'],
        'control.no-card-display': ['question.nikon-ack'],
        'movie.start': ['question.nikon-resume','claim.nikon-refusal','claim.nikon-inhibit','question.nikon-ack','claim.nikon-lower', 'claim.avc-w8-full-start'],
        'movie.stop': ['claim.avc-w8-full-closure'],
        'hdmi.view': ['claim.nikon-assist', 'question.nikon-assist','claim.avc-w8-display-hold'],
        'hdmi.preview': ['question.nikon-assist','claim.avc-w8-source'],
        'nlog.assist': ['claim.nikon-assist', 'question.nikon-assist','claim.mipu-tone-bank0-pixels'],
        'movie.sync-pc': ['claim.nikon-pc-pixels','claim.nikon-ordinary', 'question.tone-to-card-generation'],
        'movie.fps-30': ['claim.nikon-mipu','claim.nikon-wide','question.nikon-wide', 'claim.avc-producer-mode','question.nikon-standard'],
        'movie.area-1080-fx': ['claim.avc-w8-crop'],
        'movie.codec': ['claim.nikon-developed','claim.nikon-wide-tail', 'claim.avc-w8-source', 'claim.avc-w8-fresh'],
        'raw.output': ['question.frontend-slot-owner'],
    }
    # Mapping is a place to investigate, never an assertion of implementation.
    for peer, ids in {
        'claim.nikon-ddc': 'hdmi.sink nlog.sink hdmi.range-auto-policy',
        'claim.nikon-matrix': 'hdmi.menu hdmi.config hdmi.invalid hdmi.log hdmi.hlg hdmi.depth hdmi.uhd movie.start',
        'question.nikon-observer': 'movie.fps-30 movie.codec movie.start',
        'question.nikon-vr': 'movie.evr movie.no-evr-uhd movie.no-evr-fhd',
        'question.nikon-mounted': 'movie.start hdmi.no-card hdmi.log hdmi.uhd movie.uhd-card movie.slot',
        'claim.nikon-cold-join': 'movie.start hdmi.depth movie.pc-standard-reference',
        'claim.nikon-idr-replay': 'movie.codec movie.sync-pc',
        'claim.nikon-fields-lineage': 'movie.pc-standard-reference movie.sync-pc movie.codec',
        'claim.nikon-read-scope': 'movie.codec hdmi.depth',
        'claim.nikon-fidelity': 'movie.codec movie.fps-30 hdmi.depth',
        'claim.nikon-rec-mask': 'movie.start hdmi.log hdmi.hlg',
        'question.nikon-rec-delivery': 'movie.start hdmi.sink',
        'question.nikon-w1-age': 'movie.codec movie.fps-30',
        'claim.nikon-consumer-bytes': 'movie.codec hdmi.depth',
        'claim.nikon-consumer-format': 'movie.codec hdmi.depth',
        'claim.nikon-codec-guest-geometry': 'movie.codec hdmi.uhd',
        'question.nikon-codec-cold-planes': 'movie.codec hdmi.uhd',
        'claim.nikon-cold-develop-replay': 'movie.sync-pc movie.codec',
        'claim.nikon-gray-quantization': 'nlog.curve',
        'claim.nikon-model-post-offset': 'nlog.curve',
        'claim.nikon-uhd-mismatch': 'movie.codec hdmi.uhd',
        'claim.nikon-widths': 'movie.area-1080-fx hdmi.depth',
        'question.nikon-gate': 'movie.area-1080-fx movie.codec',
        'claim.nikon-chroma': 'movie.sync-pc movie.codec',
        'claim.nikon-transfer-fit': 'nlog.curve',
        'claim.nikon-rate': 'movie.fps-30 movie.fps-25 movie.base-uhd',
        'claim.nikon-packing': 'movie.area-1080-fx hdmi.depth hdmi.uhd movie.codec',
        'claim.nikon-lowbits': 'nlog.curve',
        'claim.nikon-banks': 'movie.sync-pc movie.codec nlog.curve',
        'claim.nikon-index': 'movie.sync-pc nlog.curve',
        'claim.nikon-route': 'movie.sync-pc hdmi.log hdmi.hlg nlog.curve',
        'claim.nikon-color': 'movie.sync-pc hdmi.log hdmi.hlg movie.codec',
        'claim.nikon-ramp': 'nlog.curve movie.codec hdmi.depth',
        'claim.nikon-assist-rgb': 'hdmi.view hdmi.preview nlog.assist',
        'claim.nikon-assist-banks': 'hdmi.view hdmi.preview nlog.assist hdmi.hlg',
        'question.nikon-pc-render': 'movie.pc-standard-reference movie.pc-neutral-reference movie.pc-parameter-reference movie.pc-preset-reference-scope',
        'question.nikon-live-refresh': 'movie.sync-pc movie.codec hdmi.log hdmi.hlg hdmi.view',
        'question.nikon-uploader': 'movie.sync-pc movie.portrait-pc nlog.gamut nlog.curve hdmi.view',
        'question.nikon-resolution': 'movie.monitor-rate-uhd movie.monitor-rate-fast-fhd hdmi.high movie.fast-fhd',
        'claim.avc-w8-crop': 'movie.evr movie.area-1080-dx',
        'question.frontend-slot-owner': 'movie.slow-read-30 movie.slow-read-25 movie.slow-read-24',
        'question.imu-clip-clock': 'movie.evr movie.ibis movie.no-evr-uhd movie.no-evr-fhd movie.sync-vr',
        'claim.imu-movfs-strings': 'movie.ibis movie.stop',
        'claim.avc-w8-full-closure': 'movie.card-access-lamp movie.segment-fhd movie.mov',
        'claim.avc-w8-full-start': 'movie.card-rec-indicator movie.fps-25',
        'claim.avc-w8-full-fresh': 'movie.codec',
    }.items():
        for rid in ids.split():
            links.setdefault(rid, []).append(peer)
    from nikon_differentials import REVIEWED_JOINS
    for (version, rid), binding in REVIEWED_JOINS.items():
        if version == build:
            links.setdefault(rid, []).append(binding['claim'])
    links['movie.stop'].extend(['claim.nikon-cycle-exact', 'question.nikon-cycle-clock'])
    links['hdmi.depth'].append('claim.nikon-late-retain')
    links['hdmi.depth'].append('claim.nikon-late-simultaneous')
    links['movie.start'].append('claim.nikon-late-retain')
    links['movie.stop'].append('claim.nikon-late-hold')
    links['movie.codec'].extend(['claim.nikon-lineage-decoded', 'claim.nikon-lineage-single'])
    # Optional sibling experiments may not yet be present in this checkout.
    for rid, peer in (('hdmi.depth', 'claim.nikon-lane-route-gap'),
                      ('hdmi.depth', 'claim.nikon-precision-pitch'),
                      ('movie.stop', 'claim.nikon-hold-drain'),
                      ('movie.stop', 'claim.nikon-pcm-simultaneous-tail'),
                      ('nlog.record', 'claim.nikon-nlog-toe-output-term'),
                      ('nlog.record', 'claim.nikon-nlog-toe-input-warp'),
                      ('movie.codec', 'claim.nikon-w8-retained-node'),
                      ('movie.codec', 'claim.nikon-w1-next-fifo'),
                      ('nlog.record', 'claim.nikon-nlog-octaves-linear')):
        if peer in knowledge.nodes and build in knowledge.nodes[peer]['runs']:
            links[rid].append(peer)
    if build == 'C1.70':
        links['hdmi.depth'].append('claim.nikon-late-eight')
        links['raw.output'].extend(['question.nikon-raw-clock', 'question.safety-zrv'])
    # The nearly-full FAT control is not a two-build result.
    if build in knowledge.nodes['claim.avc-w8-full-space']['runs']:
        links['movie.slot'].append('claim.avc-w8-full-space')
        links['bounds.movie-destination-exhausted'] = ['claim.avc-w8-full-space']
    for key, peers in links.items():
        graph.require(key in rules, 'unknown rule '+key)
        for focus in peers:
            graph.require(focus in knowledge.nodes and build in knowledge.nodes[focus]['runs'],
                          'missing evidence ' + focus)
    for rid, rule in rules.items():
        if build not in rule['targets']:
            continue
        for field, value in rule['when'].items():
            for choice in choices(value):
                yield [field+'='+choice, 'premise_of', rid]
        for field, value in rule['then'].items():
            yield [rid, 'consequence', field+'='+value]
        yield [rid, 'documented_at', rule['source']]
        for url in rule['urls']:
            yield [rid, 'source_url', url]
        if 'next_state' in rule['then']:
            yield ['state='+rule['when']['state'], rid, 'state='+rule['then']['next_state']]
        for key, value in rule['then'].items():
            if key.endswith('_next') and key[:-5] in rule['when']:
                field = key[:-5] + '='
                for previous in choices(rule['when'][key[:-5]]):
                    yield [field+previous, rid, field+value]
        for peer in links.get(rid, []):
            yield [rid, 'compare_only', peer]
    from nikon_differentials import comparisons as pinned_comparisons
    emitted = set()
    for comparison in pinned_comparisons(rules, build):
        key = 'pinned:' + comparison['peer']
        yield [comparison['rule'], 'compare_pinned', key]
        if key not in emitted:
            yield [key, 'compared_at', comparison['source']]
            emitted.add(key)
    if external is None:
        from nikon_differentials import external_contrasts
        external = external_contrasts(rules, build, knowledge=knowledge)
    focus_edges = set()
    for contrast in external:
        identity = contrast['id']
        yield [identity, 'compared_at', contrast['source']]
        yield [identity, 'license_at', contrast['license_source']]
        yield [identity, 'external_compare_focus', contrast['focus']]
        for rid in contrast['rules']:
            yield [identity, 'compare_external_rule', rid]
            edge = (rid, 'external_compare_focus', contrast['focus'])
            if edge not in focus_edges:
                yield list(edge)
                focus_edges.add(edge)
    # The independent track predates these IDs. Never invent a local graph
    # result in a checkout that only has the pinned public comparison.
    yield ['claim.nikon-depth-alone', 'compared_at', NOTICE_SOURCE]
    for peer in ('claim.avc-profile-publish','claim.avc-display-alone','claim.avc-display-fallback'):
        if peer in knowledge.nodes and build in knowledge.nodes[peer]['runs']:
            yield ['claim.nikon-depth-alone', 'compare_only', peer]
    for page, peers in parallels(read('sources.json'),read('manual.json')).items():
        if page.startswith('en/'):
            for peer in peers:
                yield [page, 'parallel_topic', peer]
    from nikon_sequence import consequence_types, INVALIDATED_BY
    for rid, key, kind, field in consequence_types(rules, build):
        if field:
            yield [rid, 'updates' if kind == 'write' else 'constrains', field]
        else:
            yield [rid, kind+'_effect', key]
    for field, upstream in INVALIDATED_BY.items():
        for key in sorted(upstream):
            yield [key, 'invalidates_observation', field]
    for row in passages(rules, build):
        pid = 'en.review.'+str(row['number'])
        yield [pid, 'located_at', row['source']]
        for rid in row['active']:
            yield [pid, 'normalized_as' if rid in row['normalized'] else 'related_to', rid]
    for ident, record in catalog().items():
        yield [ident, 'described_at', record['source']]
        for domain in record['domains']:
            param = ident+':'+domain['parameter']
            yield [ident, 'parameter', param]
            yield [param, 'defined_at', domain['source']]
            for url in domain['urls']:
                yield [param, 'source_url', url]
            if 'input' in domain:
                yield [param, 'binds_to', domain['input']]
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
        related = [k for k, r in rules.items() if k not in impacted and any(
            url.endswith('/'+path) for url in r.get('parallel_topics', []))]
        yield dict(kind='review_document_change', page=path, rules=impacted, parallel_rules=related,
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
        from nikon_sequence import reconcile_effective
        graph.require(case['inputs'], 'missing observation premises')
        result = reconcile_effective(rules, dict(case['inputs']), build)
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


def section_nodes(parent, anchors, inherited=''):
    """Headings govern siblings in their own container, never the next warning box."""
    current = inherited
    for node in parent.children:
        if not isinstance(node, Node):
            continue
        heading = node.tag in HEAD or node.has('e__title') or node.has('accordion_title')
        anchor = node.attrs.get('id')
        if heading:
            if not anchor:
                anchor = next((a.attrs['id'] for a in node.nodes('a')
                               if a.attrs.get('id') in anchors), None)
            current = anchor if anchor in anchors else inherited
        local = anchor if anchor in anchors else current
        yield node, local
        yield from section_nodes(node, anchors, local)


def scan(root, pages, rules, build=BUILDS[0], page_filter=None):
    """Local-only review queue, not evidence. Keep whole sections available to reviewers."""
    base = read('sources.json')['manual']
    by_section = defaultdict(list)
    for rule in rules.values():
        if build in rule['targets']:
            for url in rule['urls']:
                if url.startswith(base):
                    by_section[url[len(base):]].append(rule['id'])
    if page_filter is not None:
        graph.require(page_filter in pages, 'unknown manual page')
        pages = {page_filter: pages[page_filter]}
    markers = {'en': r'\b(if|when|only|except|unless|cannot|disabled|unavailable|automatically|not available|not supported|not apply|will end|fixed at|limited to)\b',
               'ru': r'\b(если|когда|только|кроме|нельзя|автоматически|будет завершена|недоступ\w*|отключ\w*|не поддерж\w*)\b'}
    for rel, page in pages.items():
        path = root / rel
        raw = path.read_bytes()
        graph.require(hashlib.sha256(raw).hexdigest() == page['sha256'], 'review changes first: '+rel)
        lang, name = rel.split('/')
        body = re.split(r'id="questionnaire"|</main>|<footer', raw.decode('utf-8-sig').split('<h1', 1)[1])[0]
        terms = re.compile(markers[lang], re.I)
        ordinal = 0
        for node, anchor in section_nodes(parse('<h1'+body), set(page['anchors'])):
            if node.tag not in ('p','li','td') or next(node.nodes('p','li','td'), None):
                continue
            text = node.text()
            if not terms.search(text):
                continue
            source = name + ('#'+anchor if anchor else '')
            ordinal += 1
            yield dict(kind='review_candidate', locale=lang, source=source, occurrence=ordinal,
                       url=base+lang+'/'+source, section_rules=by_section[lang+'/'+source],
                       digest=hashlib.sha256(text.encode()).hexdigest(),
                       **({'local_text': text} if page_filter else {}))


def passages(rules, build):
    """Fixed review cohort, not a moving count of unlinked sections."""
    rows = read('review.json')
    graph.require(len(rows) == 532, 'incomplete 1c26fda review cohort')
    seen = set()
    for number, row in enumerate(rows, 1):
        graph.fields(row, ('number','kind','topic','reason','source','occurrence','digest',
                           'related','normalized'))
        key = (row['source'].partition('#')[0], row['occurrence'])
        graph.require(number == row['number'] and key not in seen and row['occurrence'] > 0
                      and re.fullmatch('[a-f0-9]{64}', row['digest']), 'bad passage identity')
        seen.add(key)
        for field in ('topic','reason'):
            graph.string(row[field])
        graph.require(row['kind'] in ('candidate','context_resolved','procedure','caution',
                                       'external','non_behavior','existing'), 'bad passage class')
        refs = row['related'] + row['normalized']
        graph.require(set(refs) <= rules.keys(), 'unknown passage rule')
        if row['kind'] in ('candidate','context_resolved','existing'):
            graph.require(refs, 'unresolved candidate '+str(number))
        for rid in row['normalized']:
            graph.require(rid.startswith(f'passage.{number:03d}') and
                          row['source'] == rules[rid]['source'], 'wrong passage attribution: '+rid)
        yield dict(row, active=[rid for rid in refs if build in rules[rid]['targets']])


def audit_passages(root, rules, build):
    cohort = {(r['source'], r['occurrence'], r['digest']): r['number']
              for r in passages(rules, build)}
    unmatched = []
    for hit in scan(root, read('manual.json'), rules, build):
        if hit['locale'] != 'en':
            continue
        key = hit['source'], hit['occurrence'], hit['digest']
        if not cohort.pop(key, None) and not hit['section_rules']:
            unmatched.append(dict(source=key[0], occurrence=key[1], digest=key[2]))
    return dict(build=build, matched=532-len(cohort), stale=sorted(cohort.values()),
                outside_cohort_without_section_link=unmatched)


def assist(rules, build):
    """Paired documentary predictions, never pixel observations."""
    for tone, depth, link in product(('nlog','hlg','off'), ('10','8'), ('active','off')):
        state = dict(mode='movie', size='1080', fps='30', slow='off', depth=depth,
                     tone=tone, hdmi=link, pc_request='standard')
        pair = {}
        for switch in ('off','on'):
            view = transition(rules, dict(state, view_assist=switch), build)
            pair[switch] = dict(effects=view['effects'],
                                rules=sorted({rid for vs in view['reasons'].values()
                                              for ids in vs.values() for rid in ids}))
        on = pair['on']['effects']
        yield dict(build=build, evidence='documented', inputs=state, pair=pair,
                   preview=on.get('preview_contrast','unknown'),
                   changes_footage=on.get('assist_changes_footage','unknown'),
                   card_movie=on.get('card_movie','unknown'), stream_identity='unknown')


def roadmap(rules, build, observations=None):
    """Rebuild from the evidence pilot and the current rule corpus, without firmware."""
    from nikon_differentials import comparisons as pinned_comparisons, external_contrasts
    knowledge = graph.Graph(graph.ROOT)
    external = list(external_contrasts(rules, build, knowledge=knowledge))
    active = {k:r for k,r in rules.items() if build in r['targets']}
    links = defaultdict(list)
    for rid, kind, peer in relations(rules, build, knowledge=knowledge, external=external):
        if kind == 'compare_only' and rid in active:
            node = knowledge.nodes[peer]
            links[rid].append(dict(peer=peer, label=node['label'], evidence=node.get('evidence', []),
                hypothesis=node.get('hypothesis'), run=node['runs'][build]['status']))
    cohort = list(passages(rules, build))
    domains = [d for entry in catalog().values() for d in entry['domains']]
    priorities = []
    for task in tasks(rules, build, external=external):
        kind = task['kind']
        top = kind in ('resolve_cold_hpd_order', 'resolve_sample_entry_vs_sps',
                       'resolve_w1_refill_age', 'resolve_cycle_clock') or (
            kind == 'trace_card_admission_and_effective_pc' and task['inputs']['fps']=='30')
        rank = 0 if top or kind == 'check_overlap' else (1 if kind.startswith(
            ('trace_', 'resolve_', 'compare_external_')) else 2)
        priorities.append(dict(priority=rank, **task))
    from nikon_sequence import consequence_types
    handlers = list(consequence_types(rules, build))
    for rid, key, kind, field in handlers:
        if kind == 'unmapped':
            priorities.append(dict(priority=1, kind='classify_transition', effect=key, rules=[rid]))
    comparisons = list(replay_cases(rules, build, observations)) if observations is not None else []
    for case in comparisons:
        for task in case['tasks']:
            priorities.append(dict(priority=0 if task['kind']=='reconcile' else 2,
                                   witness=case['id'], provenance=case['provenance'], **task))
    # Keep claims at their actual scope. A refuted explanation in the pilot
    # is not a contradiction with the manual and PASS does not close questions.
    peers = {row['peer'] for rows in links.values() for row in rows}
    evidence = {}
    for peer in sorted(peers):
        node = knowledge.nodes[peer]
        exp = knowledge.nodes[node['experiment']]
        evidence[peer] = dict(source=node['source'], conditions=exp['conditions'], limits=exp['limits'],
                              run=node['runs'][build]['status'], hypothesis=node.get('hypothesis'),
                              dependencies=[b for a, rel, b in sorted(knowledge.edges)
                                            if a == peer and rel == 'depends_on' and
                                            build in knowledge.nodes[b]['runs']])
    for key, item in evidence.items():
        if item['run'] in ('BLOCKED','FAIL'):
            priorities.append(dict(priority=0, kind='replay_failed_evidence', focus=key))
    # Group missing firmware comparisons by cited section, not one agent per rule.
    missing = defaultdict(list)
    for rid in active.keys() - links.keys():
        missing[active[rid]['source']].append(rid)
    for source in sorted(missing):
        priorities.append(dict(priority=3, kind='triage_unlinked_section', source=source,
                               rules=sorted(missing[source])))
    pins = list(pinned_comparisons(rules, build))
    return dict(coverage=coverage(rules, build), pinned_comparisons=pins, external_contrasts=external,
                evidence_scope='comparison only; no hardware inference',
                reviewed=Counter(row['kind'] for row in cohort),
                firmware_evidence=evidence, witnesses=comparisons,
                transition_coverage=Counter(kind for _, _, kind, _ in handlers),
                parameter_review=Counter(d['review']['classification'] for d in domains if 'review' in d),
                direct_passage_rules=sum(len(row['normalized']) for row in cohort),
                active_passage_links=sum(bool(row['active']) for row in cohort),
                active_rule_comparisons=dict(links), without_firmware_comparison=len(active)-len(links),
                priorities=sorted(priorities, key=lambda x:x['priority']))


def review(root, rules, build):
    """Account for every page, including indexes. A shared section is not coverage."""
    pages = read('manual.json')
    base = read('sources.json')['manual']
    topics = parallels(read('sources.json'), pages)
    audit = {rel: dict(build=build, url=base+rel, sha256=p['sha256'], edition=p['edition'],
                       parallel_topics=topics[rel], rules=[], settings=[], default_rows=0,
                       candidates=0, no_section_link=0)
             for rel,p in pages.items()}
    for rule in rules.values():
        if build in rule['targets']:
            for url in rule['urls']:
                if url.startswith(base):
                    audit[url[len(base):].split('#')[0]]['rules'].append(rule['id'])
    for ident, entry in catalog().items():
        audit[entry['source'][len(base):].split('#')[0]]['settings'].append(ident)
    for rows in read('menu.json')['defaults'].values():
        for row in rows:
            audit[row['source'][len(base):].split('#')[0]]['default_rows'] += 1
    for hit in scan(root, pages, rules, build):
        page = audit[hit['locale']+'/'+hit['source'].split('#')[0]]
        page['candidates'] += 1
        if not hit['section_rules']:
            page['no_section_link'] += 1
    return audit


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
    for channel in ('event', 'photo_event'):
        if state.get(channel) == 'standby_timer_expiry':
            state[channel] = 'standby_expired'
    graph.require(state.get('target') in (None, 'external', 'card'), 'unknown recording target')
    result = evaluate(rules, state, build)
    # A caller can supply both a request and a contradicted runtime premise.
    # Withdraw the latter before committing any of its dependent writes.
    invalid = {}
    if state.get('image_protection') == 'on' and 'photo_delete_prompt' in state:
        invalid['photo_delete_prompt'] = 'photo_image_delete'
    if (result['effects'].get('camera_builtin_wifi') == 'off'
            or result['effects'].get('wifi_pc_connection') == 'disabled'):
        for field in ('wifi_pc_connection','camera_builtin_wifi'):
            if field in state:
                invalid[field] = 'wifi_disabled'
        if state.get('network_event') == 'pc_pairing_complete':
            invalid['network_event'] = 'wifi_disabled'
    if state.get('depth') == '8' and state.get('active_tone') in ('nlog','hlg'):
        invalid['active_tone'] = 'hdmi.invalid'
    if result['effects'].get('photo_flicker_reduction_effect') == 'off' and state.get(
            'photo_flicker_reduction_effect') == 'on':
        invalid['photo_flicker_reduction_effect'] = 'forced_off'
    for key in ('event','photo_event'):
        if (state.get(key) in ('standby_expired','standby_timer_expiry') and
                result['effects'].get('photo_standby_expiry') == 'blocked'):
            invalid[key] = 'photo_standby_expiry'
        if (state.get(key) in ('monitor_touch','touch_finger_lift','touch_lift') and
                result['effects'].get('monitor_touch_input') == 'disabled'):
            invalid[key] = 'monitor_touch_input'
    if invalid:
        state = {k:v for k,v in state.items() if k not in invalid}
        result = evaluate(rules, state, build)
        result['withdrawn'] = invalid
    if result['effects'].get('destination_stop') == 'required':
        result['effects']['next_state'] = 'idle'
        result['reasons']['next_state'] = {'idle': result['reasons']['destination_stop']['required']}
    if unmodeled:
        result['unmodeled_parameters'] = unmodeled
    effects = result['effects']
    # Ready is a caller premise, not a conclusion about media or HDMI negotiation.
    # A supplied remote link must not override a documented exclusion. This
    # applies to stop as well as start, but not to a local button or timeout.
    if state.get('event') in ('remote_movie_button','remote_shutter') and state.get('remote_controller') == 'mll7':
        blocked = [k for k in ('remote_controller_use','remote_controller_simultaneous_link',
                                'camera_mll7_options','camera_builtin_bluetooth')
                   if effects.get(k) in ('blocked','unsupported','unavailable','off')]
        if state.get('wifi_pc_connection') == 'connected':
            blocked.append('wifi_pc_connection')
        if state.get('remote_power') == 'off':
            blocked.append('remote_power')
        uncertain = []
        if effects.get('remote_indication') in ('searching','pairing') or effects.get('remote_next') == 'pairing':
            uncertain.append('remote_link')
        if state.get('standby') == 'expired':
            uncertain.append('wake_required')
        if state.get('power_switch') == 'off':
            uncertain.append('operating_power')
        for field in ('next_state','remote_shutter_behavior'):
            if field in effects and (blocked or uncertain):
                result['blocked_by' if blocked else 'unresolved'] = blocked or uncertain
                result['withheld'] = result['reasons'].pop(field)
                del effects[field]
    if effects.get('next_state') != 'recording':
        return result
    blockers = [k for k in ('start_recording','combination') if effects.get(k)=='blocked']
    unresolved = []
    # Diagnostics can defeat the supplied readiness premise without establishing
    # a new camera rule (a second card or an external power source may exist).
    if state.get('standby') == 'expired' and state.get('state') != 'recording':
        unresolved.append('wake_required')
    if effects.get('camera_operation_before_cooling') == 'blocked':
        blockers.append('camera_operation_before_cooling')
    if effects.get('camera_controls') == 'blocked':
        blockers.append('camera_controls')
    if (effects.get('camera_recharge_error') == 'shown' or state.get('power_switch') == 'off'
            or state.get('battery_message') == 'shutter_release_disabled_recharge_battery'):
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
        if state.get('movie_destination_remaining_time') == 'zero':
            unresolved.append('destination_time_zero')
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
                                            'rules','tasks','graph','cases','compare','notice','settings','scan','review','coverage','step','sequence','sequence-cases','roadmap','differentials','verify-peers','audit','assist'])
    parser.add_argument('inputs', nargs='*', metavar='field=value')
    parser.add_argument('--build', choices=BUILDS, default=BUILDS[0])
    parser.add_argument('--root', type=Path, default=Path('work/nikon'))
    parser.add_argument('--page', help='scan only: indexed locale/filename, include local passages')
    parser.add_argument('--observations', type=Path)
    parser.add_argument('--external', type=Path, help='optional local secondary snapshot directory')
    args = parser.parse_intermixed_args()
    if args.inputs and args.action not in ('query','step'):
        parser.error('field=value arguments only apply to query or step')
    action, build = args.action, args.build
    if args.page is not None and action != 'scan':
        parser.error('--page only applies to scan')
    if action == 'snapshot':
        return inventory(args.root)
    rules = load()
    if action == 'sequence-cases':
        from nikon_sequence import sequence_cases
        return list(sequence_cases(rules, build))
    if action == 'sequence':
        if not args.observations:
            parser.error('sequence needs --observations FILE')
        from nikon_sequence import sequence
        return sequence(rules, build, json.loads(args.observations.read_text(encoding='utf-8'),
                                                 object_pairs_hook=graph.unique_keys))
    if action == 'assist':
        return list(assist(rules, build))
    if action == 'verify-peers':
        from nikon_differentials import pin_cards
        pins = read('peers.json')
        graph.require(pin_cards(pins['commit']) == pins, 'pinned comparisons differ from the original cards')
        return dict(commit=pins['commit'], verified=len(pins['peers']))
    if action in ('roadmap', 'differentials'):
        observations = (json.loads(args.observations.read_text(encoding='utf-8'),
                                   object_pairs_hook=graph.unique_keys) if args.observations else None)
        plan = roadmap(rules, build, observations)
        if action == 'differentials':
            from nikon_differentials import report
            return report(rules, build, plan)
        return plan
    if action == 'audit':
        return audit_passages(args.root, rules, build)
    if action == 'scan':
        return list(scan(args.root, read('manual.json'), rules, build, args.page))
    if action == 'review':
        return review(args.root, rules, build)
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
    if action == 'notice':
        if not args.observations:
            parser.error('notice needs --observations FILE from '+NOTICE_REV)
        return notice_comparison(args.observations, build)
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
