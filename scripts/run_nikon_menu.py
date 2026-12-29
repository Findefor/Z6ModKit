"""Button-only offline runs. Observe the actual QEMU panel at virtual barriers."""
from hashlib import sha256
import os
from pathlib import Path
import sys
import threading
import time
from unittest.mock import patch

import run_nikon_stream as stream
from run_nikon_ownership44 import PLUGIN


def panel(drive, times):
    previous, template, command = drive.timeline, drive.gdb_script, drive.qmp
    clocks = {round(t*1000): t for t in times}
    if len(clocks) != len(times):
        raise ValueError('duplicate screen time')
    out = Path('/out')

    def timeline(*args):
        events, pauses = previous(*args)
        if Path.cwd().name != 'record':
            return events, pauses
        if not all(10 < t < max(pauses) and t not in pauses for t in times):
            raise ValueError('wrong screen times')
        return sorted(events+[(t, 'pause', None) for t in times], key=lambda v: v[0]), sorted(pauses+list(times))

    def gdb_script(target, events):
        code = template(target, events)
        if Path.cwd().name == 'record':
            for stamp, t in clocks.items():
                anchor = "print('VTIME-AT %g')" % t
                if code.count(anchor) != 1:
                    raise ValueError('missing pause')
                point = str(out/f'screen-{stamp}')
                code = code.replace(anchor, anchor+f"""
_select_master()
def words45(addr,n):
    return [int.from_bytes(gdb.selected_inferior().read_memory(addr+4*k,4),'little') for k in range(n)]
try:
    older45={int(os.getenv("LAB_LANE")=="162")}
    table45=words45((0xc201bdd8,0xc20191fc)[older45],4)
    queue45=words45(words45((0xc181c598,0xc181c338)[older45],1)[0],4)
    active45=words45(words45(queue45[3]+(queue45[2]-1)*4,1)[0],11) if queue45[2] else []
    with open('{point}.txt','x') as out45:
        for a45 in [table45, queue45, active45, words45((0xc18526cc,0xc1852270)[older45],6),
                    words45(0x1001f100,1), words45(0xd100f000,2),
                    words45(0xd100f008,7*min(words45(0xd100f004,1)[0],48)),
                    words45(table45[2],11), words45((0xc2028884,0xc2025c98)[older45]+294*12,3),
                    [words45((0xc1868a82,0xc1868602)[older45],1)[0]&255,
                     words45((0xc23780cc,0xc237544c)[older45],1)[0]]]:
            print(*map(hex,a45),file=out45)
except Exception as e:
    print('PANEL45 no page',str(e))
open('{point}.request','x').close()
for _ in range(6000):
    if os.path.exists('{point}.done'):
        break
    time.sleep(0.01)
else:
    raise RuntimeError('missing panel response')
""")
        return code

    def shots(f):
        for stamp in sorted(clocks):
            path = out/f'screen-{stamp}'
            while not path.with_suffix('.request').exists():
                time.sleep(.025)
            try:
                reply = command(f, 'screendump', filename=str(path.with_suffix('.ppm')))
                if 'return' not in reply:
                    raise ValueError(str(reply))
                ppm = path.with_suffix('.ppm').read_bytes()
                words = path.with_suffix('.txt').read_bytes()
                print('PANEL45', stamp, sha256(ppm.split(b'\n', 3)[-1]).hexdigest(),
                      sha256(words).hexdigest(), flush=True)
            except Exception as e:
                print('PANEL45 error', str(e), flush=True)
            finally:
                path.with_suffix('.done').touch(exist_ok=False)

    def qmp(f, cmd, **args):
        reply = command(f, cmd, **args)
        if Path.cwd().name == 'record' and cmd == 'qmp_capabilities':
            threading.Thread(target=shots, args=(f,), daemon=True).start()
        return reply
    drive.timeline, drive.gdb_script, drive.qmp = timeline, gdb_script, qmp


def schedule(scenario):
    keys = "v@20,m@24,left@25,down@25.6,down@26.2,right@26.8,down@27.4,right@28,left@29,m@30"
    times = (23.8, 24.9, 25.5, 26.1, 26.7, 27.3, 27.9, 28.9, 29.9, 31.0)
    end = 32
    if scenario == 'native':
        keys = keys.split(',down@27.4')[0]+''.join(f',down@{27.3+.32*k:.2f}' for k in range(14))
        keys += ',right@32,down@32.6,left@33.2,right@33.8,down@34.4,ret@35,right@35.6,left@36.2,left@36.8,m@37.4'
        times = (31.85, 32.5, 33.1, 33.7, 34.3, 35.5, 36.1, 37.3, 38.2)
        end = 39
    elif scenario in ('toggle', 'verify', 'sidebar', 'early', 'triple', 'restart'):
        keys = keys.split(',down@27.4')[0]
        keys += ',right@27.4,up@28,left@28.6,right@29.2,up@29.8,ret@30.4'
        times = (23.8, 27.3, 27.9, 28.5, 29.1, 29.7, 30.3, 30.9)
        if scenario == 'verify':
            keys += ',right@31,ret@31.6,right@32.2,down@32.8,ret@33.4'
            keys += ''.join(f',down@{34+.32*k:.2f}' for k in range(15))
            keys += ',right@39,down@39.6,ret@40.2,right@40.8,up@41.4,ret@42,left@42.6,m@43.2'
            times += (31.5, 32.1, 33.3, 33.9, 38.9, 39.5, 40.7, 41.3, 42.5, 43.1, 44.1)
            end = 45
        elif scenario == 'toggle':
            keys += ',right@31,down@31.6,ret@32.2,left@32.8,m@33.4'
            times += (31.5, 32.1, 32.7, 33.3, 34.3)
            end = 35
        elif scenario == 'restart':
            keys += ',left@31,m@31.6,v@34,v@37,m@40,left@40.6,right@41.2,right@41.8'
            keys += ',left@42.4,left@43,m@43.6'
            times += (33.0, 36.5, 39.5, 41.7, 42.3, 43.5, 44.8)
            end = 46
        else:
            keys += ',m@31,r@35,r@38,r@42,r@44.92,m@48,left@48.6,right@49.2,right@49.8,down@50.4,ret@51,m@51.6,r@55,r@57.92'
            if scenario in ('early', 'triple'):
                # On this new first row MENU alone moves focus to the sidebar.
                keys = keys.replace('m@31,', 'left@31,m@31.6,').replace('m@51.6,', 'left@51.6,m@52.2,')
            times += (33.0, 37.5, 41.5, 44.6, 47.8, 48.5, 49.1, 49.7, 50.3, 50.9, 51.5, 54.0, 57.6, 61.5)
            end = 63
            if scenario == 'triple':
                # Wait for the live view to return before the third REC.
                keys = keys.replace('r@55,r@57.92', 'r@57.92,r@61.92')
                times += (65.0,)
                end = 66
    elif scenario != 'stock':
        raise ValueError('unexpected scenario')
    return keys, times, end


def main():
    ddc = stream.producer.ddc
    scenario = os.environ['LAB_UI45']
    lane = os.environ['LAB_LANE']
    keys, times, end = schedule(scenario)
    full = scenario in ('sidebar', 'early', 'triple')
    plugin = Path('/observer.so')
    if lane not in ('170', '162') or 'LAB_EVERY43' in os.environ or 'LAB_DIRECT42' in os.environ:
        raise ValueError('invalid comparison')
    if os.environ.get('LAB_SESSION43') != ('A' if scenario in ('stock', 'native') else 'M0'):
        raise ValueError('no boot selection allowed')
    if full and sha256(plugin.read_bytes()).hexdigest() != PLUGIN:
        raise ValueError('unexpected observer')

    class Observer(ddc.ProcessWitness):
        def Popen(self, cmd, *args, **kwargs):
            if full and isinstance(cmd, list) and '-qmp' in cmd and Path.cwd().name == 'record':
                cmd = [cmd[0], '-plugin', f'{plugin},build=C1.{lane[1:]}', *cmd[1:]]
            return super().Popen(cmd, *args, **kwargs)

    prepare = ddc.full.prepare
    original = stream.schedule

    def wire(spec, deadline):
        tokens, manifest = original(spec, deadline)
        # Keep the actual recurring EX commands identical. Extend only
        # their observation manifest beyond the historical 48 s window.
        tail = []
        for item in tokens.split(';'):
            path, stamp = item.rsplit('@', 1)
            first, _, repeat = stamp.partition('+')
            if repeat:
                tag, digest = stream.block_id(path)
                for ns in range(int(float(first)*1e9), end*10**9+1, int(float(repeat)*1e9)):
                    if ns > 48*10**9:
                        tail.append([ns, list(tag), digest])
        return tokens, manifest+sorted(tail, key=lambda x: x[0])


    def prepared(*args):
        data = prepare(*args)
        drive = data[0]
        driver = drive.main

        def start():
            if Path.cwd().name == 'record' and scenario not in ('stock', 'native'):
                blob = Path('/menu.bin').read_bytes()
                if not 0 < len(blob) < 0xe000:
                    raise ValueError('guest code overlaps state')
                print('INIT45', lane, sha256(blob).hexdigest(), len(blob), flush=True)
                sys.argv.extend(['--load-before', '0xd1000000:/menu.bin', '--poke-before-at', '21',
                                 '--late-call', '22:0xd1000000'])
            return driver()

        drive.main = start
        panel(drive, times)
        return data

    with patch.object(stream, 'schedule', wire), \
         patch.object(ddc, 'ProcessWitness', Observer), \
         patch.object(ddc.full, 'prepare', prepared), \
         patch.dict(ddc.SCHEDULES, after_wide=keys), \
         patch.dict(ddc.LONG_KEYS, after_wide=keys), \
         patch.dict(ddc.EXTENDED_ENDS, after_wide=end):
        stream.main()


if __name__ == '__main__':
    main()
