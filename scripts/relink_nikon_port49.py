"""Private synthetic Z6 II model: attach a typed preview queue and observe returned waits.

This only relinks the isolated machine. No image, deployment or device transport.
"""
from pathlib import Path
from unittest.mock import patch
import relink_nikon_lifecycle49 as p
import relink_nikon_plugin49 as fx

m = p.monitor
FIFO = ('7ad1ead59cbd04d5353887f6eea75f26e817c81a7dd58e0cab124e871ebd5224',
        '7103496d45235a1d52c43e5985717b5d31e0c8c8ec0982caa90dd8238e302750')


def variant(original=m.preview.fork):
    code = original()
    inject = ''
    for i, lane in enumerate(('170', '162')):
        shim = p.b.pinned(Path('/lab/cadence', lane+'.bin'), FIFO[i])
        if len(shim)>0xc00:
            raise ValueError('oversize fixture')
        inject += f'''
    if(older=={i}) {{
        static const uint8_t abi[] = {{{','.join(map(str,shim))}}};
        if(memcmp(ram+0x1f400, (uint8_t[0xc00]){{0}},0xc00)) exit(1);
        memcpy(ram+0x1f400,abi,sizeof(abi));
'''
        for site, api, local, link in (
            ((0x10266a32,0x102668f6), (0x10266478,0x1026633c),0x1001fa00,True),
            ((0x102ce424,0x102ce070), (0x1034bf6e,0x1034b04a),0x1001f400,True),
            ((0x102ce4d8,0x102ce124), (0x1034bf6e,0x1034b04a),0x1001f400,True),
            ((0x102cd760,0x102cd3ac), (0x1035d1e8,0x1035c290),0x1001f600,False),
            ((0x1026a3a0,0x1026a264), (0x1035d3be,0x1035c466),0x1001f800,True)):
            def words(dest):
                data = bytearray(m.preview.m.session.jump(site[i], dest))
                if link:
                    data[3] |= 0x40
                return ','.join(map(str,data))
            off = site[i]-0x10020000
            inject += f'''
        if(memcmp(module+{off}, (uint8_t[]){{{words(api[i])}}},4)) exit(1);
        memcpy(module+{off},(uint8_t[]){{{words(local)}}},4);
'''
        inject += f'''
        g_autofree char *digest49=g_compute_checksum_for_data(G_CHECKSUM_SHA256,module,size);
        fprintf(stderr,"ABI49 {lane} %s {FIFO[i]}\\n",digest49);
    }}
'''
    return code.replace(b'    fprintf(stderr, "SW43',inject.encode()+b'    fprintf(stderr, "SW43')


if __name__ == '__main__':
    stamps = fx.TRACE.replace('v[5] :', 'v[6] :')
    tags = p.TAG.replace('    size_t sz', stamps+'    size_t sz')
    ram = p.RAM.replace('a < 0xc2e00000', 'a < 0xc4000000')
    # Keep the stage 48 DMA observer unchanged outside this model.
    # Four packet slots, 0x700000 apart, start at D2000000.
    dma = p.sub(m.DMA, 'addr < 0xd2700000', 'addr < 0xd3c00000')
    with patch.object(m, 'DMA', dma), patch.object(m.preview, 'fork', variant), patch.object(p,'TAG',tags), \
         patch.object(p,'RAM',ram), patch.object(m,'SITES',m.SITES+p.owner.EXTRA+p.SITES+fx.WATCH), \
         patch.object(p.plugin,'source',p.source), patch.object(p.b,'relink',p.relink), \
         patch.object(m.preview.model,'instrument',p.instrument):
        m.build()
