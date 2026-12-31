"""Bind selected mode-21 W8 words to their callback, queue and CPU writers.

The archived register-only path ends at callback operands. The extended
ledger requires the actual source read and both intermediate stores.
A matching W8 address alone is not a pixel lease.
"""
import argparse
from bisect import bisect_left
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from typing import NamedTuple

from check_nikon_cold import require
from check_nikon_nef48_side import SERIES
from check_nikon_w8_source import ALLOCATOR_STORE, SITES, EG_LOAD, ALLOCATOR_HASH, MASTERS


# Runtime addresses, not offsets in the EG image.
POOL = {"C1.70": 0xc235ea40, "C1.62": 0xc235be00}
SHADOW = {"C1.70": 0xc237815c, "C1.62": 0xc23754dc}
OTHER = {"C1.70": 0x10117208, "C1.62": 0x101171d4}
RELEASE = {"C1.70": (0x10266ee1, 0x102ce6c5), "C1.62": (0x10266da5, 0x102ce311)}


class Point(NamedTuple):
    line: int
    ns: int
    cpu: int
    tag: str
    r: tuple


class Access(NamedTuple):
    line: int
    ns: int
    cpu: int
    pc: int
    addr: int
    size: int
    value: int

    def word(self, addr):
        offset = addr - self.addr
        require(0 <= offset and offset + 4 <= min(self.size, 8),
                "partial or unobservable W8 word")
        return (self.value >> (offset * 8)) & 0xffffffff


def one(events, reason):
    found = list(events)
    require(len(found) == 1, reason)
    return found[0]


def check_path(build, fe, callback, load, item, store):
    """Use independent phase, array base and bank bits; never infer a source from Y."""
    slot = (fe - 1) % 8
    row, bank = slot % 4, slot // 4
    job = SERIES[build][4]
    array = job + 0x18
    record = array + 0x68 * row
    shadow = SHADOW[build]
    ring = 0x20102220 + 0x40 * slot
    cpu, addr, value = store
    require(callback.cpu == load.cpu == item.cpu == cpu and
            callback.line < load.line < item.line, "mixed callbacks")
    require(callback.r[0] and callback.r[1:3] == (record, SITES[build][3]) and
            callback.r[4:8] == (POOL[build], record, 0, row) and
            callback.r[14] == (SITES[build][2]+3), "not W8 callback")
    require(load.r[:7] == (8, array, 4, shadow, row+1, shadow+row*0x40, value)
            and load.r[9:11] == (bank, bank), "different W8 array, row or bank")
    # Initial CPU0 setup uses a different stack layout, before steady job 9.
    bank_args = item.r[6:10] == (9, job, bank, bank)
    if cpu == 0:
        bank_args = item.r[6:9] == (0x3e8, 1, 9) and bank == 0
    require(item.r[:6] == (8, row, shadow, ring, shadow+row*0x40, value)
            and bank_args and ring == addr,
            "different W8 publication")


class Trace:
    def __init__(self, build, lines):
        self.build = build
        self.points = defaultdict(list)
        self.writes = defaultdict(list)
        self.reads = defaultdict(list)
        self.ticks = []
        self.rows = {}
        self.pairs = defaultdict(list)
        self.clocked = False
        self.alloc = defaultdict(list)
        self.freed = defaultdict(list)
        self.parse(lines)

    def parse(self, lines):
        live, generations = {}, {}
        allocating, releasing = {}, {}
        tick = 0
        stamp = None
        # Defaults is a separate boot. Keep absolute one-based source lines
        # but never inherit its IIP counter, registers or allocation history.
        first = lines.index("Case: "+self.build+" record") + 2
        for line in range(first, len(lines)+1):
            v = lines[line-1].split()
            if not v:
                continue
            if v[0] == "T49":
                require(len(v) == 2, "missing FC after clock")
                stamp = int(v[1])
                self.clocked = True
                continue
            # The capture drops unrelated FC tags but retains their clocks.
            if v[0] != "FC":
                stamp = None
            require(v[0] != "U49", "unsupported access")
            if v[0] == "FC":
                require(len(v) == 18 and v[1] in ("0", "1"), "bad FC")
                require(not self.clocked or stamp is not None, "unstamped FC")
                p = Point(line, stamp, int(v[1]), v[2], tuple(int(x, 16) for x in v[3:]))
                self.points[p.tag].append(p)
                key = p.cpu, p.r[13]
                if p.tag == "salloc49":
                    allocating[key] = p
                elif p.tag == "sret49":
                    start = allocating.pop((p.cpu, p.r[13]+16), None)
                    if start and p.r[0]:
                        self.alloc[p.r[0]].append((start, p))
                elif p.tag == "ssvc49":
                    releasing[key] = p
                elif p.tag == "sfreeret49":
                    start = releasing.pop(key, None)
                    if start and p.r[14] == start.r[14] and not p.r[0]:
                        self.freed[start.r[1]].append((start, p))
                stamp = None
            elif v[0] in ("G49", "L49"):
                a = Access(line, int(v[1]), int(v[2]), int(v[3], 16), int(v[4], 16),
                           int(v[5]), int(v[6], 16))
                require(a.cpu in (0, 1) and a.size in (1, 2, 4, 8), "bad access")
                index = self.writes if v[0] == "L49" else self.reads
                for word in range(a.addr & ~3, a.addr + a.size, 4):
                    index[word].append(a)
            elif v[:2] == ["BY", "fe"]:
                fe, dev, mask, used, n, errors = map(int, v[2:])
                require(mask == 15 and used in (1, 2, 4, 8) and n == 3435200 and
                        not errors and dev not in generations, "bad FE")
                generations[dev] = fe
            elif v[0] == "TP" and v[2] == "iip":
                tick += 1
                self.ticks.append(line)
            elif v[0] == "VF" and v[2] == "store":
                dev, bank = map(int, v[3:5])
                y, uv = map(lambda x: int(x, 16), v[5:7])
                if dev in generations:
                    require(bank == len(self.pairs[dev]) and uv == y + 3024*1130 and
                            list(map(int, v[7:])) == [3024, 2014, 1130, 565], "wrong VF")
                    self.pairs[dev].append((line, y))
            elif v[:2] == ["R47", "set"]:
                off = int(v[3], 16)
                if off % 0x40 != 0x20 or int(v[2]) < 33_650_000_000:
                    continue
                cpu = lines[line].split()
                addr = 0x20100000 + off
                require(v[4] == "4" and cpu[:2] == ["R47", "cpu"] and cpu[2] in ("0", "1")
                        and cpu[3:] == [SERIES[self.build][2], f"{addr:x}", "4"],
                        "missing W8 MMIO writer")
                if addr in live:
                    live[addr]["replaced"] = int(v[2])
                live[addr] = dict(line=line, ns=int(v[2]), addr=addr, cpu=int(cpu[2]),
                                  value=int(v[5], 16))
            elif v[:2] == ["R47", "take"] and v[3] == v[5] == "0" and v[7:9] == ["2001c7e0", "84000"]:
                fe, dev = int(v[4]), int(v[9])
                if fe < 11:
                    continue
                addr = 0x20100020 + int(v[6], 16)
                epoch = live[addr]
                require(fe not in self.rows and generations.get(dev) == fe and
                        addr == 0x20102220 + 0x40*((fe-1) % 8) and
                        epoch["value"] == int(v[18], 16) and epoch["ns"] < int(v[2]),
                        "wrong W8 epoch or FE")
                self.rows[fe] = dict(fe=fe, dev=dev, tick=tick, selected=int(v[2]), take=line,
                                     epoch=epoch)
        require(self.rows and list(self.rows) == list(range(11, max(self.rows)+1)), "incomplete FE")

    def between(self, tag, first, last, cpu):
        return (p for p in self.points[tag] if first < p.line < last and p.cpu == cpu)

    def interval(self, start, end):
        require(start.line < end.line and start.ns <= end.ns, "invalid lifetime")
        return dict(iip=bisect_left(self.ticks, end.line)-bisect_left(self.ticks, start.line),
                    ns=end.ns-start.ns)

    def first(self, addr, start, end, value):
        writes = self.accesses(addr, start, end)
        require(writes and writes[0].word(addr) == value, "W8 store not witnessed")
        return writes[0]

    def memory(self, callback, move, ret, load, item, value):
        src, dst = callback.r[0]+0x2c, callback.r[1]+0x2c
        read = one(self.accesses(src, move.line, ret.line, True), "W8 source read")
        copy = one(self.accesses(dst, move.line, load.line), "W8 record overlap")
        require(read.cpu == copy.cpu == move.cpu and read.line < copy.line < ret.line and
                read.word(src) == copy.word(dst) == value, "different copied word")
        shadow = load.r[5]+0x20
        put = one(self.accesses(shadow, load.line, item.line), "W8 shadow overlap")
        require(put.word(shadow) == value and put.pc == SITES[self.build][1] and
                put.cpu == load.cpu, "different W8 pack")
        writes = self.accesses(src, 0, read.line)
        # A partial overlap cannot certify a complete source word.
        writer = writes[-1] if writes else None
        result = dict(read=read.line, copy=copy.line, packed=put.line)
        if writer:
            require(writer.word(src) == value, "changed source before read")
            result.update(writer=hex(writer.pc), written=writer.line, writer_cpu=writer.cpu)
            if writer.pc in (ALLOCATOR_STORE[self.build], OTHER[self.build]):
                result.update(self.allocator(writer, src, value))
        return result

    def allocator(self, writer, src, value):
        tag = "sheap49" if writer.pc == ALLOCATOR_STORE[self.build] else "wother49"
        store = one(self.between(tag, writer.line-3, writer.line, writer.cpu), "allocator site")
        require(store.r[4]+4 == src and store.r[0] == value and value & 1 and
                writer.size == 4 and writer.addr == src, "wrong allocator header")
        if tag == "wother49":
            return dict(header=hex(store.r[4]))
        ret = one(self.between("wallocret49", writer.line, writer.line+8, writer.cpu),
                  "allocator return")
        require(ret.r[0] == src+4 and ret.r[4] == store.r[4] and ret.r[13] == store.r[13],
                "wrong allocator return")
        return dict(header=hex(store.r[4]), allocation=hex(ret.r[0]), allocated=ret.line)

    def queue(self, call, dispatch):
        cpu, obj = call.cpu, dispatch.r[0]
        header = POOL[self.build]+0x90
        pop = one((p for p in self.between("spop49", call.line, dispatch.line, cpu)
                   if p.r[6] == header), "W8 +90 pop")
        node = pop.r[4]
        require(node and pop.r[5] == obj and pop.r[13]+16 == dispatch.r[13], "wrong W8 pop")
        drops = [p for p in self.points["sdrop49"] if p.r[5] == node and p.line < pop.line]
        drop = drops[-1]
        require(call.line < drop.line and pop.cpu == drop.cpu and drop.r[4] == header and
                drop.r[13]+16 == pop.r[13], "wrong W8 unlink")
        first = drops[-2].line if len(drops) > 1 else 0
        entries = [p for tag in ("stail49", "shead49") for p in self.points[tag]
                   if first < p.line < drop.line and p.r[4] == node]
        require(len(entries) <= 1, "repeated node insertion")
        if not entries:
            return None, dict(node=hex(node), pop=pop.line, drop=drop.line)
        commit = entries[0]
        require(commit.tag == "stail49" and commit.r[5:7] == (header, obj), "wrong W8 enqueue")
        entry = next(p for p in reversed(self.points["stailin49"]) if p.cpu == commit.cpu
                     and p.line < commit.line and p.r[13] == commit.r[13]+16)
        require(entry.r[:2] == (header, obj) and entry.r[14] ==
                (0x102ce429 if self.build == "C1.70" else 0x102ce075), "foreign W8 producer")
        return commit, dict(node=hex(node), enqueued=commit.line, enqueue_ns=commit.ns,
                            pop=pop.line, drop=drop.line, age=self.interval(commit, dispatch))

    def extended(self, callback, load, item, value):
        cpu, obj, record = callback.cpu, *callback.r[:2]
        call = next(p for p in reversed(self.points["wcall49"]) if p.cpu == cpu
                    and p.line < callback.line)
        require(call.r[:3] == (0, POOL[self.build], record) and call.r[7] == callback.r[7],
                "wrong builder row")
        dispatch = one(self.between("wcopy49", call.line, callback.line, cpu), "W8 dispatch")
        require(dispatch.r[:13] == callback.r[:13] and dispatch.r[13] == callback.r[13],
                "different W8 dispatch")
        move = next(self.between("scpy49", callback.line, load.line, cpu))
        ret = next(self.between("wret49", move.line, load.line, cpu))
        require(ret.r[:2] == (record+0x68, obj+0x68) and ret.r[14] == move.r[14],
                "different W8 return")
        require(move.r[:3] == (record, obj, 0x68) and move.r[14] == callback.r[14] and
                move.r[13] == ret.r[13] == dispatch.r[13], "wrong W8 move")
        before = next(p for p in reversed(self.points["wload49"]) if p.cpu == cpu
                      and p.line < load.line)
        require(before.r[:6] == load.r[:6] and before.r[6] == record and
                before.r[7:] == load.r[7:], "different +2C load")
        entry, result = self.queue(call, dispatch)
        result.update(self.memory(callback, move, ret, load, item, value))
        if entry:
            result.update(self.lifetime(entry, dispatch))
            allocations = [(a, b) for a, b in self.alloc[obj] if b.line < entry.line]
            if allocations:
                start, ret = allocations[-1]
                result.update(issued=ret.line, extent=start.r[1])
                require(not any(ret.line < free.line < entry.line for _, free in self.freed[obj]),
                        "W8 allocation already freed")
                recycled = [b.line for _, b in self.alloc[obj] if entry.line < b.line < move.line]
                if recycled:
                    result.update(reissued=recycled)
        return result

    def lifetime(self, entry, dispatch):
        obj = entry.r[6]
        assigned = next((p for p in self.points["wassign49"] if p.r[0] == obj
                         and entry.line < p.line < dispatch.line), None)
        if not assigned:
            return {}
        frame = assigned.r[4]
        assignment = self.first(frame+0x94, assigned.line, dispatch.line, obj)
        require(assignment.cpu == assigned.cpu and assignment.pc ==
                (0x1026454e if self.build == "C1.70" else 0x10264412), "wrong frame assignment")
        # A second episode at the same address must not be joined to the first.
        following = [p for p in self.points["wassign49"] if p.line > assigned.line and
                     (p.r[4] == frame or p.r[0] == obj)]
        stop = following[0].line if following else float("inf")
        releases = [p for p in self.points["wrelease49"] if assigned.line < p.line < stop
                    and p.r[4] == frame and p.r[0] == obj]
        result = dict(frame=hex(frame), assign=assigned.line)
        if not releases:
            return result
        release = one(releases, "duplicate +94 release")
        clear = next(p for p in self.points["wclear49"] if p.line > release.line and
                     p.r[4] == frame and p.cpu == release.cpu)
        lr, child_lr = RELEASE[self.build]
        frees = list(self.between("sfree49", release.line, clear.line, release.cpu))
        require(len(frees) == 2, "wrong +94 free count")
        child, parent = frees
        require(child.r[14] == child_lr and child.r[4] == obj and child.r[0] != obj and
                child.r[13]+8 == release.r[13] and parent.r[0] == obj and
                parent.r[14] == clear.r[14] == lr and clear.r[5] == 0 and
                release.r[4:14] == parent.r[4:14] == clear.r[4:14], "foreign +94 free")
        zero = self.first(frame+0x94, clear.line, stop, 0)
        require(zero.pc == lr-1 and zero.cpu == clear.cpu, "unconfirmed +94 clear")
        result.update(release=release.line, free=parent.line, child=hex(child.r[0]),
                      cleared=clear.line, clear_ns=clear.ns,
                      released_before_copy=clear.line < dispatch.line,
                      interval=self.interval(*sorted((clear, dispatch))))
        require(self.accesses(frame+0x94, assignment.line, zero.line) == [], "changed frame +94")
        done = [(a, b) for a, b in self.freed[obj] if parent.line < a.line < b.line < clear.line
                and a.cpu == release.cpu]
        if done:
            result.update(free_return=one(done, "ambiguous release")[1].line)
        result.update(self.owners(frame, assigned, release))
        return result

    def owners(self, frame, assigned, release):
        masks = [p for p in self.points["wmask49"] if assigned.line < p.line < release.line
                 and p.r[5] == frame]
        if len(masks) != 2:
            return {}
        state = 3
        transitions = [state]
        for p in masks:
            mask = p.r[6]
            require(mask in (1, 2) and p.r[4] == state and state & mask, "wrong owner mask")
            state &= ~mask
            after = one(self.between("wafter49", p.line, p.line+4, p.cpu), "mask store")
            require(after.r[4:7] == (state, frame, mask), "bad owner transition")
            store = one(self.accesses(frame+0xc, after.line, after.line+3), "owner byte")
            require(store.cpu == p.cpu and store.addr == frame+0xc and store.size == 1 and
                    store.value == state, "different owner byte")
            tag = "wone49" if mask == 1 else "wtwo49"
            call = next(e for e in reversed(self.points[tag]) if e.cpu == p.cpu and
                        e.line < p.line and e.r[:2] == (frame, mask))
            own = one(self.between("wown49", call.line, p.line, p.cpu), "owner function")
            require(own.r[:2] == (frame, mask) and own.r[13] == p.r[13]+16, "foreign owner")
            transitions.append(state)
        return dict(owners=transitions, last_owner=masks[-1].r[6])

    def accesses(self, addr, first, last, read=False):
        index = self.reads if read else self.writes
        return [a for a in index[addr] if first < a.line < last and a.addr < addr+4
                and addr < a.addr+a.size]

    def path(self, row):
        fe, e = row["fe"], row["epoch"]
        slot = (fe-1) % 8
        pos, cpu = e["line"], e["cpu"]
        record = SERIES[self.build][4]+0x18+(slot % 4)*0x68
        item = self.points["item48"]
        item = one((p for p in item if p.line == pos-1), "missing item48")
        load = next(p for p in reversed(self.points["slotout48"]) if p.line < pos
                    and p.cpu == cpu and p.r[0] == 8 and p.r[4] == slot % 4 + 1)
        callback = next(p for p in reversed(self.points["mem48"]) if p.line < load.line
                        and p.cpu == cpu and p.r[1] == record)
        check_path(self.build, fe, callback, load, item, (cpu, e["addr"], e["value"]))
        pair = self.pairs[row["dev"]]
        require(len(pair) == 2 and pair[-1][0] < row["take"], "missing current VF pair")
        value = e["value"]
        result = dict(fe=fe, tick=row["tick"], slot=slot, word=hex(value), callback=callback.line,
                      object=hex(callback.r[0]), source=hex(callback.r[0]+0x2c), record=hex(record),
                      published=e["ns"], replaced=e.get("replaced"), selected=row["selected"],
                      plausible=0x80000000 <= value < 0xf1000000 and value % 128 == 0,
                      current=value in (pair[0][1], pair[1][1]))
        if self.clocked:
            result.update(self.extended(callback, load, item, value))
        return result

    def audit(self):
        return [self.path(row) for row in self.rows.values()]


def verify_master(path, build):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == MASTERS[build], "wrong firmware")
    offset = ALLOCATOR_STORE[build]-EG_LOAD-8
    seq = data[offset:offset+20]
    require(sha256(seq).hexdigest() == ALLOCATOR_HASH and data.count(seq) == 1,
            "wrong allocator site")


def audit(path, build, digest):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == digest, "changed trace")
    lines = data.decode().splitlines()
    require(lines.count("Case: "+build+" record") == 1, "wrong boot")
    return Trace(build, lines).audit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("build", choices=POOL)
    parser.add_argument("sha256")
    parser.add_argument("--master", type=Path, required=True)
    args = parser.parse_args()
    verify_master(args.master, args.build)
    print(json.dumps(audit(args.log, args.build, args.sha256)))
