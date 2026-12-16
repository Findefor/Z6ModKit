"""Offline stock selection of CFexpress/XQD and SD, stopping before admission."""

import argparse
import json
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_R3 as R3

from avc_w8_media import MediaLane, SITES
from avc_w8_upper import SITES as UPPER
from check_w8_admission import Boundary
from check_w8_media import PreparedProbe, PreparedSession, encode, library, upper
from analyze_frame_producer import BASE, BUILDS, load_master
from movie_iip_model import MODEL, PIN
from trace_mipu_wait import LR, R0, R1, R2, R4, code_hooks, registers, word
import w8_ipcu_model as ipcu

TRACE = Path(__file__).resolve().parents[1] / 'docs/experiments/avc-w8-slot-routes.json'
SD_INPUT = 0x04282014
SD_MASK = 1 << 14
PRESENCE_RETURN = {'C1.70': 0x10484fa9, 'C1.62': 0x104840d9}
TRANSPORT = {'C1.70': 0x1038a75a, 'C1.62': 0x10389a46}
INPUTS = {'neither': (False, False), 'sd': (False, True),
          'cf': (True, False), 'both': (True, True)}
CASES = {'C1.70': tuple(INPUTS), 'C1.62': ('sd', 'cf', 'neither')}


class SlotLane(MediaLane):
    def inspect(self, variant):
        t, m, s = self.t, SITES[self.build], UPPER[self.build]
        self.slot_route = dict(gpio=[], sd_send=None, before_sd=None, transport=None)

        def at_probe(cpu, pc, width, unused):
            if pc == s.probe:
                # Supply only the model input bit, leaving other GPIO bits unchanged.
                before = word(t, SD_INPUT)
                model_value = before & ~SD_MASK if self.sd else before | SD_MASK
                t.put(SD_INPUT, 'I', model_value)
                self.slot_route['pin'] = [pc, before, model_value]
            elif pc == s.gpio_read+0x2e:
                address, caller = registers(cpu, R2, LR)
                if caller == PRESENCE_RETURN[self.build]:
                    bit, = t.unpack(cpu.reg_read(R1)+4, 'B')
                    self.slot_route['gpio'].append([pc, address, bit, word(t, address), caller])
            elif pc == m.driver+0x4e0:
                x, y, z, p = registers(cpu, R0, R1, R2, R3)
                # The caller defines byte 0 and word +4, NOT the padding bytes.
                assert self.slot_route['sd_send'] is None
                self.slot_route['sd_send'] = [pc, x, y, z, *t.unpack(p, 'B'), word(t, p+4)]
                self.slot_route['before_sd'] = [list(t.unpack(s.slots, '2B')), self.callbacks()]
            else:
                root = cpu.reg_read(R4)
                pointer, enabled = t.unpack(root, '2I')
                target = cpu.reg_read(R0)
                assert t.unpack(pc, 'H') == (0x6800,)  # ldr r0, [r0]
                self.slot_route['transport'] = [pc, root, pointer, enabled, target]
                self.stop_slot_probe('sd-transport-uninitialized')

        with code_hooks(t, dict.fromkeys((s.probe, s.gpio_read+0x2e, m.driver+0x4e0,
                                          TRANSPORT[self.build]), at_probe)):
            super().inspect(variant)

    def callbacks(self):
        return [[row[1], row[2], row[4], row[5]] for row in self.media['events']
                if row[0] == 'callback']

    def stop_slot_probe(self, stop):
        e = self.media
        self.slot_route.update(stop=stop, slots=list(self.t.unpack(self.sites.slots, '2B')),
                               bus=self.card_bus.report(), turns=e['turns'])
        for event in ('put', 'take'):
            packets = (row for row in e['events'] if row[0] == event)
            self.slot_route[event] = [[pc, packet[0], *packet[2:]]
                                      for _, pc, _, packet in packets]
        self.slot_route['requests'] = [[row[1], *row[2]] for row in e['events'] if row[0] == 'request']
        self.slot_route['callbacks'] = self.callbacks()
        raise Boundary(dict(route=self.slot_route))

    def dispatch_slots(self, worker, driver):
        for _ in range(6):
            task = driver if driver.pending() else worker if worker.pending() else None
            if task is None:
                self.stop_slot_probe('media-tasks-idle')
            self.media['turns'].append(task.step(self))
        raise AssertionError('media tasks still runnable past the experiment bound')


class Probe(PreparedProbe):
    producer_type = SlotLane


def sample(data, build, h264, peer, cf, sd):
    class Session(PreparedSession):
        probe_type = Probe

        def connect(self, *args):
            probe = super().connect(*args)
            probe.r.media_case = 'held' if cf else 'absent'
            probe.r.sd = sd
            return probe

    return encode(upper.guest(data, build, h264, peer, 'cold', session_type=Session)['route'])


def run(data, build):
    with library(MODEL/'expeed6_h264.c') as h264, ipcu.library(MODEL/'expeed6_dsp.c') as peer:
        cases = {name: sample(data, build, h264, peer, *INPUTS[name]) for name in CASES[build]}
    return dict(build=build, sha256=BUILDS[build][0], load_base=hex(BASE), pin=PIN, cases=cases)


def validate(record):
    build = record['build']
    assert record['sha256'] == BUILDS[build][0] and record['load_base'] == hex(BASE)
    assert record['pin'] == PIN and set(record['cases']) == set(CASES[build])
    m, s = SITES[build], UPPER[build]
    for name, result in record['cases'].items():
        cf, sd = INPUTS[name]
        probe, before, after = result['pin']
        assert probe == hex(s.probe)
        assert before & ~SD_MASK == after & ~SD_MASK
        assert after & SD_MASK == (0 if sd else SD_MASK)
        assert result['gpio'] == [[hex(s.gpio_read+0x2e), SD_INPUT, 14, after,
                                   hex(PRESENCE_RETURN[build])]] * (1 + sd)
        # Both packets get through the queue unchanged. SD cannot make slot 0
        # usable, nor can a failed CF attach produce an SD completion.
        packets = [[0x043a0000 if present else 0x043a0001, n,
                    int(present), int(present), 0] for n, present in enumerate((cf, sd))]
        for key, pc in (('put', m.push), ('take', m.pop)):
            assert result[key] == [[hex(pc), *packet] for packet in packets]
        assert result['requests'] == [[hex(m.driver+0x23c), 2, n, 0]
                                      for n, present in enumerate((cf, sd)) if present]
        assert result['bus']['first'] == ['r', hex(s.status), '0x2b000010', 4, int(cf)*0x400]
        cfg = [['r', hex(m.config), hex(0x2a800000+off), 4, '0xffffffff']
               for off in (0x3c, 4, 0x34)]
        assert result['bus']['cfg'] == cfg * (4 if cf else 0)
        callback = hex(m.pop+0xe6)
        replies = ([[callback, 0x043a0040, 0x043a0089, 0]] if cf
                   else [[callback, 0x043a0041, 0x043a0080, 0]])
        if not sd:
            replies.append([callback, 0x043a0041, 0x043a0080, 1])
        assert result['callbacks'] == replies
        assert result['slots'] == [1 if cf else 2, 0 if sd else 2]
        assert result['before_sd'] == ([result['slots'], replies] if sd else None)
        assert result['stop'] == ('sd-transport-uninitialized' if sd else 'media-tasks-idle')
        assert result['sd_send'] == ([hex(m.driver+0x4e0), 8, 1, 8, 1, 1] if sd else None)
        assert result['transport'] == ([hex(TRANSPORT[build]), '0xc1808930', 0, 0, 0] if sd else None)
        turns = result['turns']
        assert len(turns) == (3 if cf else 1)
        assert turns[-1][4] == ([0x01000035, 2, 1] if sd else [0x01000037, 1, 0x21])

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=CASES)
    parser.add_argument('master', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check-trace', action='store_true')
    mode.add_argument('--trace', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        parser.error('validation requires assertions')
    result = run(load_master(args.master, args.build), args.build)
    validate(result)
    if args.check_trace and result != json.loads(TRACE.read_text())[args.build]:
        raise SystemExit('changed evidence: inspect --trace before updating')
    if args.trace:
        print(json.dumps(result, indent=2))
    else:
        print(f'{args.build} PASS: two detect inputs and distinct pre-admission paths')


if __name__ == '__main__':
    main()
