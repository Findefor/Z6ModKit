"""Build the two-session test task from the pinned stage 48 recipe."""
from hashlib import sha256
from pathlib import Path
import sys
from nikon_route47_model import sub

SIGNAL = r"""
/* The bench calls this at a specified instant, never at the next
 * convenient frame. S[6] is also consumed by the stage 47 selector.
 * S[12] identifies one of two disjoint journals. S[13] stays busy
 * until the last callback, synchronous write and close have returned. */
__attribute__((section(".text.arm49")))
void signal49(U cmd, U id) {
    if(id!=1 && id!=2) return;
    if(id<=S[12] || S[6] || S[13] || (S[12] && STATE[11])) {
        S[14]++;
        return;
    }
    U clock=NOW;
    S[12]=id;
    S[13]=cmd;
    S[16+id*2]=cmd;
    S[17+id*2]=clock;
    STATE[15]=clock;
    STATE[16]=id;
    BARRIER();
    S[6]=cmd;
}
"""
QUIET = r"""
    /* No further request after an unresolved transfer or close.
       In these experiments only normal end or a gate before copy
       can rearm. fd == 0 is an open file when STATE[4] is set. */
    STATE[17]=NOW;
    if(cause>=1 && cause<=5 && !STATE[11] &&
       (!STATE[8] || STATE[9]==OK) && (!STATE[4] || !STATE[5])) {
        STATE[18]=1;
        BARRIER();
        S[13]=0;
    }
"""


def source():
    data = Path(__file__).with_name('nikon_nef48_guest.c').read_bytes()
    if sha256(data).hexdigest() != '9b25404760b960fca059a11e70757ebf104d94953be20d0ebd0908643011ea6d':
        raise ValueError('unexpected NEF control')
    s = data.decode()
    s = sub(s, '#define STATE ((volatile U *)0xd1007000)',
            '#define STATE ((volatile U *)(S[12]==2 ? 0xd1007900u : 0xd1007000u))')
    s = sub(s, 'static U signature(', SIGNAL+'\nstatic U signature(')
    s = sub(s, '        STATE[7]=NOW;\n    }', '        STATE[7]=NOW;\n    }\n'+QUIET)
    s = sub(s, 'if(!limit || limit>100 || !mode || mode>LIMIT',
            'if(command!=S[13] || !limit || limit>(S[12]==2?100u:7u) || mode<2 || mode>CARD')
    s = sub(s, '    U limit = mode==LIMIT', '    if(S[12]==2) cookie+=256;\n    U limit = mode==LIMIT')
    s = sub(s, '                char *name=(char*)0xd100fc00;',
            '                char *name=(char*)(S[12]==2?0xd100fc20u:0xd100fc00u);')
    s = sub(s, r'const char *path="A:\\PREVIEW.NLC";',
            r'const char *path=S[12]==2?"A:\\SECOND.NLC":"A:\\FIRST.NLC";')
    return sub(s, r'for(U j=0;j<sizeof("A:\\PREVIEW.NLC");j++) name[j]=path[j];',
               'for(U j=0;;j++) {name[j]=path[j]; if(!path[j]) break;}')


if __name__ == '__main__':
    sys.stdout.write(source())
