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
            graph.require(links <= pages.keys(), f'{name}: missing {links-pages.keys()}')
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
    return dict(build=build, host_checks=count, status='PASS', rules=len(rules))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['snapshot','check','query','matrix','rules'])
    parser.add_argument('inputs', nargs='*', metavar='field=value')
    parser.add_argument('--build', choices=BUILDS, default=BUILDS[0])
    parser.add_argument('--root', type=Path, default=Path('work/nikon'))
    args = parser.parse_args()
    action, build = args.action, args.build
    if action == 'snapshot':
        return inventory(args.root)
    rules = load()
    if action == 'check':
        return verify(rules, build)
    if action == 'matrix':
        return list(matrix(rules, build))
    if action == 'rules':
        return rules
    state = graph.unique_keys(x.split('=', 1) for x in args.inputs)
    valid = {k for r in rules.values() for k in r['when']} | {'pc_request'}
    graph.require(state and state.keys() <= valid, f'expected known inputs; unknown: {state.keys()-valid}')
    return evaluate(rules, state, build)


if __name__ == '__main__':
    try:
        print(json.dumps(main(), indent=2, ensure_ascii=False))
    except (ValueError, KeyError, OSError, TypeError) as error:
        sys.exit(f'nikon behavior: {error}')
