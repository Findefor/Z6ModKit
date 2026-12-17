"""Private, networkless control of the observer set, never of the codec clock."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch

import run_w8_selector as sel
import run_w8_input_predicate as pred
import run_w8_selector_input as inp


def probes(sites, cells):
    # GDB receives the same stop locations as the value observer in arm C
    # (or a stated subset). Count hits, never inspect the target fields here.
    import gdb
    import json
    log = open('events.jsonl', 'w', buffering=1)

    class Probe(gdb.Breakpoint):
        def stop(self):
            print(json.dumps([self.tag]), file=log)
            return False

    for tag, site in sites.items():
        if tag in ('changed', 'slot', 'status_write'):
            size = 'int' if tag == 'slot' else 'char'
            kind = gdb.WP_ACCESS if tag == 'slot' else gdb.WP_WRITE
            hook = Probe('*(unsigned %s*)%#x' % (size, site), gdb.BP_WATCHPOINT,
                         wp_class=kind, internal=True)
        else:
            hook = Probe('*%#x' % site, gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        hook.tag = tag


def observers(arm, build):
    primary = build == 'C1.70'
    if arm == 'A':
        return {}, probes
    if arm in ('B', 'B0', 'Bpc', 'status'):
        sites = inp.combined(sel.SITES, inp.SITES) if primary else inp.combined(sel.CONFIRM, inp.CONFIRM)
        if arm == 'B':
            return sites, inp.probes
        status = {'status_write': 0xc181c9c4 if primary else 0xc181c764}
        if arm == 'Bpc':
            return sites, probes
        if arm == 'status':
            return status, probes
        return {**sites, **status}, probes
    sites = pred.sites(build)
    if arm == 'C':
        return sites, pred.probes
    watch = dict(changed=0xc1d0d390 if primary else 0xc1d0a910, slot=0xc1807f9c)
    if arm == 'D':
        return {**sites, **watch}, probes
    if arm == 'PC':
        return sites, probes
    if arm == 'watch':
        return watch, probes
    names = arm.split(',')
    if len(set(names)) != len(names):
        raise ValueError('duplicate observer')
    available = {**sites, **watch}
    if not set(names) <= set(available):
        raise ValueError('unknown observer ' + arm)
    return {k: v for k, v in available.items() if k in names}, probes


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(4 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def acquire(build, arm, master, upstream, output):
    if 'LAB_LATE_CLOCK' in os.environ or [os.getenv(k) for k in ('LAB_BARS', 'LAB_BYTES')] != ['1', '1']:
        raise ValueError('use direct bars and byte tracing without clock overrides')
    sites, callback = observers(arm, build)
    prepare = sel.full.prepare

    def prepare_record(*args):
        data = prepare(*args)
        drive = data[0]
        main = drive.main

        def observe_start():
            if 'Z6II_XQD' in os.environ:
                paths = ['card.img', 'flash.img', '../scene.bin', '../defaults/factory.bin',
                         *sorted(str(p) for p in Path('exmcu').iterdir() if p.is_file())]
                fields = dict(arm=arm, build=build, pin=sel.full.PIN, keys=os.environ['Z6II_KEYS'],
                              master=digest(master), model=digest(os.environ['QEMU']),
                              sha256={s: digest(s) for s in paths})
                Path('initial.json').write_text(json.dumps(fields, indent=2)+'\n')
            return main()

        drive.main = observe_start
        return data

    with patch.multiple(sel, SITES=sites,
                        CONFIRM=sites, probes=callback), patch.object(sel.full, 'prepare', prepare_record):
        sel.capture(build, master, upstream, output, 'nlog_requested')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('arm')
    for key in ('master', 'upstream', 'output'):
        parser.add_argument(key, type=lambda s: Path(s).resolve())
    parser.add_argument('--build', choices=sel.full.MASTERS, default='C1.70')
    acquire(**vars(parser.parse_args()))
