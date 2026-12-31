"""Offline relinker: pinned in-memory selector, not a firmware output."""
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import nikon_route47_model as model
import relink_nikon_route47 as obs

EXPECTED = 'b391ea9340189c687f43866381908dbcf39992aa457bf25457152ed146eb0dcf'
SELECTORS = ('474900210a6c51944a281f092f368f8ead6e2bf69f0f5864b01d70ae998bf1cf',
             '9016b5996f2173c0da7b935aeb469aafe9356ab8f865d686d1dc79ff646b1972')

m = obs.menu
b = m.session.direct.producer.base
runtime = m.runtime


def fork():
    src = runtime()
    insert = b''
    for i,pc in enumerate((0x10315880,0x10314f0c)):
        code = b.pinned(Path(f'/ram{i}/preview2.bin'), SELECTORS[i])
        dest=0x1001f200
        branch=m.session.jump(pc,dest)
        insert+=f'''
    if(older=={i}) {{
        static const uint8_t bytes[]={{{",".join(map(str,code))}}};
        static const uint8_t route[]={{{",".join(map(str,branch))}}};
        uint8_t *selector=module+{pc-0x10020000};
        if(memcmp(selector,"\\x90\\xf8\\xd5\\x14",4) ||
           memcmp(ram+0x1f200,(uint8_t[256]){{0}},256)) {{
            error_report("Direct guest target mismatch");exit(1);
        }}
        memcpy(ram+0x1f200,bytes,sizeof(bytes));
        memcpy(selector,route,4);
        g_autofree char *d47=g_compute_checksum_for_data(G_CHECKSUM_SHA256,module,size);
        fprintf(stderr,"D47 preview %u %s %s\\n",older,d47,"{sha256(code).hexdigest()}");
    }}
'''.encode()
    return src.replace(b'    fprintf(stderr, "SW43',insert+b'    fprintf(stderr, "SW43')


def build():
    trace = b.relink

    def modified():
        names = model.models(b)
        with patch.object(b, 'FILES', (*b.FILES, *names)):
            trace()

    with patch.object(b, 'relink', modified), patch.object(obs, 'instrument', model.instrument), \
         patch.object(m, 'runtime', fork), patch.object(obs, 'EXPECTED', EXPECTED):
        obs.build()


if __name__ == '__main__':
    build()
