"""Query the bounded evidence pilot embedded in tracked experiment cards (no firmware)."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys
from textwrap import wrap
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = 'work/analysis/version_comparison.json'
LOAD_BASE = 0x10020000  # EG master runtime mapping in the card's Inputs and method.
PACKAGES = {'C1.62': 'Z6_2_0162.bin', 'C1.70': 'Z6_2_0170.bin'}
TAGS = {'static', 'emulated', 'hardware-reported', 'inferred', 'unverified'}
RELATIONS = {'supports', 'refutes', 'depends_on', 'limited_by', 'supersedes'}
SPACES = {'runtime-code', 'runtime-ram', 'file-offset', 'model-ram', 'mmio'}
NOTICE = ('Partial pilot. Runs are reported by the cited cards. Missing links mean no '
          'registered information. Links between experiments do not join their traces.')
MARKER = '<!-- research-graph -->'


def require(valid, message):
    if not valid:
        raise ValueError(message)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f'duplicate JSON key: {key}')
        result[key] = value
    return result


def fields(obj, required, optional=()):
    require(isinstance(obj, dict), 'expected a JSON object')
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    require(not missing and not extra, f'missing fields {sorted(missing)}, unknown {sorted(extra)}')


def string(value):
    require(isinstance(value, str) and value.strip() and len(value) <= 500
            and value.isprintable(), f'expected a short single-line string: {value!r}')
    return value


def array(value):
    require(isinstance(value, list), 'expected a JSON array')
    return value


def read_card(path):
    """Only explicit anchors and marked JSON outside other code fences are metadata."""
    lines = path.read_text(encoding='utf-8').splitlines()
    anchors = Counter()
    records = []
    pos = 0
    fence = None
    while pos < len(lines):
        line = lines[pos].strip()
        pos += 1
        if fence:
            if line.startswith(fence) and not line.strip(fence[0]):
                fence = None
        elif line == MARKER:
            start = pos
            require(lines[pos:pos + 1] == ['```json'], f'line {start}: expected JSON fence')
            try:
                end = lines.index('```', pos + 1)
            except ValueError:
                raise ValueError(f'line {start}: missing closing JSON fence') from None
            records.append(json.loads('\n'.join(lines[pos + 1:end]), object_pairs_hook=unique_keys))
            pos = end + 1
        elif match := re.match(r'^`{3,}|^~{3,}', line):
            fence = match[0]
        elif match := re.fullmatch(r'<a id="([a-z0-9-]+)"></a>', line):
            anchors[match[1]] += 1
    return anchors, records


def resolve_runs(runs, versions):
    require(isinstance(runs, dict) and runs, 'missing per-build runs')
    resolved = {}
    for build, run in runs.items():
        fields(run, ('module', 'sha256', 'status'))
        require(build in PACKAGES, f'unsupported build {build}')
        require(run['status'] in ('PASS', 'FAIL', 'BLOCKED'), f'{build}: invalid run status')
        modules = [m for v in versions if v['file'] == PACKAGES[build] for m in v['modules']
                   if m['name'] == run['module'] and m['name'].startswith('eg1850_mas_')]
        require(len(modules) == 1, f'{build}: unknown or ambiguous EG master {run["module"]}')
        module = modules[0]
        require(re.fullmatch('[a-f0-9]{64}', run['sha256']) and run['sha256'] == module['sha256']
                and isinstance(module['size'], int) and module['size'] > 0,
                f'{build}: recorded SHA-256 or size disagrees with master manifest')
        resolved[build] = dict(run, load_base=hex(LOAD_BASE), size=module['size'])
    return resolved


def bind_addresses(node, runs):
    if 'addresses' not in node and 'space' not in node:
        return
    require(node['id'].startswith('object.') and node.get('space') in SPACES,
            f'{node["id"]}: invalid address space')
    addresses = node.get('addresses')
    require(isinstance(addresses, dict) and addresses.keys() == runs.keys(),
            f'{node["id"]}: address builds differ from object scope')
    for build, value in addresses.items():
        require(re.fullmatch(r'0x[0-9a-fA-F]{1,8}', string(value)), f'{build}: invalid address')
        if node['space'] in ('runtime-code', 'file-offset'):
            offset = int(value, 16) - (LOAD_BASE if node['space'] == 'runtime-code' else 0)
            require(0 <= offset < runs[build]['size'], f'{build}: address outside EG master')


class Graph:
    def __init__(self, root):
        self.nodes = {}
        self.edges = set()
        self.files = set(subprocess.check_output(
            ['git', 'ls-files', '-z'], cwd=root).decode().split('\0'))
        require(MANIFEST in self.files, f'missing tracked {MANIFEST}')
        versions = json.loads((root / MANIFEST).read_text(encoding='utf-8'))['versions']
        for card in sorted(p for p in self.files if p.startswith('docs/experiments/')
                           and p.endswith('.md')):
            try:
                anchors, records = read_card(root / card)
                for record in records:
                    self.add_record(record, card, anchors, versions, root)
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f'{card}: {exc}') from exc
        require(self.nodes, 'no experiment records found')
        for src, relation, dst in sorted(self.edges):
            require(src in self.nodes and dst in self.nodes, f'unresolved {src} {relation} {dst}')
            require(src != dst and self.nodes[src]['runs'].keys() & self.nodes[dst]['runs'].keys(),
                    f'self-link or disjoint builds: {src} {relation} {dst}')
            if relation == 'limited_by':
                require(dst.startswith('condition.'), f'{dst}: expected condition')
            if relation in ('supports', 'refutes'):
                opposite = 'refutes' if relation == 'supports' else 'supports'
                require((src, opposite, dst) not in self.edges, f'contradictory relations: {src} {dst}')
                require(dst.startswith(('claim.', 'question.')), f'{dst}: expected claim or question')
            if relation == 'supersedes':
                require(src.startswith('claim.') and dst.startswith('claim.'), 'expected two claims')
            if src.startswith('object.') or dst.startswith('object.'):
                require(self.nodes[src]['experiment'] == self.nodes[dst]['experiment'],
                        f'object reference leaves its experiment: {src} {dst}')

    def add_record(self, exp, card, anchors, versions, root):
        fields(exp, ('id', 'label', 'anchor', 'runs', 'scripts', 'conditions', 'limits', 'nodes', 'edges'))
        eid = string(exp['id'])
        require(eid.startswith('exp.'), f'{eid}: expected experiment ID')
        runs = resolve_runs(exp['runs'], versions)
        scripts = array(exp['scripts'])
        require(scripts and all(string(s) in self.files and s.startswith('scripts/') and
                                s.endswith('.py') and (root / s).is_file() for s in scripts),
                f'{eid}: missing tracked script in {scripts}')
        members = array(exp['nodes'])
        for item in [exp] + members:
            if item is not exp:
                fields(item, ('id', 'label'), ('anchor', 'hypothesis', 'evidence', 'space', 'addresses', 'builds'))
            nid = string(item['id'])
            kind = nid.split('.')[0]
            require(re.fullmatch(r'(exp|claim|question|condition|object)\.[a-z][a-z0-9.-]*', nid)
                    and (kind == 'exp') == (item is exp), f'invalid ID {nid}')
            require(nid not in self.nodes, f'duplicate ID {nid}')
            anchor = string(item.get('anchor', exp['anchor']))
            require(anchors[anchor] == 1, f'{nid}: missing or ambiguous anchor {anchor}')
            scope = array(item.get('builds', list(runs)))
            require(scope and len(set(scope)) == len(scope) and set(scope) <= runs.keys(),
                    f'{nid}: invalid build scope {scope}')
            if kind in ('claim', 'question') and len({r['status'] for r in runs.values()}) > 1:
                require('builds' in item, f'{nid}: specify observed builds when run statuses differ')
            node_runs = {build: runs[build] for build in scope}
            node = dict(id=nid, label=string(item['label']), experiment=eid,
                        source=f'{card}#{anchor}', runs=node_runs)
            if kind in ('claim', 'question'):
                tags = array(item.get('evidence'))
                hypothesis = item.get('hypothesis')
                require(tags and len(set(tags)) == len(tags) and set(tags) <= TAGS,
                        f'{nid}: invalid evidence tags')
                require(hypothesis in ('supported', 'refuted', 'open')
                        and (kind != 'question' or hypothesis == 'open'), f'{nid}: invalid hypothesis')
                node.update(evidence=tags, hypothesis=hypothesis)
            else:
                require('evidence' not in item and 'hypothesis' not in item, f'{nid}: unexpected finding')
            if kind == 'exp':
                node.update(conditions=string(exp['conditions']), limits=string(exp['limits']),
                            scripts=scripts)
            else:
                bind_addresses(item, node_runs)
                if 'addresses' in item:
                    node.update(space=item['space'], addresses=item['addresses'])
                relation = {'supported': 'supports', 'refuted': 'refutes'}.get(node.get('hypothesis'), 'records')
                self.edges.add((eid, relation, nid))
            self.nodes[nid] = node
        for edge in array(exp['edges']):
            require(isinstance(edge, list) and len(edge) == 3 and all(isinstance(s, str) for s in edge)
                    and edge[1] in RELATIONS, f'{eid}: invalid relation {edge}')
            require(self.nodes.get(edge[0], {}).get('experiment') == eid, f'{eid}: foreign edge source {edge}')
            require(tuple(edge) not in self.edges, f'duplicate relation {edge}')
            self.edges.add(tuple(edge))

    def context(self, focus, build, limit):
        require(focus in self.nodes, f'no registered information for {focus}')
        require(build in self.nodes[focus]['runs'], f'no registered information for {focus} on {build}')
        incident = sorted(e for e in self.edges if focus in (e[0], e[2])
                          and all(build in self.nodes[n]['runs'] for n in (e[0], e[2])))
        neighbors = sorted({n for a, _, b in incident for n in (a, b)} - {focus})
        selected = [focus] + neighbors[:limit - 1]
        edges = [e for e in incident if e[0] in selected and e[2] in selected][:64]

        def project(nid):
            node = dict(self.nodes[nid])
            node['runs'] = {build: node['runs'][build]}
            if 'addresses' in node:
                node['addresses'] = {build: node['addresses'][build]}
            return node

        return dict(focus=focus, build=build, scope=NOTICE, nodes=[project(n) for n in selected],
                    edges=edges, experiments=[project(n) for n in sorted(
                        {self.nodes[n]['experiment'] for n in selected})],
                    omitted_nodes=1 + len(neighbors) - len(selected),
                    omitted_edges=len(incident) - len(edges))

    def impact(self, path):
        # Propagate only declared dependencies and experiment membership, per build.
        path = Path(path).as_posix()
        affected = set()
        for build in PACKAGES:
            hits = {n for n, v in self.nodes.items() if n.startswith('exp.') and build in v['runs']
                    and path in [MANIFEST, v['source'].split('#')[0], *v['scripts']]}
            previous = set()
            while hits != previous:
                previous = hits.copy()
                hits.update(n for n, v in self.nodes.items() if v['experiment'] in hits and build in v['runs'])
                hits.update(a for a, rel, b in self.edges if rel in ('depends_on', 'limited_by') and b in hits
                            and build in self.nodes[a]['runs'])
                hits.update(b for a, rel, b in self.edges if rel in ('supports', 'refutes') and a in hits
                            and build in self.nodes[b]['runs'])
            affected.update(self.nodes[n]['experiment'] for n in hits if n.startswith('claim.'))
            affected.update(n for n in hits if n.startswith(('exp.', 'claim.')))
        order = sorted(affected, key=lambda n: (self.nodes[n]['experiment'], not n.startswith('exp.'), n))
        return [self.nodes[n] for n in order]


def annotation(node):
    if 'hypothesis' in node:
        return ' [' + ', '.join(node['evidence']) + ' / ' + node['hypothesis'] + ']'
    if 'space' in node:
        addresses = ', '.join(f'{b}={v}' for b, v in node['addresses'].items())
        return f" [{node['space']} {addresses}]"
    return ''


def render_context(view, fmt):
    if fmt == 'json':
        print(json.dumps(view, indent=2, ensure_ascii=False))
        return
    build = view['build']
    omitted = f"Truncated: {view['omitted_nodes']} neighbors, {view['omitted_edges']} relations omitted."
    is_short = view['omitted_nodes'] or view['omitted_edges']
    if fmt == 'mermaid':
        # Node IDs are internal to this diagram. Quote data using Mermaid entities.
        def label_lines(value):
            escaped = [re.sub(r'[^\w .,:/+=?–-]', lambda m: f'#{ord(m[0])};', line)
                       for line in wrap(value, width=58)]
            return '<br/>'.join(escaped)
        print('flowchart TD')
        print('  %% ' + NOTICE)
        ids = {}
        for i, n in enumerate(view['nodes']):
            key = ids[n['id']] = f'n{i}'
            run = n['runs'][build]
            label = f"{n['id']} • {n['label']}{annotation(n)} • {build} reported {run['status']}"
            print(f'  {key}["{label_lines(label)}"]')
            source = quote(n['source'], safe='/#')
            print(f'  click {key} "{source}" "Open source section"')
        for a, rel, b in view['edges']:
            print(f'  {ids[a]} -->|{rel}| {ids[b]}')
        for i, exp in enumerate(view['experiments']):
            note = f"{exp['id']} • Conditions: {exp['conditions']} Limits: {exp['limits']}"
            print(f'  scope{i}["{label_lines(note)}"]')
            member = next(n['id'] for n in view['nodes'] if n['experiment'] == exp['id'])
            print(f'  {ids[member]} -.- scope{i}')
            print(f'  %% {exp["runs"][build]["module"]} {exp["runs"][build]["sha256"]} | '
                  + ', '.join(exp['scripts']))
        if is_short:
            print(f'  truncated["{omitted}"]')
        if not view['edges'] and not is_short:
            print('  %% No registered relations for this build.')
        return
    print(f"{view['focus']} ({build}) — {NOTICE}")
    for node in view['nodes']:
        print(f"  {node['id']}{annotation(node)} — {node['label']} ({node['experiment']})")
        print(f"    {node['source']}")
    for a, rel, b in view['edges']:
        print(f'  {a} {rel} {b}')
    if not view['edges'] and not is_short:
        print('No registered relations for this build.')
    for exp in view['experiments']:
        run = exp['runs'][build]
        print(f"{exp['id']} — reported {run['status']} on {build}, {run['module']} "
              f"at {run['load_base']}, SHA-256 {run['sha256']}")
        print(f"  Conditions: {exp['conditions']}\n  Limits: {exp['limits']}")
        print(f"  {exp['source']} | " + ', '.join(exp['scripts']))
    if is_short:
        print(omitted)


def listing(rows, limit):
    print(NOTICE)
    for n in rows[:limit]:
        print(f"{n['id']}{annotation(n)} — {n['label']} ({n['source']})")
    if len(rows) > limit:
        print(f'Truncated: {len(rows) - limit} entries omitted.')
    if not rows:
        print('No matching information registered.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('validate', help='check all registered metadata and source links')
    index = commands.add_parser('index', help='find registered IDs by ID or label')
    index.add_argument('match', nargs='?', default='', help='substring of ID or label')
    ctx = commands.add_parser('context', help='show one hop in either direction and its sources')
    ctx.add_argument('id')
    ctx.add_argument('--build', choices=PACKAGES, required=True)
    ctx.add_argument('--format', choices=('text', 'json', 'mermaid'), default='text')
    impact = commands.add_parser('impact', help='list registered experiments and claims to review')
    impact.add_argument('path', help='repository-relative file path')
    for command in (index, ctx, impact):
        command.add_argument('--limit', type=int, default=24, metavar='1..32')
    args = parser.parse_args()
    if not 1 <= getattr(args, 'limit', 1) <= 32:
        parser.error('--limit must be between 1 and 32')
    graph = Graph(ROOT)
    if args.command == 'validate':
        counts = Counter(n.split('.')[0] for n in graph.nodes)
        print('Valid: ' + ', '.join(f'{v} {k}' for k, v in sorted(counts.items()))
              + f', {len(graph.edges)} relations.')
    elif args.command == 'index':
        match = args.match.casefold()
        listing([n for n in graph.nodes.values() if match in (n['id'] + ' ' + n['label']).casefold()],
                args.limit)
    elif args.command == 'impact':
        path = Path(args.path)
        if path.is_absolute():
            path = path.resolve().relative_to(ROOT)
        listing(graph.impact(path), args.limit)
    else:
        render_context(graph.context(args.id, args.build, args.limit), args.format)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f'research graph: {error}')
