"""Shared C responder driven by original HDMI register accesses in an offline slice."""
import argparse
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ

import check_nikon_admission as upper
from check_nikon_joint import (CASES, IRQ_PENDING, STACK, Input, Replay, edid, require_equal,
                               validate)
from check_nikon_profile import apply_saved_profile, validate_profile


@contextmanager
def responder():
    with TemporaryDirectory() as folder:
        path = Path(folder)/'ddc.so'
        subprocess.run(['cc', '-shared', '-fPIC', '-std=c11', '-Wall', '-Wextra', '-Werror',
                        str(Path(__file__).with_name('nikon_ddc_probe.c')), '-o', str(path)], check=True)
        lib = ct.CDLL(str(path))
        buf, number = ct.c_void_p, ct.c_uint
        lib.ddc_size.restype = ct.c_size_t
        lib.ddc_init.argtypes = [buf, ct.c_char_p, number, number]
        lib.ddc_read.argtypes = [buf, number]
        lib.ddc_write.argtypes = [buf, number, ct.c_ubyte]
        lib.ddc_counts.argtypes = [buf, ct.POINTER(number)]
        lib.ddc_init.restype = lib.ddc_write.restype = lib.ddc_counts.restype = None
        yield lib


class Controller:
    def __init__(self, lib, payload, case):
        if len(payload) != 256 or case.maximum_bytes not in range(257):
            raise ValueError('expected a two-block fixture and a bounded response window')
        self.lib = lib
        self.buf = ct.create_string_buffer(lib.ddc_size())
        lib.ddc_init(self.buf, payload, case.maximum_bytes, case.irq_status == 1)

    def read(self, address):
        return self.lib.ddc_read(self.buf, address)

    def write(self, address, value):
        self.lib.ddc_write(self.buf, address, value)

    def counts(self):
        values = (ct.c_uint * 4)()
        self.lib.ddc_counts(self.buf, values)
        return list(values)


class RegisterReplay(Replay):
    def __init__(self, build, image, case, lib, *, cpu=None, profile=None, dimension=1):
        super().__init__(build, image, case, cpu=cpu)
        self.device = Controller(lib, self.payload, case)
        self.selection, self.dimension = profile, dimension
        for start, end in ((0x20160414, 0x20160414), (IRQ_PENDING, IRQ_PENDING),
                           (0x2017f800, 0x2017f89c)):
            self.hooks.append(self.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE,
                                                self.mmio, begin=start, end=end))

    def mmio(self, cpu, action, address, size, value, _):
        require_equal('DDC access size', size, 1)
        if action == UC_MEM_READ:
            self.put(address, self.device.read(address), 1)
        else:
            self.device.write(address, value)

    def deliver_irqs(self):
        irq = self.irqs[0x84]
        require_equal('registered HDMI handler', irq, self.s.irq | 1)
        saved = self.cpu.context_save()
        try:
            while self.device.read(IRQ_PENDING):
                index = len(self.bursts)
                if index >= 32:
                    raise ValueError('unacknowledged or excessive requests')
                self.run(irq & ~1, stack=STACK-0x2000)
                require_equal('status echoed', self.device.counts()[2], index+1)
                self.bursts.append(self.commands[index][1])
        finally:
            self.cpu.context_restore(saved)

    def replay(self):
        row = super().replay()
        self.reported_class = row['sink']
        return row

    def prepare_output(self):
        super().prepare_output()
        if self.selection:
            apply_saved_profile(self, 'STANDARD')
            self.put(self.cell(0x12a4), int(self.selection == 'hlg'))

    def apply_format_request(self):
        if not self.selection:
            return super().apply_format_request()
        super().apply_format_request(((0xc01, self.dimension), (0xc02, 4)))


def transport(build, image, lib):
    results = {}
    for name, case in CASES.items():
        g = RegisterReplay(build, image, case, lib)
        row = g.replay()
        g.detach()
        validate(build, name, row)
        count = len(row['bursts'])
        require_equal('register traffic', g.device.counts(),
                      [len(row['commands']), count, count, 0 if case.irq_status == 1 else 8*count])
        results[name] = dict(counts=g.device.counts(), checks=row['block_checks'],
                             sink=row['sink'], parsed=row['parsed'], notice=row['notice'])
    return results


def matrix(build, image, lib):
    from nikon_behavior import load
    from nikon_differentials import transport_cases
    for case in transport_cases(load(), build):
        dimension, depth, tone = case['request']
        devices = []

        def factory(version, raw, cpu):
            g = RegisterReplay(version, raw, Input(depth=depth, request=int(tone == 'nlog')),
                               lib, cpu=cpu, profile=tone, dimension=dimension)
            devices.append(g)
            return g

        row = upper.probe(image, build, 'delivered', display_factory=factory)
        g, = devices
        saved = [g.word(g.cell(k)) for k in (0x126d, 0x126e, 0x12a4)]
        yield dict(request=[dimension, depth, tone], traffic=g.device.counts(),
                   saved=saved, parsed=g.parsed, report=g.reports, sink=g.reported_class, **row)


def verify_output(build, row):
    dimension, depth, tone = row['request']
    requested = [depth, int(tone == 'nlog'), int(tone == 'hlg')]
    require_equal('settings readback', row['saved'], requested)
    require_equal('DDC counts', row['traffic'], [32, 32, 32, 256])
    require_equal('parsed blocks', row['parsed'],
                  [sha256(edid(True)[i:i+128]).hexdigest() for i in (0, 128)])
    require_equal('classified sink', row['sink'], 1)
    require_equal('sink report', row['report'], [[0x4206101e, 1, 18]])
    ordinary = [140, 136, 132]
    fields = {'off': ordinary, 'nlog': [128]*3, 'hlg': [132, 130, 130]}['off' if depth else tone]
    picture = row['picture']
    require_equal('movie lane', picture['flags'], 4)
    require_equal('format', picture['format'], [0, dimension, 4])
    require_equal('depth and tone', picture['depth_tone'],
                  [depth, 0, *(requested[1:] if not depth else [0, 0])])
    require_equal('converted profile fields', picture['converted'], fields)
    modes = {'8': (6, 16), 'off': (7, 17), 'nlog': (21, 23), 'hlg': (25, 27)}
    require_equal('native mode and job', row['output_job'],
                  [modes['8' if depth else tone][dimension-1], 8 + dimension])
    if depth or tone == 'off':
        validate_profile(build, 'STANDARD', True, picture)
    else:
        require_equal('override pointer', picture['preset_pointer'],
                      {'C1.70': 0x119ee338, 'C1.62': 0x119d59e8}[build])


def verify_request(build, row):
    verify_output(build, row)
    upper.validate_admission(build, 'delivered', row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-170', type=Path)
    parser.add_argument('--master-162', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not __debug__ or not (args.master_170 or args.master_162):
        parser.error('use a pinned stock master and enable assertions')
    results = {}
    with responder() as lib:
        for build, path in [('C1.70', args.master_170), ('C1.62', args.master_162)]:
            if path:
                image = path.read_bytes()
                controls = transport(build, image, lib)
                rows = list(matrix(build, image, lib))
                for row in rows:
                    verify_request(build, row)
                results[build] = dict(transport=controls, matrix=rows)
                if not args.json:
                    print(f'{build}: PASS {len(controls)} DDC controls; {len(rows)} unmounted refusals')
    if args.json:
        print(json.dumps(results, sort_keys=True))


if __name__ == '__main__':
    main()
