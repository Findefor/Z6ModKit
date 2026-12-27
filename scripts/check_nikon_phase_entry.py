"""Recheck stock REC phase posts and history transfers, not just a sampled phase number."""
import argparse
import json
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

from check_nikon_routes import comparisons, decision, digest, graph, host_status, life, MASTER, observations, SEALED
from check_nikon_routes import require, timeline
from relink_nikon_mode10 import EXPECTED

PILOT = '5091e2441bb29c03fa0f493d0481456b1b59e1796023cede4045c225afb2f60b'

# Full or filtered log including the final manifest. A filtered boot is never a W1 proof.
LOG = {
    '170T': '1a383af76e15f27744d89e3199fff48521271e916d64bafba3ae0d013477ef7f',
    '170V': '71217ac1a16226be7c82f74a903c34471ac1956cbce13c047424ec29937b19a3',
    '162U': 'e34558214bcc9c5328af89fb4deb3e89d41fe7d122fcfb0e9b345810d4203095',
    '162L': 'd78ba37fc5f7729b43c8f099bada118e4683e6e00e442ae949c39bc0ae8b3b14',
}


def boot(folder, name):
    build = 'C1.'+name[1:3]
    log = folder/'points.log'
    require(digest(log) == LOG[name], 'foreign boot')
    lines = log.read_text().splitlines()
    cfg = json.loads((folder/'fixture.json').read_text())
    require(json.loads(lines[-1]) == cfg and cfg['build'] == build and cfg['master'] == MASTER[name[:3]]
            and cfg['pin'] == '663416a2eebf9ea67c6e4fd3bfe5e05606525975'
            and cfg['binary'] == EXPECTED[{'170T': 'source', '170V': 'source32'}.get(name, 'source162')]
            and cfg['end_at'] == 48 and cfg['arm'] == 'drop' and cfg['dump_w1'] == (name in ('170T', '162U'))
            and cfg['schedule'] == {'170T': 'double_162', '170V': 'same_pair',
                                    '162U': 'resume', '162L': 'single_162'}[name]
            and host_status(cfg) == 'PASS', 'changed setup or host termination')
    require([l for l in lines if l.startswith('Case: ')] ==
            ['Case: '+build+' defaults', 'Case: '+build+' record']
            and not any(' fault ' in l[:28] or 'VTIME-ERROR' in l for l in lines), 'probe failure')
    lines = lines[lines.index('Case: '+build+' record'):]
    require([s for s in lines if s.startswith('LAB-HPD ')] ==
            ['LAB-HPD 1 22000', 'LAB-HPD 0 36000'] and '  VTIME-AT 48' in lines,
            'different input schedule')
    for f in ('ddc.jsonl', 'events.jsonl', 'run.json'):
        require(digest(folder/f) == cfg['final'][f], 'cross-run events')
    events, trace = ([json.loads(v) for v in (folder/f).read_text().splitlines()]
                     for f in ('events.jsonl', 'ddc.jsonl'))
    run = json.loads((folder/'run.json').read_text())
    require(run['events'] == events and not any(r[0] == 'probe_error' for r in events+trace)
            and all(run[k] == cfg[k] for k in ('build', 'master', 'pin', 'case')), 'unbound events')
    rows = life.bind(lines, trace, cfg['sites'], cfg['cells'], [e for e in events if e[0] == 'key4'])
    return cfg, lines, rows, events, timeline(rows, trace)


def original(image, build):
    """Check all three actual callsites, dispatch, three stores and the format-1 gate."""
    from hashlib import sha256
    require(sha256(image).hexdigest() == MASTER['1'+build[-2:]], 'unknown ROM')
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    delta = 0x974 * (build == 'C1.62')

    def op(address):
        offset = address-delta-0x10020000
        ins = next(md.disasm(image[offset:offset+4], address-delta))
        return ins.mnemonic+' '+ins.op_str

    require(all(op(addr) == 'bl #'+hex(0x1031624c-delta)
                for addr in (0x10320c70, 0x103240c6, 0x1031a182))
            and op(0x10315624) == 'blx r1' and op(0x10319984) == 'ldrb r0, [r0, #9]'
            and op(0x103199a2) == 'strb r3, [r1, #0x12]'
            and op(0x103195ae) == 'strb.w r7, [r8, #0x12]'
            and op(0x103199cc) == 'strb r0, [r1, #0x12]'
            and op(0x103240aa) == 'ldr.w r0, [r4, #0x144]'
            and op(0x10322370) == 'ldrb r0, [r7, #0x12]'
            and op(0x10322372) == 'cmp r0, #2', 'different phase instructions')
    return delta


def dispatch(lines, rows, build, delta):
    sites = (0x1031624c, 0x1031627a, 0x1031627e, 0x10315624, 0x10319988,
             0x103199a2, 0x103199a4, 0x103195ae, 0x103195b2, 0x103199cc, 0x103199ce)
    cb = 0x10319979-delta
    d = decision.SITES[build].dispatcher
    phases = life.pick(rows, 'phase')
    hits = graph.between(lines, 0, len(lines), [p-delta for p in sites])
    calls = [r for r in hits if r['pc'] == sites[0]-delta and r['regs'][0] == cb]
    gets = [r for r in hits if r['pc'] == sites[3]-delta and r['regs'][1] == cb]
    require(len(calls) == len(gets) == len(phases) >= 3, 'lost or pending phase')
    result = []
    for j, lr in enumerate((0x10320c75, 0x103240cb, 0x1031a187)):
        call, receive = calls[j], gets[j]
        put, ret = hits[hits.index(call)+1:hits.index(call)+3]
        select, before, after = hits[hits.index(receive)+1:hits.index(receive)+4]
        batch = [call, put, ret, receive, select, before, after]
        require([h['pc']+delta for h in batch] == list(sites[:5]+sites[5+2*j:7+2*j])
                and all(h['cpu'] == 0 for h in batch)
                and all(a['index'] < b['index'] for a, b in zip(batch, batch[1:]))
                and (not j or result[-1]['end'] < call['index']), 'unrelated phase events')
        value = (j+1)*256
        args, packet, get = (r['regs'] for r in (call, put, receive))
        require(args[2:4] == [2, 0] and args[14] == lr-delta and args[1] == args[13]+4*bool(j)
                and call['stack'][int(bool(j))] & 65535 == value
                and packet[1] == packet[13] == args[13]-0x70 and packet[2] == 92
                and put['stack'][:3] == [cb, 0, value] and ret['regs'][0] == 1
                and ret['regs'][13] == packet[13], 'different call, packet or return')
        tx, rx = ([int(x, 16) for x in lines[h['index']+2].split()[2:]] for h in (put, receive))
        require(lines[put['index']+2].startswith('PH40 put ') and tx == packet[:3]+[value, args[14]]
                and lines[receive['index']+2].startswith('PH40 get ') and rx[:3] == [get[0], cb, value]
                and rx[3] >> 16 & 255 == j and phases[j]['regs'][:2] == [get[0], cb]
                and select['regs'][:3] == [j+1, d, 0]
                and before['regs'][8 if j == 1 else 1] == d
                and before['regs'][(3, 7, 0)[j]] == j+1
                and [h['phase'] for h in batch] == [j]*6+[j+1], 'different dispatcher or phase store')
        item = dict(post=graph.bracket(lines, call['index']), callback=phases[j]['t'],
                    store=graph.bracket(lines, before['index']), registered=before['registered'],
                    end=after['index'])
        if j == 1:
            token = 'MC40 factory %x ' % args[4]
            candidates = [s.split() for s in lines[:call['index']] if s.startswith(token)]
            f = candidates[-1]
            require(int(f[5], 16) == call['stack'][2] and args[5] == d and args[9] == 2,
                    'unbound phase-two frame')
            item.update(frame=[int(f[n], 16) for n in (3, 4, 6, 7)])
        result.append(item)
    return [{k: v for k, v in r.items() if k != 'end'} for r in result]


def transfer(p, q, effective, merged):
    require(p.candidate == q.candidate and q.prior == effective.prior, 'foreign prior or candidate')
    if merged:
        require(q.prior == decision.transferred(p.prior, p.candidate) and
                effective.candidate == q.prior[:0x2be4]+q.candidate[0x2be4:0x2bec]+q.prior[0x2bec:],
                'missing selective or reverse copy')
    else:
        require(p.prior == q.prior and effective.candidate == p.candidate, 'unexpected transfer')


def candidates(lines, build, *, full=False):
    s = decision.SITES[build]
    fmt = s.entry+0x2ac
    results, counter = [], 0
    if full:
        # 162U straddles the older compact capture's upper bound. Consume to end.
        start = next(n for n, line in enumerate(lines) if line.startswith('TP ')
                     and int(line.split()[1]) >= 35_900_000_000)
        groups = ((start+g[0].line-1, g) for g in decision.calls(lines[start:], s))
    else:
        groups = comparisons(lines, build)
    for pos, group in groups:
        (pre, post, cmp, ret), _ = decision.bind(group, s)
        p = pre.snap
        if p.d[3] != 21:
            continue
        path = {h.pc: h.regs[0] for h in group[:group.index(cmp)]}
        phase = p.d[0x12]
        if p.candidate[0x50b] != 140:
            if phase >= 2 and path.get(fmt) == 0 and not post.regs[0]:
                counter += 1
            continue
        require(p.prior[0x50b:0x50e] == b'\x80'*3 and p.candidate[0x50b:0x50e] == b'\x8c\x88\x84'
                and path[fmt] == 1 and p.d[0x14] == path[fmt+6] == 0 and path[fmt+26] == 0
                and path[fmt+34] == phase and post.regs[0] == int(phase >= 2)
                and ret.snap[3:] == cmp.snap[3:], 'different format-1 gate')
        transfer(p, post.snap, cmp.snap, post.regs[0])
        results.append(dict(time=graph.bracket(lines, pos), phase=phase, copied=post.regs[0],
                            rate=[b[0xd4] for b in (p.prior, p.candidate)], compare=ret.regs[0],
                            lane=p.candidate[0xac], effective=cmp.snap.candidate[0x46e]))
    return results, counter


def isolate(image, build, group, level):
    """Resume at the observed service return. Reconstruct only the six-word stock prologue."""
    from struct import pack
    u = decision.Uc(decision.UC_ARCH_ARM, decision.UC_MODE_THUMB)
    s = decision.SITES[build]
    (pre, post, cmp, ret), _ = decision.bind(group, s)
    entry, = [h for h in group if h.pc == s.entry+0x2c6]
    saved = pack('<6I', *pre.regs[4:9], s.partial+5)
    sp = entry.regs[13]
    a = pre.snap
    require(sp+len(saved) == pre.regs[13] and entry.regs[0] == 0 and
            entry.regs[4:9] == (a.new, a.old, 0, s.dispatcher, s.dispatcher), 'unknown gate entry')
    require(a.d[0x1b:0x1d] == bytes(2) and a.d[0x8c:0x90] == bytes(4)
            and a.d[0xd] == 0 and a.prior[0x2be4:0x2be8] == bytes(4), 'other reversal guard or payload')
    blocks = ((s.dispatcher, decision.replace_byte(a.d, 0x12, level)), (a.old, a.prior),
              (a.new, a.candidate), (sp-512, bytes(512)+saved))
    base = decision.BASE
    size = (len(image)+4095) & ~4095
    u.mem_map(base, size)
    u.mem_write(base, image)
    u.mem_protect(base, size, decision.UC_PROT_READ | decision.UC_PROT_EXEC)
    pages = set()
    for ptr, b in blocks:
        for page in range(ptr & ~4095, ptr+len(b), 4096):
            if page not in pages:
                pages.add(page)
                u.mem_map(page, 4096)
        u.mem_write(ptr, b)
    for reg, value in zip(decision.REGS, entry.regs):
        u.reg_write(reg, value)

    def check_read(uc, access, addr, n, value, arg):
        if not (base <= addr < base+len(image) or
                any(start <= addr and addr+n <= start+len(data) for start, data in blocks)):
            raise ValueError('unsampled load '+hex(addr))

    u.hook_add(decision.UC_HOOK_MEM_READ, check_read)

    def run(pc, limit):
        u.emu_start(pc | 1, limit, count=50000)
        require(u.reg_read(decision.UC_ARM_REG_PC) == limit and u.reg_read(decision.UC_ARM_REG_SP) == sp+24,
                'fragment did not return')
        return u.reg_read(decision.UC_ARM_REG_R0)

    partial = run(entry.pc, s.partial+4)
    q = a._replace(prior=bytes(u.mem_read(a.old, len(a.prior))), candidate=bytes(u.mem_read(a.new, len(a.candidate))))
    outcome = run(s.partial+4, s.compare+4)
    effective = a._replace(prior=bytes(u.mem_read(a.old, len(a.prior))), candidate=bytes(u.mem_read(a.new, len(a.candidate))))
    transfer(a, q, effective, partial)
    if a.d[0x12] == level:
        require((partial, outcome) == (post.regs[0], ret.regs[0]) and q[3:] == post.snap[3:]
                and effective[3:] == cmp.snap[3:], 'different from guest')
    mode = None if outcome else run(s.compare+4, s.compare+0x3a)
    if mode is not None:
        run(s.compare+0x3a, s.compare+(0x62 if mode == a.d[3] else 0x44))
        require(u.mem_read(s.dispatcher+3, 1)[0] == mode, 'wrong effective mode')
    if mode == 10 and level == 3:
        # Keep the whole copy produced by Nikon; setup is a second isolated experiment.
        import trace_nikon_mode_color as color
        machine = color.Native(image, color.BUILDS[build][1])
        fields = color.prepare(machine, build, effective.candidate)
        rgb = color.refresh(machine, build, image, True)
        require(fields['serialized'] == (1, 0) and fields['selected'] == (12, 20, 20)
                and rgb['stores'] == 618 and len(rgb['windows']) == 6,
                'different inherited setup')
    return [level, partial, effective.candidate[0x46e], outcome, mode]


def projection(path, early):
    """Match only the intersection of retained sites, never resort or normalize TP."""
    import collect_nikon_routes as old
    keep = (b'TP ', b'PX ', b'RGB33 ') if early else (b'TP ', b'PX ', b'RC39 ', b'DS39 ')+old.LATER
    with path.open('rb') as src:
        return [s for s in src if s.startswith(keep) or
                (not early and s.startswith((b'DC36 ', b'DH36 ')) and s.split(None, 2)[1] in old.NEW)]


def contrast(work, name, cfg):
    other = {'170T': 'mode10_40/170P', '170V': 'routes39/170V32',
             '162L': 'routes39/162R0', '162U': 'producer34/162C'}[name]
    root = work/other
    early = name == '162U'
    prev = json.loads((root/('replay/fixture.json' if early else 'fixture.json')).read_text())
    path = root.with_suffix('.log') if early else root/'points.log'
    if early:
        import check_nikon_reroute as audit
        seal = audit.BOOTS['162C'][0]
    else:
        seal = PILOT if name == '170T' else SEALED[root.name][-1]
    require(digest(path) == seal, 'changed baseline')
    with path.open('rb') as src:
        last = None
        for line in src:
            if line.startswith(b'{"arm"'):
                last = line
    require(last and json.loads(last) == prev and host_status(prev) == 'PASS', 'foreign partner setup')
    parent = root/'replay/record' if early else root
    for f in ('ddc.jsonl', 'events.jsonl', 'run.json'):
        require(digest(parent/f) == prev['final'][f], 'missing or changed partner ledger')
    a = projection(path, early)
    b = projection(work/'mode10_40'/name/'points.log', early)
    changed = {k for k in cfg.keys() | prev.keys() if cfg.get(k) != prev.get(k)}
    first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    if early:
        require(changed == {'binary', 'final'} and first < min(len(a), len(b)), 'missing timing anomaly')
    else:
        require(a == b and changed == ({'binary', 'dump_w1'} if name == '170T' else {'binary'}),
                'observer changed common events')
    return dict(lines=[len(a), len(b)], common_prefix=first, fixture_changes=sorted(changed))


def archives(root, build, image):
    names = ('170A0', '170V32') if build == 'C1.70' else ('162R0', '162V32')
    report = {}
    for name in names:
        cfg, lines, rows, clock = observations(root, name)
        outcomes, other = candidates(lines, build)
        rec = name == '162R0'
        require(len(outcomes) == (17 if rec else 1)
                and all((v['phase'], v['copied'], v['effective'], v['compare']) ==
                        (3 if rec else int(name == '170A0'), int(rec), int(rec), int(not rec))
                        for v in outcomes) and (not rec or other), 'unexpected STANDARD result')
        if name.endswith('V32'):
            require(outcomes[0]['rate'] == [6, 6], 'not a constant rate comparison')
        groups = [g for _, g in comparisons(lines, build)
                  if g[0].snap.d[3] == 21 and g[0].snap.candidate[0x50b] == 140]
        matrix = []
        for g in ([groups[0], groups[-1]] if rec else groups):
            result = [isolate(image, build, g, n) for n in range(4)]
            target = {1: 10, 5: 21}[g[0].snap.candidate[0xac]]
            require(result == [[0, 0, 0, 1, None], [1, 0, 0, 1, None],
                               [2, 1, 1, 0, target], [3, 1, 1, 0, target]], 'different phase contrast')
            matrix.append(result)
        report[name] = dict(isolated=matrix, timing=clock, first=outcomes[0], last=outcomes[-1],
                            count=len(outcomes), phase_only_negative=other)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=decision.SITES)
    parser.add_argument('master', type=Path)
    parser.add_argument('work', type=Path)
    a = parser.parse_args()
    image = a.master.read_bytes()
    delta = original(image, a.build)
    result = archives(a.work/'routes39', a.build, image)
    for name in LOG:
        if 'C1.'+name[1:3] != a.build:
            continue
        cfg, lines, rows, _, clock = boot(a.work/'mode10_40'/name, name)
        phases = dispatch(lines, rows, a.build, delta)
        require(phases[0]['callback'] < phases[1]['callback'] < clock['request'] <
                clock['judge'] < clock['start'] < phases[2]['callback'], 'different upper order')
        actual, _ = candidates(lines, a.build, full=name == '162U')
        expected = {'170T': [1, 21, 5, 65536], '170V': [1, 10, 5, 1],
                    '162L': [143, 21, 5, 65536], '162U': [1, 10, 1, 1]}
        require(phases[1]['frame'] == expected[name]
                and [p['registered'] for p in phases] == {'170T': [0, 0, 0], '170V': [0, 0, 1],
                                                         '162L': [1, 1, 1], '162U': [0, 0, 1]}[name],
                'different frame or registration at phase entry')
        if name != '162U':
            ref = result[{'170T': '170A0', '170V': '170V32', '162L': '162R0'}[name]]
            require((actual[0], actual[-1], len(actual)) == (ref['first'], ref['last'], ref['count']),
                    'changed comparison')
        else:
            require(len(actual) == 1 and actual[0]['phase'] == actual[0]['effective'] == 0
                    and actual[0]['lane'] == actual[0]['compare'] == 1, 'different early candidate')
        result[name] = dict(phases=phases, timing=clock, first=actual[0], observer=contrast(a.work, name, cfg))
        del lines
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
