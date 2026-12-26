"""Cold stage-34 controls with optional passive witnesses and one input contrast."""
import inspect
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import run_nikon_producer as producer
from run_nikon_hold_origin import block_id, PUSH_ID


def schedule(spec, deadline):
    """Keep earlier and later cadence and bytes. Use the actual board's ns conversion."""
    if deadline not in (37600, 38100):
        raise ValueError('unknown contrast')
    tokens, manifest, changed = [], [], 0
    for token in spec.split(';'):
        path, stamp = token.rsplit('@', 1)
        tag, digest = block_id(path)
        stamps = [stamp]
        if tag == PUSH_ID:
            if stamp != '11.6+2':
                raise ValueError('unexpected command 9 schedule')
            changed += 1
            if deadline != 37600:
                stamps = [f'{t/10:.1f}' for t in range(116, 376, 20)] + ['38.1', '39.6+2']
        for value in stamps:
            at, _, repeat = value.partition('+')
            tokens.append(path+'@'+value)
            for ns in range(int(float(at)*1e9), 48_000_000_001, int(float(repeat or 49)*1e9)):
                manifest.append([ns, list(tag), digest])
    if changed != 1:
        raise ValueError('not exactly one target')
    return ';'.join(tokens), sorted(manifest, key=lambda x: x[0])


def observe(producer, mode):
    previous = producer.source
    if mode == 'stop':
        import nikon_stream_stop_probe
        nikon_stream_stop_probe.install(producer)
    elif mode == 'cfg':
        import nikon_stream_cfg_probe as cfg
        sites = {**producer.OWNER, **producer.TASK,
                 **{k: cfg.SITES[k] for k in ('merge35', 'restore35', 'changed35', 'factory35', 'node77_35')}}
        producer.EXTRA.update(sites)

        def source():
            code = previous()
            setup = "    for tag, pc in sites.items():"
            marker = "                if self.tag.endswith('_message'):"
            if code.count(setup) != 1 or code.count(marker) != 1:
                raise ValueError('unexpected observer')
            code = code.replace(setup, '    cfg_sites = %r\n' % (list(sites),) +
                                setup + '\n        if tag in cfg_sites: continue')
            call = """                if self.tag == '0x3300' and not state['0x3300'] and cfg_sites:
                    for tag in cfg_sites:
                        hook = Observe('*%#x' % sites[tag], gdb.BP_HARDWARE_BREAKPOINT, internal=True)
                        hook.tag = tag
                    cfg_sites.clear()
                observe_cfg(state, reg, mem, cpu, snapshot, cells, self.tag)
"""
            return inspect.getsource(cfg.observe_cfg)+'\n'+code.replace(marker, call+marker)
        producer.source = source
    elif mode == 'writer':
        from run_nikon_drain_stage import finalization, TAGS
        from run_nikon_writer_closure import observe_writer, LAYOUT
        build = sys.argv[2]
        queue, points = LAYOUT[build]
        sites = {tag: finalization.SITES[tag][int(build == 'C1.62')] for tag in TAGS}
        staging = inspect.getsource(finalization.probes).replace("'events.jsonl'", "'stage.jsonl'")
        staging = staging.replace("'codec.264'", "'stage.264'")
        producer.source = lambda: (previous()+'\n'+staging+f'\nprobes({sites!r}, None)\n'+
                                   inspect.getsource(observe_writer)+f'\nobserve_writer({queue!r}, {points!r})\n')
    elif mode != 'wire':
        raise ValueError('unknown stream observer')


def main():
    mode = os.environ['LAB_STREAM']
    deadline = int(os.getenv('LAB_DUE', '37600'))
    observe(producer, mode)
    witness = producer.ddc.ProcessWitness

    class Inputs(witness):
        def Popen(self, cmd, *args, **kwargs):
            if isinstance(cmd, list) and '-qmp' in cmd and Path.cwd().name == 'record':
                env = kwargs['env']
                env['Z6II_EXMCU_PUSH'], timed = schedule(env['Z6II_EXMCU_PUSH'], deadline)
                with Path('../stream.json').open('x') as out:
                    json.dump(dict(observer=mode, deadline=deadline, timed=timed), out)
            return super().Popen(cmd, *args, **kwargs)

    with patch.object(producer.ddc, 'ProcessWitness', Inputs):
        producer.main()


if __name__ == '__main__':
    main()
