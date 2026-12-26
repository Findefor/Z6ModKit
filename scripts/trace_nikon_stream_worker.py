"""Verify paired refill, result-ring, worker and notification slices, not runtime equivalence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

from check_nikon_cold import MASTERS, require

BASE = 0x10020000
# Half-open ranges. TBB tables are compared as bytes, not linear Thumb code.
WINDOWS = ((0x104a3816, 0x104a3944), (0x104a3944, 0x104a39d8), (0x104a39d8, 0x104a3af2),
           (0x104a3d74, 0x104a3dfe), (0x104a404a, 0x104a420c),
           (0x1048754e, 0x1048755e), (0x104878c6, 0x104878e0), (0x10487986, 0x1048799c),
           (0x104879e6, 0x10487a2c), (0x10487b50, 0x10487b72), (0x10487b72, 0x10487b8c),
           (0x10487c0a, 0x10487cc2), (0x10487cf2, 0x10487cfa), (0x10488006, 0x10488064),
           (0x104881ca, 0x104881dc), (0x10488332, 0x1048834c), (0x1048839e, 0x104883b4))
# Each changed branch is checked before masking; low 16 bits of the C1.62 runtime PC.
BRANCHES = (
    (0x103ddca0, 0x103deb78, (0x3822, 0x3858, 0x3a22)),
    (0x103ddc82, 0x103deb5a, (0x3838, 0x3866, 0x3a32)),
    (0x1035ba38, 0x1035c98c, (0x3894, 0x3990, 0x3a0e, 0x3da8, 0x3dee, 0x40dc)),
    (0x104d63d4, 0x104d9cc4, (0x3916,)), (0x105a1748, 0x105ab320, (0x392e,)),
    (0x104d641a, 0x104d9d0a, (0x3960, 0x3976)), (0x1035c294, 0x1035d1ec, (0x3a6e, 0x3dda)),
    (0x1035c384, 0x1035d2dc, (0x3ab8,)), (0x104bb634, 0x104bf0f0, (0x3de2,)),
    (0x103c0bb4, 0x103c1950, (0x3df4, 0x40d2)), (0x103c0ba4, 0x103c1940, (0x40a0,)),
    (0x1035c41c, 0x1035d374, (0x4074, 0x4104, 0x412c, 0x4162, 0x4186)),
    (0x105a1916, 0x105ab4ee, (0x4094,)), (0x104ba4fe, 0x104bdfba, (0x40ca,)),
)
NOTICES = (
    (0x1035ba38, 0x1035c98c, (0x7558, 0x7c36, 0x8026, 0x8058)),
    (0x103d5716, 0x103d6546, (0x7b7a, 0x83a0)), (0x1035ba0a, 0x1035c95e, (0x7b88, 0x83b0)),
    (0x1054fd74, 0x10553938, (0x7c2a,)), (0x1035c294, 0x1035d1ec, (0x7c56,)),
    (0x1054fcfe, 0x105538c2, (0x7c78,)), (0x104bd574, 0x104c1030, (0x7ca4,)),
    (0x1057b32a, 0x10580b0a, (0x8346,)),
)


def slices(build, image):
    require(sha256(image).hexdigest() == MASTERS[build], 'wrong EG master')
    i = int(build == 'C1.70')
    d = 0xed0*i
    cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    for pc, value in ((0x104a3c10, 0xc1808da4), (0x104a3c14, 0xc1d3f228+0x2a80*i),
                      (0x104a4020, 0xc1d3f488+0x2a80*i), (0x104a4304, 0xc1808d50),
                      (0x104a430c, 0x420c0001), (0x104875a0, 0xc1f563d0+0x2a80*i),
                      (0x104879e0, 0xc181177c), (0x10487ec8, 0xc1f563d0+0x2a80*i),
                      (0x10487ecc, 0xc1811784), (0x10487ed0, 0x104878c7+d), (0x10487efc, 0x420c0001),
                      (0x1048834c, 0xc1f565f8+0x2a80*i), (0x10488350, 0xc18117a4),
                      (0x10488354, 0x43040108), (0x10488610, 0x104881cb+d), (0x10488614, 0xc1f565c8+0x2a80*i)):
        require(unpack_from('<I', image, pc+d-BASE)[0] == value, 'different literal')
    result, count = [], 0
    for a, b in WINDOWS:
        body = bytearray(image[a+d-BASE:b+d-BASE])
        for first, second, addresses in (BRANCHES if a >= 0x104a0000 else NOTICES):
            for site in addresses:
                pc = (a & ~0xffff)+site
                if a <= pc < b:
                    j = pc-a
                    call, = cs.disasm(bytes(body[j:j+4]), pc+d)
                    op = ('b.w' if site in (0x3a0e, 0x3dee, 0x7558, 0x8026, 0x8058, 0x83b0)
                          else 'blx' if site in (0x3a6e, 0x3dda, 0x7c56) else 'bl')
                    require(call.mnemonic == op and int(call.op_str[1:], 16) == (first, second)[i],
                            'different direct branch')
                    body[j:j+4] = bytes(4)
                    count += 1
        result.append(sha256(body).hexdigest())
    require(count == sum(len(x[2]) for x in BRANCHES+NOTICES), 'missing branch check')
    return dict(normalized=result, branches=count)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('master162', type=Path)
    parser.add_argument('master170', type=Path)
    args = parser.parse_args()
    a = slices('C1.62', args.master162.read_bytes())
    require(a == slices('C1.70', args.master170.read_bytes()), 'different worker slices')
    print(json.dumps(a))
