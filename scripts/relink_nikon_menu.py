"""Stage 45 offline VA monitor. No host selection or timed writes."""
from unittest.mock import patch

import relink_nikon_session as session

CHOICE = 0xd100f000
EXPECTED = '9e15ba3a1f83e0c28e84841f02f2e686f0ed4b1e85719edc667b66db980b0afd'


def runtime():
    # Keep the stage-43 module/spacer checks. Only the M0 installation is legal.
    src = session.RUNTIME
    src = src[src.index(b'/* After loading'):src.index(b'    *choice = enabled;')]
    src = src[:src.index(b'    bool modified')] + br'''    bool modified = true;
    if (strcmp(arm, "M0") || getenv("LAB_EVERY43")) {
        error_report("menu requires M0 and basic AVC");
        exit(1);
    }
''' + src[src.index(b'    if ((!older'):]
    return src + br'''    fprintf(stderr, "SW43 0 0 %d\n", *choice); /* observe unused spacer */
}
'''


def build():
    probe = session.direct.mode.routes.display.cadence.probe
    edit = probe.edit

    def third(src, old, new):
        # Only the diagnostic dump's namespace; no change to coded samples.
        name = b'"/out/second/input-%u.bin", s->frames);'
        if name in new:
            new = new.replace(name, b'clip == 2 ? "/out/second/input-%u.bin" : '
                              b'"/out/third/input-%u.bin", s->frames);')
        return edit(src, old, new)

    with patch.multiple(session, CHOICE=CHOICE, EXPECTED=EXPECTED, RUNTIME=runtime()), \
         patch.object(probe, 'edit', third):
        session.build()


if __name__ == '__main__':
    build()
