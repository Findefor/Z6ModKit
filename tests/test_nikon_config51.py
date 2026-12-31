"""Small synthetic CONFIG history; no firmware or saved trace required."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_config51 as config


def history(build):
    rows = []
    request = config.REQUEST[build]
    header = config.CODE[build][5]
    field = config.TARGET
    device, worker = 0xc1801edc, 0xc2379584

    def fc(tag, stamp, cpu=1, **values):
        regs = [0]*15
        for key, value in values.items():
            regs[int(key[1:])] = value
        rows.extend([f'T49 {stamp}', f'FC {cpu} {tag}51 ' + ' '.join(map('{:x}'.format, regs))])

    def config_call(start, initial):
        cpu = int(not initial)
        param = field-0x46a
        section = param+0x380
        fc('req', start, cpu, r0=param, r4=request)
        rows.extend([f'S51 {start} {cpu} {header+0x1e:x} {request+0x35c:x} 4 {param:x}',
                     f'S51 {start+1} {cpu} {header+0xd0:x} {request+0x384:x} 1 2'])
        fc('sec', start+2, cpu, r3=section, r5=worker, r7=param, r9=request)
        if initial:
            fc('helper', start+3, 0, r0=request, r1=worker)
            fc('pick', start+4, 0, r0=request, r1=section)
            rows.append(f'G51 {start+4} 0 {config.HELPER[build]+8:x} {request+0x384:x} 1 2')
            fc('set', start+5, 0, r0=1, r1=section)
            rows.append(f'S51 {start+5} 0 {config.HELPER[build]+0x14:x} {field:x} 1 1')
        fc('cfg', start+6, r0=device, r1=worker, r2=int(initial))
        fc('table', start+7, r0=device, r1=worker+0x618 if initial else 0)
        if initial:
            rows.extend(f'RGB33 {start+8+i} 0 {i} 4 digest' for i in range(6))
        fc('secget', start+14, r4=device, r5=worker)
        fc('read', start+15, r4=field-6, r5=device)
        rows.append(f'G51 {start+15} 1 {config.READ[build]:x} {field:x} 1 {int(initial)}')
        fc('write', start+63, r1=int(initial), r2=config.BANK+0xe14, r4=field-6)
        rows.append(f'M51 {start+55} 1 0 e14 4 {int(initial)}')

    config_call(100, True)
    rows.append('P49 170 start49 0 0 15 0 0 c3c5a040 5 6 10000')
    fc('start', 171, r0=device, r1=worker-0x1c)
    fc('arm', 172, r0=1, r2=config.BANK+8, r4=device)
    rows.append('M51 172 1 0 8 4 1')
    for off, value in zip((*config.CONTROLS[:-1], 0x4c8), (2, 0, 0, 2, 3024)):
        rows.append(f'M51 173 1 0 {off:x} 4 {value:x}')
    for i, y in enumerate(config.RING):
        rows.extend([f'M51 174 1 0 {0x488+4*i:x} 4 {y:x}',
                     f'M51 174 1 0 {0x498+4*i:x} 4 {y+3417120:x}'])
    for number, stamp in enumerate((180, 190, 195, 270), 1):
        if number == 2:
            rows.append(f'S51 185 0 {config.ZERO[build]:x} {field-2:x} 4 0')
            rows.append(f'S51 186 0 {config.ZERO[build]+4:x} {field-2:x} 4 0')
        if number == 4:
            config_call(200, False)
        rows.extend([f'F51 {stamp} 1 0 {number+2} {int(number < 4)}',
                     f'VF {stamp} job {number} 0 3040 12 4 4 2014 1130 3024 a b'])
    return rows


class Configuration(unittest.TestCase):
    def test_controls(self):
        for build in config.CODE:
            lines = history(build)
            result = config.timeline(build, lines)
            self.assertEqual([frame[-1] for frame in result['frames']], [1, 1, 1, 0])
            self.assertEqual(result['writes'], 2)
            for prefix in ('S51 100 ', 'S51 101 ', 'G51 104 ', 'S51 105 ', 'M51 172 ',
                           'S51 185 ', 'S51 186 ', 'S51 201 ', 'G51 215 ', 'M51 255 '):
                with self.subTest(build=build, missing=prefix), self.assertRaises(ValueError):
                    config.timeline(build, [s for s in lines if not s.startswith(prefix)])

    def test_foreign_owner(self):
        for build in config.CODE:
            lines = history(build)
            for old, new in (('M51 172 1 0', 'M51 172 1 1'), ('c3c5ade6 1 0', 'c3c5dde6 1 0'),
                             (' 1 1', ' 1 0'), (' 4 c3c5a97c', ' 4 c3c5d97c')):
                with self.subTest(build=build, old=old), self.assertRaises(ValueError):
                    config.timeline(build, [s.replace(old, new) for s in lines])


if __name__ == '__main__':
    unittest.main()
