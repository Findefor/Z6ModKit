"""Verify paired refill, result-ring and worker Thumb slices, not runtime equivalence."""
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
           (0x104a3d74, 0x104a3dfe), (0x104a404a, 0x104a420c))
# Each changed branch is checked before masking; PCs relative to 0x104a0000 on C1.62.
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


def slices(build, image):
    require(sha256(image).hexdigest() == MASTERS[build], 'wrong EG master')
    i = int(build == 'C1.70')
    d = 0xed0*i
    cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    for pc, value in ((0x104a3c10, 0xc1808da4), (0x104a3c14, 0xc1d3f228+0x2a80*i),
                      (0x104a4020, 0xc1d3f488+0x2a80*i), (0x104a4304, 0xc1808d50),
                      (0x104a430c, 0x420c0001)):
        require(unpack_from('<I', image, pc+d-BASE)[0] == value, 'different literal')
    result = []
    for a, b in WINDOWS:
        body = bytearray(image[a+d-BASE:b+d-BASE])
        for first, second, addresses in BRANCHES:
            for site in addresses:
                pc = 0x104a0000+site
                if a <= pc < b:
                    j = pc-a
                    call, = cs.disasm(bytes(body[j:j+4]), pc+d)
                    op = 'b.w' if site in (0x3a0e, 0x3dee) else 'blx' if site in (0x3a6e, 0x3dda) else 'bl'
                    require(call.mnemonic == op and int(call.op_str[1:], 16) == (first, second)[i],
                            'different direct branch')
                    body[j:j+4] = bytes(4)
        result.append(sha256(body).hexdigest())
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('master162', type=Path)
    parser.add_argument('master170', type=Path)
    args = parser.parse_args()
    a = slices('C1.62', args.master162.read_bytes())
    require(a == slices('C1.70', args.master170.read_bytes()), 'different worker slices')
    print(json.dumps(dict(normalized=a, branches=sum(len(x[2]) for x in BRANCHES))))
