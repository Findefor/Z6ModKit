"""Passive panel witnesses for the existing offline stream runner (no new inputs)."""
import inspect
import sys
from unittest.mock import patch

# Runtime Thumb PCs: C1.70, C1.62. Separate output, status and GUI notification.
POINTS = {
    'sample': (0x1047376E, 0x1047289A), 'seed': (0x104736CE, 0x104727FA),
    'commit': (0x104736F8, 0x10472824), 'notify': (0x10473702, 0x1047282E),
    'receive': (0x1044CDD8, 0x1044BF18), 'forward': (0x1044CDEE, 0x1044BF2E),
    'switch': (0x1054297E, 0x1053EE06), 'first': (0x106348C2, 0x10638E52),
    'depth': (0x106347E6, 0x10638D76), 'permission': (0x106347F2, 0x10638D82),
    'candidate': (0x10634FA6, 0x1063952C), 'getter': (0x1063ADB4, 0x1063F2DC),
    'second': (0x106348F6, 0x10638E86), 'compare': (0x10634902, 0x10638E92),
    'branch': (0x10542A02, 0x1053EE8A), 'early': (0x10542A7C, 0x1053EF04),
    'mask': (0x1063634A, 0x1063A872), 'late': (0x10543D9E, 0x10540226),
    'late_result': (0x10543DA2, 0x1054022A), 'disable': (0x106362C0, 0x1063A7E8),
    'status_store': (0x104ACD7C, 0x106376C4), 'status_alt': (0x104AC1A2, 0x10636AEA),
    'clear': (0x10356398, 0x1035545C),
}


def panel(sites, i):
    """Stop only at enumerated instructions. No MMIO reads or inferior writes."""
    import gdb
    import json
    log = open('panel38.jsonl', 'x', buffering=1)
    output = (0xC181B47C, 0xC181B21C)[i]
    service = 0xC1808910
    status = (0xC181C9C4, 0xC181C764)[i]
    registry = (0xC18AEDC8, 0xC18AC348)[i]

    class ReadPanel(gdb.Breakpoint):
        def stop(self):
            try:
                cpu = gdb.selected_inferior()

                def mem(p, size=4):
                    return int.from_bytes(cpu.read_memory(p, size), 'little')

                regs = [int(gdb.parse_and_eval('$r%d' % n)) & 0xFFFFFFFF for n in range(16)]
                rec = dict(pc=regs[15], regs=regs, tag=self.tag,
                           service=[mem(service, 1), mem(service+1, 1), mem(service+2, 2),
                                    mem(service+4), mem(service+8)],
                           descriptor=[mem(0xC1803964+j) for j in (0, 4, 8, 12)],
                           registered=mem(registry+4*0x5F), status=mem(status, 1),
                           out=[mem(output+j, 1) for j in (1, 2, 4, 5)] +
                               [mem(output+j) for j in (0x1C, 0x20, 0x24)],
                           prop=mem((0xC256142C, 0xC255E780)[i]),
                           phase=mem((0xC1868A82, 0xC1868602)[i], 1),
                           job=mem((0xC23780CC, 0xC237544C)[i]))
                if self.tag == 'mask':
                    rec['packet'] = mem(regs[13]+8)
                print(json.dumps(rec, separators=(',', ':')), file=log)
            except Exception as error:
                print(json.dumps(dict(error=str(error), tag=self.tag)), file=log)
            return False

    for tag in sites:
        pc = sites[tag]
        hook = ReadPanel('*%#x' % pc, gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        hook.tag = tag


def main():
    import run_nikon_stream as stream
    if sys.argv[1:3] not in (['capture', 'C1.70'], ['capture', 'C1.62']):
        raise ValueError('use original offline capture and a supported build')
    i = int(sys.argv[2] == 'C1.62')
    previous = stream.producer.source
    points = {k: v[i] for k, v in POINTS.items()}

    def source():
        # Append to the existing GDB script. Preserve all earlier observers.
        return previous() + '\n' + inspect.getsource(panel) + f'\npanel({points!r}, {i})\n'

    with patch.object(stream.producer, 'source', source):
        stream.main()


if __name__ == '__main__':
    main()
