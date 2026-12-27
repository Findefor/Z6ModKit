"""Reproduce the stock HDMI rate lookup and display-branch boundaries offline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from analyze_frame_producer import BUILDS, STACK
from check_nikon_producer import require
from trace_mipu_wait import WaitTrace, R0


def rates(image, build):
    """Two original slices. Do not equate sink VIC, requested fps and file rate."""
    require(sha256(image).hexdigest() == BUILDS[build][0], 'wrong master')
    t = WaitTrace(image, BUILDS[build][1])
    lookup, switch, written = {
        'C1.70': (0x1063a38e, 0x10632bd6, 0x10632c10),
        'C1.62': (0x1063e8b6, 0x1063483a, 0x10634874),
    }[build]
    out = []
    for vic, nominal, expected in ((32, 24, 6), (33, 25, 5), (34, 30, 4), (16, 60, 2)):
        t.run(lookup, vic)
        fps = t.cpu.reg_read(R0)
        t.run(switch, fps, stop=written)
        code, = t.unpack(STACK+0x65, 'B')
        require((fps, code) == (nominal, expected), 'wrong HDMI VIC conversion')
        out.append([vic, fps, code])
    return out


# Worker builder, last connected test, getter wrapper and typed read, disable,
# enable, lookup, earlier route change check. Thumb entry PCs, EG1850.
SITES = {
    'C1.70': (0x10543d10, 0x10543d9e, 0x10635670, 0x1063f9e8,
              0x106362c0, 0x10636256, 0x1063a38e, 0x1054297e),
    'C1.62': (0x10540198, 0x10540226, 0x10639bf4, 0x10643f00,
              0x1063a7e8, 0x1063a77e, 0x1063e8b6, 0x1053ee06),
}


def paths(image, build):
    """Enumerate local successors; a BL has a normal return, not a local jump."""
    import capstone as cs
    require(sha256(image).hexdigest() == BUILDS[build][0], 'wrong master')
    t = cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_THUMB)
    t.detail = True
    entry, test, gate, getter, off, on, _, switch = SITES[build]

    def dis(pc, length):
        offset = pc-0x10020000
        out = {op.address: op for op in t.disasm(image[offset:offset+length], pc)}
        require(sum(op.size for op in out.values()) == length, 'incomplete display slice')
        return out

    ops = dis(entry, test+0xd8-entry)
    wrap = dis(gate, 18)
    require(ops[test].mnemonic == 'bl' and ops[test].operands[0].imm == gate
            and ops[test-14].operands[0].imm == switch
            and ops[test-10].mnemonic == 'cbnz' and ops[test-10].operands[-1].imm == test+0x76
            and wrap[gate].op_str == 'r0, #0x3300' and wrap[gate+6].mnemonic == 'bl'
            and wrap[gate+6].operands[0].imm == getter and wrap[gate+10].op_str == 'r0, #1'
            and wrap[gate+12].mnemonic == 'beq' and wrap[gate+14].op_str == 'r0, #0'
            and ops[test+4].mnemonic == 'cbz' and ops[test+4].operands[-1].imm == test+0x78,
            'foreign test or route switch')
    require(ops[test+0xc0].mnemonic == 'bl' and ops[test+0xc0].operands[0].imm == off
            and [ops[test+k].op_str for k in (0xba, 0xbc, 0xbe)] ==
            ['r2, #0', 'r1, #1', 'r0, r2'] and ops[test+0x78].mnemonic == 'b'
            and ops[test+0x78].operands[0].imm == test+0xba, 'not a direct disable path')
    # A prior nonzero switch return can skip this test. It is not necessarily
    # a keep: the switch itself has a different, synchronous mask sender.
    i = int(build == 'C1.62')
    check = (0x10634902, 0x10638e92)[i]
    guard = (0x1063477c, 0x10638d0c)[i]
    query = (0x1063adaa, 0x1063f2d2)[i]
    get = (0x1057e690, 0x10578eb0)[i]
    table = (0x108b099c, 0x108ade1c)[i]
    early = switch+0xfe
    for pc, dest in ((switch+0x14, check-0x64), (early, off+0x4e),
                     (check-0x44, (0x106347ae, 0x10638d3e)[i]),
                     (early-0x78, (0x10634e98, 0x10639418)[i]),
                     (early-0x2a, (0x10635176, 0x106396fa)[i]),
                     (early-0x18, gate),
                     (check-0x10, guard), (guard+8, query), (query+6, get)):
        call = dis(pc, 4)[pc]
        require(call.mnemonic == 'bl' and call.operands[0].imm == dest, 'foreign output call')
    require(dis(early-0x7a, 2)[early-0x7a].operands[-1].imm == early-0x10
            and dis(early-0x10, 2)[early-0x10].operands[-1].imm == early+0x2c
            and dis(check-4, 2)[check-4].mnemonic == 'cbz'
            and dis(check-4, 2)[check-4].operands[-1].imm == check
            and dis(check, 2)[check].op_str == 'r8, r5'
            and dis(check-2, 2)[check-2].op_str == 'r5, #2'
            and dis(query+10, 2)[query+10].op_str == 'r0, #3'
            and image[table-0x10020000:table-0x10020000+12] == bytes.fromhex('000000000100000003000000'),
            'different display selection table or guard')
    exits = {}
    for branch, begin in [('disconnected', test+0x78), ('connected', test+6),
                          ('early', test+0x76)]:
        seen, pending, targets = set(), [begin], set()
        while pending:
            pc = pending.pop()
            if pc in seen:
                continue
            seen.add(pc)
            op = ops[pc]
            if op.mnemonic == 'bl':
                targets.add(op.operands[0].imm)
            elif op.group(cs.CS_GRP_JUMP):
                dest = op.operands[-1].imm
                if dest in ops:
                    pending.append(dest)
                else:
                    require(pc == test+0x42 and dest == (0x10621998 if build == 'C1.70' else 0x10621e50),
                            'unexpected tail call')
                if op.mnemonic in ('b', 'b.w'):
                    continue
            else:
                require('pc' not in op.op_str and not op.group(cs.CS_GRP_RET),
                        'unaccounted local return')
            pending.append(pc+op.size)
        require((test+0xc0 in seen) == (branch == 'disconnected') and on not in targets
                and test+0x42 in seen, 'different lane reachability')
        exits[branch] = [hex(x) for x in sorted(seen)]
    return exits


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('build', choices=sorted(BUILDS))
    cli.add_argument('master', type=Path)
    args = cli.parse_args()
    image = args.master.read_bytes()
    print(json.dumps(dict(rates=rates(image, args.build), paths=paths(image, args.build))))
