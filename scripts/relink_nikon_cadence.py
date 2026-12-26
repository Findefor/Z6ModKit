"""Follow the producer of the dispatcher's +D4 byte without adding a breakpoint."""
from unittest.mock import patch
import relink_nikon_decision as probe

EXPECTED = 'a49440c55774c1266dc4b127319f50666c2fefb6db111f1abf89282f43ef4449'
WINDOWS = (
    ((0x10623088, 0x1062310e), (0x1062313c, 0x10623154),
     (0x10632bca, 0x10632c50), (0x10632c70, 0x10632c88),
     (0x10635670, 0x10635682), (0x106bf140, 0x106bf192),
     (0x1035630e, 0x10356350)),
    ((0x10623538, 0x106235be), (0x106235ec, 0x10623604),
     (0x1063482e, 0x106348b4), (0x106348d4, 0x106348ec),
     (0x10639bf4, 0x10639c06), (0x106c1e5c, 0x106c1eae),
     (0x103553d2, 0x10355414)),
)
POINTS = ((0x103559ea, 0x10315fe8), (0x10354aae, 0x10315674))
# The first pair views r4 as &candidate->template; the other two see the CFG base.
COPY = ((0x10355804, 0x10355808), (0x103548c8, 0x103548cc))


def relink():
    def condition(rows):
        return ' || '.join('site == %#x' % pc for group in rows for pc in group)
    more = r'''
        if (site == 0x10356344 || site == 0x10356348 ||
            site == 0x10355408 || site == 0x1035540c || SITE_COPY || SITE_CFG) {
            uint32_t src = older ? 0xc23b6214 : 0xc23b8e94;
            uint32_t dst = (SITE_COPY) ? r[4]+0x28 : (SITE_CFG) ? r[4]+0xd4 : src+0x28;
            fprintf(stderr, "SC36 %x %x %x %x %x\n", site, src, RD(src+0x28),
                    dst, dst >= 0xc0000000 && dst <= 0xcffffffc ? RD(dst) : 0);
        }
'''
    extra = more.replace('SITE_COPY', condition(COPY)).replace('SITE_CFG', condition(POINTS))
    sample = probe.edit(probe.sample(), b'        return;', extra.encode()+b'        return;')
    with patch.multiple(probe, EXPECTED=EXPECTED, sample=lambda: sample,
                        WINDOWS=tuple(a+b for a, b in zip(probe.WINDOWS, WINDOWS)),
                        POINTS=tuple(a+b for a, b in zip(probe.POINTS, POINTS))):
        probe.relink()


if __name__ == '__main__':
    relink()
