"""Passive 25p graph census. Keep the queue, clocks and Nikon image intact."""
from unittest.mock import patch
import relink_nikon_lifecycle49 as p

m = p.monitor
WATCH = (
    ('start49', 0x102bd486, 0x102bd0d2),
    ('list49', 0x10266478, 0x1026633c),
    ('factor49', 0x10266498, 0x1026635c),
    ('submit49', 0x102bd74e, 0x102bd39a),
    ('end49', 0x102befe4, 0x102bec30),
    ('resume49', 0x1026a3a4, 0x1026a268),
    ('get49', 0x102ce46a, 0x102ce0b6),
    ('work49', 0x10264456, 0x1026431a),
    ('key49', 0x1024736e, 0x10247232),
)
TRACE = r"""
    if (!strcmp(tag, "start49") || !strcmp(tag, "list49") || !strcmp(tag, "submit49") ||
        !strcmp(tag, "work49") || !strcmp(tag, "resume49")) {
        uint32_t f = !strcmp(tag, "work49") ? v[0] :
            !strcmp(tag,"resume49") ? v[5] : !strcmp(tag,"submit49") ? v[6] : v[4];
        uint32_t c = lab49_word(f+0x144,4);
        fprintf(stderr,"P49 %lld %s %x %x %x %x %x %x %x %x %x %x %x %x %x\n",
            now, tag, f, (unsigned)lab49_word(f+8,4), (unsigned)lab49_word(f+13,1),
            (unsigned)lab49_word(f+0x9c,4), (unsigned)lab49_word(f+0xa0,4),
            c, (unsigned)lab49_word(c+0xac,1), (unsigned)lab49_word(c+0xd4,1),
            (unsigned)lab49_word(c+0x46c,4), (unsigned)lab49_word(c+0x4d4,4),
            (unsigned)lab49_word(c+0xec,4), (unsigned)lab49_word(c+0xf0,4),
            (unsigned)lab49_word(c+0x1508,1));
    }
"""


def stock():
    return b'static void session_init(MemoryRegion *image) { (void)image; }\n'


def main():
    tags = p.TAG.replace('    size_t sz', TRACE+'    size_t sz').replace(
        "if (now < 33650000000LL && tag[sz-1]=='9'", "if (now < 0 && tag[sz-1]=='9'")
    with patch.object(m.preview, 'fork', stock), patch.object(p, 'TAG', tags), \
         patch.object(m, 'SITES', m.SITES+p.owner.EXTRA+WATCH), \
         patch.object(p.plugin, 'source', p.source), patch.object(p.b, 'relink', p.relink), \
         patch.object(m.preview.model, 'instrument', p.instrument):
        m.build()


if __name__ == '__main__':
    main()
