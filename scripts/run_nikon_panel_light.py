"""Observe display RAM at existing DDC stops only. No added breakpoints."""
import inspect
import sys
from unittest.mock import patch


def panel_reader(i):
    import json
    log = open('panel38.jsonl', 'x', buffering=1)
    output = (0xC181B47C, 0xC181B21C)[i]
    service = 0xC1808910
    status = (0xC181C9C4, 0xC181C764)[i]
    registry = (0xC18AEDC8, 0xC18AC348)[i]
    last = None

    def observe(offset, tag, mem):
        nonlocal last
        snapshot = dict(service=[mem(service, 1), mem(service+1, 1), mem(service+2, 2),
                                 mem(service+4), mem(service+8)],
                        descriptor=[mem(0xC1803964+j) for j in (0, 4, 8, 12)],
                        registered=mem(registry+4*0x5F), status=mem(status, 1),
                        out=[mem(output+j, 1) for j in (1, 2, 4, 5)] +
                            [mem(output+j) for j in (0x1C, 0x20, 0x24)])
        if snapshot != last or tag in ('key', 'intent', 'accepted', 'handler', '0x3300', '0x1688',
                                       'stream_init', 'stream_end', 'display_write', 'commit'):
            print(json.dumps(dict(offset=offset, tag=tag, **snapshot)), file=log)
        last = snapshot

    return observe


def main():
    import run_nikon_stream as stream
    if sys.argv[1:3] not in (['capture', 'C1.70'], ['capture', 'C1.62']):
        raise ValueError('use original offline capture and a supported build')
    i = int(sys.argv[2] == 'C1.62')
    previous = stream.producer.source

    def source():
        code = previous()
        marker = '                print(json.dumps([self.tag, r0, state]), file=log)'
        if code.count(marker) != 1:
            raise ValueError('unexpected DDC observer')
        return (inspect.getsource(panel_reader) + f'\nread_panel = panel_reader({i})\n' +
                code.replace(marker, '                read_panel(log.tell(), self.tag, mem)\n'+marker))

    with patch.object(stream.producer, 'source', source):
        stream.main()


if __name__ == '__main__':
    main()
