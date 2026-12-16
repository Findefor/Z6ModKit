"""One capture guest, from the mode-zero request to native node 5.2 and AVC.

The lower encoder and writer have their own OPEN fixture. In particular, a
dispatcher acknowledgement is *not* proof of a successful higher OPEN.
"""

from contextlib import contextmanager, ExitStack
from typing import NamedTuple
import struct
import subprocess

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R6 as R6

from analyze_frame_input import SOURCE
from avc_output_source import SITES as OUTPUT, _nal_records
from avc_pixel_planes import C_SIZE, POISON, Y_SIZE
from avc_pixel_request import DRIVER_FLAG
from avc_producer_config import descriptor, REFILL
from avc_producer_stream import frame_addresses
from avc_w8_admit import CFG
from avc_w8_graph import states
from avc_w8_lane import Lane, MASK, digest, image, surface
from avc_w8_mipu import BASE as MIPU, FILL, STRIDE, W, scene
from avc_w8_port import NEXT_WAIT
from avc_w8_restart import SITES as START
from check_avc_output import counts, resume_outer
from check_avc_pixels import observe_results, pulse, run_writer, start_job
from check_w8_admission import Boundary, NODES
from movie_iip_model import IIP
from movie_mode2_upper import ORIGIN_STACK, ORIGIN_TCB
from trace_card_avc import AVC_ACTIVE
from trace_card_wait import select_task
from trace_iip_completion import wait_state
from trace_mipu_wait import (LR, PC, R0, R1, R2, R4, SET, SP, STOP, code_hooks,
                             registers, return_from_service, word)


class Sites(NamedTuple):
    caller: int
    api: int
    phase: int
    publisher: int
    arm: int
    selector: int
    writer: int
    second_wait: int
    relay: int
    owner_load: int
    bind_owner: int
    bind_store: int
    owner_event: int
    owner_post: int
    owner_done: int


SITES = {
    'C1.70': Sites(0x103ec07c, 0x10325c16, 0x10319978, 0x1023283a, 0x10321d6c,
                   0x1031a07c, 0x1032139c, 0x10269edc, 0x10323dc6, 0x1043e244,
                   0x103f31e0, 0x10324d34, 0x103ee5cc, 0x103eecd4, 0x103edc40),
    'C1.62': Sites(0x103ed7a0, 0x103252a2, 0x10319004, 0x1023277a, 0x103213f8,
                   0x10319708, 0x10320a28, 0x10269da0, 0x10323452, 0x1043d384,
                   0x103f4904, 0x103243c0, 0x103efcf0, 0x103f03f8, 0x103ef364),
}


def active(t, pair):
    return tuple(bytes(t.cpu.mem_read(addr, size)) for addr, size in zip(pair, (Y_SIZE, C_SIZE)))


def hashes(planes):
    return [digest(p) for p in planes]


def decode_idr(data, expected):
    # This capture configuration does not promise neutral C. Check the
    # actual interleaved components, not the gray oracle of the older guest.
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-f', 'h264', '-i', 'pipe:0',
                          '-pix_fmt', 'nv12', '-f', 'rawvideo', 'pipe:1'],
                         input=data, capture_output=True, check=True).stdout
    assert raw == b''.join(expected) and len(raw) == Y_SIZE+C_SIZE
    return hashes((raw[:Y_SIZE], raw[Y_SIZE:]))


class RecordingLane(Lane):
    reuse_dispatcher = True
    last_factory = 19  # F16..19 are the four candidates for the other IIP bank

    def inspect(self, variant):
        t, b = self.t, self.build
        u, s, q = self.movie.u, SITES[b], START[b]
        self.service = self.requests.service
        self.site, self.base = s, u.dispatch_state
        self.log, self.pictures, self.frames30, self.stores = [], [], [], []
        self.submission = None
        self.cache, self.cards, self.pixels, self.samples = {}, {}, {}, []
        # Isolate observer events from the backend's own operation log.
        if self.bridge is not None:
            self.bridge.rows = []
        self.end_route = []
        self.owner_chain = []
        self.reports = []
        self.cadence = []
        self.wait_sites = []
        self.refs = []
        self.counter_store = []
        refill = REFILL[b]
        probes = (s.caller, s.api, s.phase, s.publisher, s.arm, s.selector, s.writer, s.writer+0x30,
                  SOURCE[b].factory+0x16c, SOURCE[b].factory+0x170,
                  u.dispatch_post, u.handler, u.emit, u.receive, u.handler+0xae, s.relay,
                  s.relay+0xaf4, s.relay+0x9e0, s.relay+0x912, s.relay+0x186,
                  s.bind_store, s.owner_event, s.owner_post, s.owner_post+4, u.owner_handler+0x42,
                  u.owner_constructor+0x44,
                  q.start, q.compare, q.missing, q.refuse, q.result, self.movie.s.higher_stop,
                  t.s.event_a8, t.s.submit, self.service.encoder.enqueue, self.service.encoder.after_enqueue,
                  t.s.event_a8+0x62, s.second_wait, refill[0], refill[0]+16, *refill[2:])
        with ExitStack() as stack:
            for lo, end in [(self.base+0x12, self.base+0x13), (self.base+0x110, self.base+0x12f)] + [
                    (frame_addresses(i)[0]+0x30, frame_addresses(i)[0]+0x37)
                    for i in range(1, self.last_factory+1)]:
                handle = t.cpu.hook_add(UC_HOOK_MEM_WRITE, self.store, begin=lo, end=end)
                stack.callback(t.cpu.hook_del, handle)
            stack.enter_context(code_hooks(t, dict.fromkeys(probes, self.see)))
            super().inspect(variant)

    def store(self, cpu, op, addr, size, value, unused):
        pc = cpu.reg_read(PC)
        if self.base <= addr < self.base+0x130:
            item = (pc, addr-self.base, size, value)
            if addr == self.base+0x124:
                self.counter_store.append(item)
            else:
                self.log.append(('store', *item))
        else:
            self.stores.append((pc, addr, size, value))

    def see(self, cpu, pc, width, unused):
        t, b, u, s, base = self.t, self.build, self.movie.u, self.site, self.base
        x, y, z, frame, lr = registers(cpu, R0, R1, R2, R4, LR)
        q, e = START[b], self.service.encoder
        if pc == SOURCE[b].factory+0x16c:
            self.cadence.append((pc, frame, x, *t.unpack(y, '2I')))
        elif pc == SOURCE[b].factory+0x170:
            self.cadence[-1] += (pc, x)
        elif pc == s.writer:
            n = word(t, x)
            assert x == frame_addresses(n)[0] and lr-5 == SOURCE[b].factory+0x222
            self.frames30.append((n, x, lr-5, *t.unpack(base+0x12, 'BB'), word(t, base+0x114),
                                  word(t, base+0x124), word(t, x+0x270)))
        elif pc == s.writer+0x30:
            f = self.frames30[-1][1]
            self.frames30[-1] += t.unpack(f+0x30, '2I')
        elif pc == s.caller:
            self.log.append(('caller', pc, *t.unpack(base+0x12, 'BB')))
        elif pc == s.api:
            self.log.append(('request', pc, lr-5, t.unpack(x, 'B')[0], y))
        elif pc == u.dispatch_post:
            self.log.append(('post', pc, lr-5, x, z, bytes(cpu.mem_read(y, min(z, 2))).hex()))
        elif pc == s.phase:
            self.log.append(('phase', pc, *t.unpack(x+8, 'BB')))
        elif pc == s.arm:
            cfg = word(t, frame+0x144)
            self.log.append(('arm', pc, frame, *t.unpack(frame+13, 'B'), *t.unpack(cfg+0x107, 'B'),
                             word(t, cfg+0x474), word(t, frame+0x270)))
        elif pc == s.publisher:
            self.log.append(('capture', pc, x, y, z))
        elif pc == s.selector:
            self.log.append(('selector', pc, word(t, base+0x120)))
        elif pc == u.handler:
            self.log.append(('higher', pc, x))
        elif pc == q.start:
            self.log.append(('start', pc, lr-5, x, y, word(t, y)))
        elif pc == q.compare:
            self.log.append(('snapshot', pc, y, *t.unpack(cpu.reg_read(SP)+0x18c, 'B')))
        elif pc == q.missing:
            self.log.append(('missing', pc, x, word(t, frame)))
        elif pc == q.refuse:
            self.log.append(('refuse', pc, x, y))
        elif pc == q.result:
            self.log.append(('open_result', pc, *t.unpack(cpu.reg_read(R6), '2I')))
        elif pc in (u.emit, u.receive):
            self.log.append(('emit' if pc == u.emit else 'receive', pc, x, y))
        elif pc == u.handler+0xae:
            self.log.append(('self_post', pc, x, y))
        elif pc == self.movie.s.higher_stop:
            self.log.append(('higher_stop', pc))
        elif pc == s.relay and x == 0x04180101:
            self.end_route.append(('relay', pc, x, y, lr-3, word(t, base+0x48)))
        elif pc in (s.relay+0xaf4, s.relay+0x9e0, s.relay+0x912, s.relay+0x186):
            if self.end_route:
                self.end_route.append(('branch', pc, x, z, t.unpack(cpu.reg_read(SP), 'B')[0]))
        elif pc == s.bind_store:
            assert y == base and x == s.owner_event | 1
            self.owner_chain.append(('bind', pc, lr-5, y+0x48, x))
        elif pc == s.owner_event:
            self.owner_chain.append(('recipient', pc, x, t.unpack(y, 'B')[0], lr-5))
        elif pc in (s.owner_post, s.owner_post+4):
            self.owner_chain.append(('queue', pc, x, self.owner_queue()))
        elif pc == u.owner_constructor+0x44:
            self.owner_chain.append(('post', pc, x, z, t.unpack(y, 'B')[0] if z and y else None, lr & ~1))
        elif pc == u.owner_handler+0x42:
            self.owner_chain.append(('dispatch', pc, x, y))
        elif pc == s.second_wait:
            self.wait_sites.append((self.subject, pc, word(t, x), y))
        elif pc in (*REFILL[b][2:], REFILL[b][0], REFILL[b][0]+16):
            if self.pictures:
                self.log.append(('bank', self.subject, pc, x, word(t, self.reg.handler_context+0x90)))
        elif pc == t.s.event_a8:
            f = word(t, x+12)
            if word(t, f) < 12:
                return
            assert (f, x) == frame_addresses(self.subject)[::2]
            cfg = word(t, f+0x144)
            assert cfg == CFG
            self.submission = dict(n=self.subject, gate=pc, frame=f, arg=x, skip=word(t, x+4),
                                   route=t.unpack(x+0x74, 'B')[0], fields=t.unpack(f+0x30, '2I'),
                                   cfg=t.unpack(cfg+0x2795, 'B')[0], other=word(t, f+16),
                                   card=word(t, f+0xa8), mode=t.unpack(f+13, 'B')[0])
        elif pc == t.s.submit:
            item = self.submission
            triple = t.unpack(x, '3I')
            assert frame == item['frame'] and triple == (item['card']+0x18, 1, 0)
            item.update(submit=pc, call=lr-5, triple=triple)
        elif pc == e.enqueue:
            if self.submission is None or 'submit' not in self.submission:
                return
            assert (x, y) == (e.queue, 0)
            data = bytes(cpu.mem_read(z, 32))
            assert data == cpu.mem_read(self.submission['triple'][0], 28) + bytes(4)
            self.submission.update(enqueue=pc, queue=x, lane=y, packet=data.hex())
        elif pc == e.after_enqueue:
            assert x == 1
            self.submission.update(accepted=x, after=pc)
        elif pc == t.s.event_a8+0x62:
            assert (x, y) == (0x041b0080, self.submission['frame'])
            self.submission.update(notice=(pc, x, y, z))

    @contextmanager
    def switch(self):
        t = self.t
        saved, current = t.cpu.context_save(), word(t, self.wait.current)
        try:
            yield
        finally:
            t.cpu.context_restore(saved)
            select_task(t, self.wait, current)

    def owner_queue(self):
        # The owner has its own 80 x 36-byte callback ring, not D's FIFO.
        t, q = self.t, self.movie.u.owner_lock-0xb4c
        depth, cursor = t.unpack(q+0xb40, '2I')
        assert depth < 80 and cursor < 80
        return [t.unpack(q+36*((cursor+i) % 80), 'IB') for i in range(depth)]

    def startup(self):
        if self.trial != 'unbound':
            # Run the actual boot literal load/BL. No host callback store.
            with self.switch():
                self.call(self.site.bind_owner, self.site.bind_owner+6)
            assert word(self.t, self.base+0x48) == self.site.owner_event | 1
        super().startup()
        t, m = self.t, self.movie
        table = word(t, word(t, word(t, 0x10100024)+0x3c)+0x1bc)
        for selector in (0x80220100, 0x80240200, 0x80250300):
            self.flags.services[selector] = word(t, table+4*((selector >> 16)-0x10000))
        with self.switch():
            select_task(t, self.wait, ORIGIN_TCB)
            self.recording_request()
            assert m.dispatch.pending() == 1
            assert m.dispatch.run() == (m.dispatch.handle, 3, 0x21)
            assert t.unpack(self.base+0x12, 'BB') == (1, 0)

    def recording_request(self):
        self.call(self.site.caller, STOP, stack=ORIGIN_STACK)

    def issue(self, n):
        super().issue(n)
        if n != 2:
            return
        t, m = self.t, self.movie
        with self.switch():
            d, high = m.dispatch, m.higher
            assert d.handle == word(t, d.obj+32) and d.pending() == 1
            assert d.run() == (d.handle, 3, 0x21)
            assert high.pending() == 0x10 and word(t, self.base+0x120) == 1
            if self.trial == 'hold_start':
                return  # no 04180000, no second readiness contribution
            # Let the higher task process *both* its 0x10 and the self-post
            # 0x4000. Do not mask the refusal just to keep the graph live.
            self.refused_start(high.run())

    def refused_start(self, wait):
        d, t = self.movie.dispatch, self.t
        assert wait == (self.movie.phase_reply, 2, 1)
        assert d.pending() == 1 and d.run() == (d.handle, 3, 0x21)
        assert t.unpack(self.base+0x12, 'BB') == (3, 0) and word(t, self.base+0x114) == 1
        self.arm_stop()

    def arm_stop(self):
        t, m, service = self.t, self.movie, self.service
        assert m.movie_posts() == [2]
        assert service.resume_to_park(2) == (service.outer_reply, 4, 1)
        before = word(t, service.waits[0]['pattern_output'])
        assert before == 2
        outer = service.loops[0]
        assert service.resume_to_park(0) == (*outer[1:3], 0x21)
        self.log.append(('outer_stop', outer[3], before, m.movie_posts(), self.avc.frames))

    def setup_live(self):
        super().setup_live()
        self.map_rows(self.rows[2:])
        self.prime_cards(0)
        assert not any(sum(self.second_bank(), []))

    def second_bank(self):
        return [[self.dev.read(IIP+0x2300+i*64+w*4) for w in range(9)] for i in range(4)]

    def prime_cards(self, first):
        for i in range(first, first+4):
            ref = self.at_start['refs'][i]
            card = descriptor(self.t, ref['card_a8'])
            dst, w, height = self.targets[i][0]
            assert (w, height) == (1920, 1080) and tuple(dst) == tuple(card['planes'])
            assert self.rows[i][8] == word(self.t, ref['w8']+0x2c)
            # Backing was just mapped and has never been used. Poison is
            # never written to a produced image or a recycled card slot.
            for addr, size in zip(dst, (Y_SIZE, C_SIZE)):
                assert self.t.cpu.mem_read(addr, size) == bytes(size)
                self.t.cpu.mem_write(addr, b'\xed'*size)

    def active_outputs(self, index):
        # The pin caches W4/5/6 destinations. Predict the hit independently
        # of its transfer log. The selected W3 must always be written here.
        active = []
        for dest in self.targets[index]:
            key = tuple(dest[0])
            gen = self.sensor.lib.w8_generation()
            if self.cache.get(key) != gen or not gen:
                active.append(dest)
                self.cache[key] = gen
        assert active[0] == self.targets[index][0]
        return active

    def live_tick(self, index):
        t, sensor = self.t, self.sensor
        if index == 4:
            bank = self.second_bank()
            assert all(row[3] and row[8] for row in bank)
            self.rows.extend(bank)
            self.map_rows(bank)
            self.prime_cards(4)
        switch = 0 if self.trial == 'first_b' else 1
        if index == switch and self.trial not in ('no_develop', 'late', 'hold_start'):
            # Change only at the FE. The equal-key control presents the
            # same B scene without the exposure change which invalidates it.
            sensor.raw[:] = scene('B')
            self.fire_sensor('steady' if self.trial == 'cached' else 'change')
        elif index >= 3:
            self.fire_sensor('steady')
        row, ref = self.rows[index], self.at_start['refs'][index]
        src = tuple(t.unpack(ref['w8']+0x2c, '2I'))
        assert row[8] == src[0] and src == tuple(sensor.pairs[index % 2])
        # Snapshot *before* the measured IIP transaction, not at IDR time.
        original = tuple(surface(t, addr, STRIDE, 1920, rows) for addr, rows in zip(src, (1080, 540)))
        super().live_tick(index)
        lv = self.live[-1]
        dst = tuple(lv['destinations'][0]['pair'])
        actual = active(t, dst)
        assert actual == original and hashes(actual) == lv['crop']
        assert dst not in self.cards
        self.cards[dst] = index
        self.pixels[index] = original
        target = 'B' if index >= switch and self.trial not in ('late', 'hold_start') else 'A'
        matched = self.matches_scene(index, original, target)
        prior = next((p for p in reversed(self.pictures) if p['src'] == src), None)
        self.pictures.append(dict(index=index, target=ref['n'], slot=ref['card_a8'], w8=ref['w8'],
                                  src=src, dst=dst, expected=target, matches_scene=matched,
                                  previous_row=None if prior is None else prior['index'],
                                  generation=lv['generation'], crop=lv['crop'],
                                  first_read=lv['first_w8'], last_read=lv['last_w8'],
                                  reads=lv['reads'], writes=lv['writes'], first=lv['first_card'],
                                  last=lv['last_card'], status=lv['status'], bus=lv['bus']))
        self.log.append(('lv', index, len(self.samples), lv['generation'], *dst))

    def matches_scene(self, index, pixels, target):
        # A generation counter or a live IRQ alone cannot certify bytes.
        s = self.sensor
        if not self.producer['events']:
            assert all(p == FILL*len(p) for p in pixels)
            return False
        intended = 2 if target == 'B' else 1
        if index and self.trial != 'first_b':
            changed = pixels[0] != self.pixels[0][0]
            assert changed == (s.lib.w8_generation() == 2)
        return s.lib.w8_generation() == intended

    def fire_sensor(self, stage):
        s = self.sensor
        s.io.clear()
        factor = 1 if self.trial == 'cached' else 0.5
        before = s.lib.w8_read(0x24)
        assert s.lib.w8_fire(0, factor) == 1
        if s.error:
            raise s.error
        io = s.check_bus(stage)
        self.log.append(('sensor', len(self.live), digest(s.raw.tobytes()), factor, before, s.lib.w8_read(0x24),
                         s.lib.w8_generation(), io, [image(self.t, pair) for pair in s.pairs]))

    def deliver_sensor(self):
        # Present only the model's actual pending word, never an invented
        # 0x400 or a software event. A coalesced level has no frame ID.
        t, s = self.t, self.sensor
        status = s.lib.w8_read(0x24)
        assert status == 0x1000
        first = len(self.flags.calls)
        with self.switch():
            t.put(MIPU+0x24, 'I', status)
            t.on_irq_stack(s.m.irq[0])
        events = [a[:2] for _, op, a, _ in self.flags.calls[first:] if op == SET]
        assert s.writes[-1][1:] == (0x24, status) and not s.lib.w8_read(0x24)
        assert (self.group, 0x400000) in events
        self.log.append(('mipu_irq', self.subject, s.m.irq[0], status, s.writes[-1], events))

    def receiver(self, n, key, stop):
        answer = super().receiver(n, key, stop)
        if key != (5, 2):
            return answer
        item = self.submission
        if item is None:
            f, _, a = frame_addresses(n)
            assert self.trial == 'late' and n == 12 and word(self.t, a+4) == 1
            item = dict(n=n, gate=None, frame=f, arg=a, skip=word(self.t, a+4), packet_at=answer[1])
        assert item['n'] == n
        self.submission = None
        self.samples.append(item)
        self.log.append(('node5.2', n, item.get('accepted'), len(self.live)))
        if 'accepted' in item:
            slot = item['card']
            pair = self.t.unpack(slot+0x2c, '2I')
            index = self.cards[pair]
            assert index == n-12 and active(self.t, pair) == self.pixels[index]
            assert self.pictures[index]['slot'] == slot
            # No second call to submit. Observe the actual timer, adapter,
            # two queues, register stores and any driver WAIT in this CPU.
            r = self.requests.accepted(len(self.requests.requests)+1, slot+0x18, bytes.fromhex(item['packet']))
            assert r['queue_packet_hex'] == item['packet']
            now = image(self.t, self.pictures[index]['src'], 1920, 1080)
            item.update(row=index, bytes=hashes(active(self.t, pair)), current_w8=now, ordinal=r['ordinal'],
                        timer=r['timer'], append=r['ring_append'], depths=r['consumers'],
                        take=r['dequeued'], indexed=r['indexed_planes'], driver=r['driver_wait'])
            self.log.append(('cyclic', n, *r['final_cursors'], bool(r['driver_wait'])))
        return answer

    def terminal(self, n):
        f, g, a = frame_addresses(n)
        assert states(self.t, g) == [3]*11
        ref = self.references()['refs'][n-12]
        assert ref['identity'] == (f, g, a) and not ref['member']
        self.refs.append(ref)
        self.log.append(('terminal', n, ref['owner'], ref['skip']))

    def follow_next(self):
        self.terminal(12)
        if self.trial == 'hold_start':
            return
        if self.trial == 'late':
            self.deliver_image('after_terminal')
        last = 13 if self.trial == 'late' else 17
        for n in range(13, last+1):
            self.next_frame(n)
        if last == 17:
            self.encode_group()

    def next_frame(self, n):
        t, k, gs = self.t, self.wait, self.gs
        first = self.send_next(n)
        self.fire()
        self.interrupt(0, f'ack{n}')
        self.resume_wait(first, self.route.post+0x4a)
        self.until(self.route.post+0x4a, k.parked)
        second = self.park(first[0]['task'], self.reply_group, timeout=10000)
        self.interrupt(1, f'rx{n}')
        self.resume_wait(second, self.payload.s.sender+0x4c)
        self.finish_sender()
        self.until(gs.complete, gs.receiver+0x20)
        f, g, a = frame_addresses(n)
        self.receiver(n, (2, 0), gs.complete)
        self.until(gs.complete, gs.receiver+0x20)
        branch = NEXT_WAIT[self.build]
        tc, packet = self.receiver(n, (3, 0), branch)
        dest = t.cpu.reg_read(SP)
        assert registers(t.cpu, R1, R2) == (MASK, dest) and word(t, dest) == MASK
        self.until(branch, k.parked)
        sleeping = t.unpack(tc+0x2b, 'B') == (2,)
        if sleeping:
            barrier = self.park(tc, self.group, MASK, timeout=1000)
            if any(self.dev.status()):
                self.deliver_image('update')
                assert wait_state(t, self.flags, barrier[0])['state'] == 2
            self.live_tick(len(self.live))
            self.deliver_image(f'lv{n}')
            self.resume_wait(barrier, branch+4)
        else:
            assert self.trial == 'late' and n == 13
            t.advance(k.parked, branch+4)
        self.log.append(('lane3', n, packet, sleeping, word(t, dest), len(self.live)))
        self.until(branch+4, gs.complete)
        self.until(gs.complete, gs.receiver+0x20)
        self.deliver_sensor()

        def awake(cpu, pc, width, unused):
            assert t.unpack(word(t, k.current)+43, 'B') == (1,), self.flags.calls[-1]

        with code_hooks(t, {k.parked: awake}):
            for batch in (NODES[4:5], ((4, 2), (0, 2), (5, 2)), ((5, 3), (0, 3))):
                self.scheduler()
                for key in batch:
                    self.stage = 'F%d.%d.%d' % (n, *key)
                    self.receiver(n, key, gs.complete)
                    assert registers(t.cpu, R0, R1) == (key[0] << 28 | key[1] << 24, g)
                    self.until(gs.complete, gs.receiver+0x20)
            self.scheduler()
        self.terminal(n)

    def first_idr(self):
        obs, t, m = self.probe, self.t, self.avc
        pair = tuple(m.inputs[:2])
        original = self.pixels[0]
        assert self.cards[pair] == 0 and active(t, pair) == original
        # The older observer's neutral-C check is not applicable here. Use
        # its bounded apertures/guard and parse+decode the actual bank instead.
        start = len(m.events)
        m.fire()
        assert (m.frames, m.status, m.irq) == (1, 0x1080, True)
        data = bytes(t.cpu.mem_read(obs.bank, m.bank_off))
        assert 0 < len(data) <= obs.limit
        nals = _nal_records(data, obs.bank)
        assert [x[0] for x in nals] == [9, 7, 8, 5] and m.ring_off == len(nals)*8
        records = [struct.pack('<II', ptr, (kind << 27) | size) for kind, size, ptr in nals]
        assert t.cpu.mem_read(obs.ring, m.ring_off) == b''.join(records)
        expected = [('read', *item) for item in zip(pair, original)]
        expected.append(('write', obs.bank, data))
        expected.extend(('write', obs.ring+8*i, raw) for i, raw in enumerate(records))
        bus = [e for e in m.events[start:] if e['kind'] == 'dma']
        assert [(e['direction'], e['address'], e['size'], e['sha256']) for e in bus] == [
            (op, address, len(payload), digest(payload)) for op, address, payload in expected]
        obs.records.append(nals)
        obs.units.append(data)
        return dict(size=len(data), sha256=digest(data), nals=nals, status=m.status, dma=bus,
                    decoded=decode_idr(data, original))

    def encode_group(self):
        t, service, p, obs = self.t, self.service, self.requests, self.probe
        m, out = self.avc, OUTPUT[self.build]
        assert len(p.requests) == 6 and not service.rows and not m.frames
        obs.inputs = p.requests
        obs.pair = lambda k: p.requests[k-1]['planes']
        assert not any(e['kind'] == 'dma' for e in m.events)
        config = obs.configure()
        tests, copies, results = [], [], []
        cmp_pc = out.stage_copy+0x16

        def gate(cpu, pc, width, unused):
            if pc == out.stage_copy:
                dest, source, length = registers(cpu, R0, R1, R2)
                assert length == 0xc4
                copies.append((dest, source, length))
            elif pc == cmp_pc:
                tests.append((pc, *registers(cpu, R1, R2)))
            elif pc == cmp_pc+0x40:
                assert tests[-1][1] < tests[-1][2]
                tests[-1] += (pc,)
            else:
                self.reports.append((pc, cpu.reg_read(LR)-5, len(results), *registers(cpu, R0, R1, R2)))

        with ExitStack() as stack:
            hooks = (out.stage_copy, cmp_pc, cmp_pc+0x40, out.format_group, out.publish)
            stack.enter_context(code_hooks(t, dict.fromkeys(hooks, gate)))
            callbacks, releases, reads = observe_results(stack, p, obs, 60)
            for i in range(6):
                if i:
                    tick = p.tick()
                    assert tick['driver_wait'] and not tick['ring_append'] and not tick['dequeued']
                assert not start_job(p, m)
                au = self.first_idr() if not i else obs.encode()
                irq = p.capture_irq(m)
                assert irq['status'] == au['status'] and not m.status
                assert len(callbacks) == len(releases) == i+1
                assert t.unpack(releases[-1]-4, 'B') == (0,)
                assert t.unpack(out.result_ring, '2I') == (i+1, i)
                work = p.resume_inner()
                assert work and not work['driver_wait']
                assert t.unpack(out.result_ring, '2I') == (i+1, i+1)
                with code_hooks(t, dict.fromkeys(service.encoder.ring_locks, return_from_service)):
                    resume_outer(service)
                assert len(tests) == len(copies) == i+1
                dest, src, size = copies[-1]
                assert t.cpu.mem_read(dest, size) == t.cpu.mem_read(src, size)
                results.append(dict(result=au, irq=irq['status'], callback=callbacks[-1],
                                    released=releases[-1], stage=copies[-1], compare=tests[-1],
                                    cursors=t.unpack(out.result_ring, '2I'),
                                    yc=counts(t, service.encoder.queue)))
                self.log.append(('staged', i+1, *tests[-1]))
            assert not self.reports and not counts(t, self.bridge.q)[1]
            for addr, used, size in ((obs.bank, m.bank_off, obs.window), (obs.ring, m.ring_off, obs.ring_size)):
                assert t.cpu.mem_read(addr+used, size-used) == POISON*(size-used)
            end = self.flush_group()
            assert self.reports[0][0] == out.format_group and len(self.reports) == 1
            assert reads == set(range(obs.ring, obs.ring+m.ring_off))
        assert not any(e.get('origin') == 'host' for e in m.events)
        self.codec = dict(setup=config, results=results, callback_pc=out.callback, release_pc=out.release,
                          format=self.reports, end=end, transfer=self.bridge.rows,
                          publish_pc=out.publish, staged=word(t, out.result_ring+0x89d8+0x2df0),
                          output=counts(t, service.encoder.queue+0x24), writer=counts(t, self.movie.mux.s.queue),
                          file_size=self.movie.mux.path.stat().st_size)

    def finish(self, graph, follow):
        if not self.refs:
            self.terminal(12)
        # Keep raw reference identity and pixel identity separate, even when
        # the same capture address reappears in the next bank.
        src = self.producer
        irq = [(r['name'], r['status'], r['group_bits']) for r in self.irqs]
        raise Boundary(dict(log=self.log, fields=self.frames30, stores=self.stores, increments=self.counter_store,
                            exposure=src, image_irqs=irq, bank=self.rows, packets=self.payloads,
                            field_access=self.frame_flags, f12_timing=self.flow, cadence=self.cadence,
                            dispatch_base=self.base, selection=self.selection,
                            waits=self.wait_sites, refs=self.at_start['refs'], terminal=self.refs,
                            final=self.references()['refs'], graph=graph['turns'], heap=graph['heap_calls'],
                            pictures=self.pictures, submissions=self.samples, codec=getattr(self, 'codec', None)))

    def flush_group(self):
        """No manual second STOP; run the lifecycle already armed by the failed START."""
        s, t, p, m = self.service, self.t, self.requests, self.avc
        flow = self.bridge
        for n in range(1, 201):
            row = p.tick()
            assert not row['driver_wait'] and not row['ring_append'] and not row['dequeued']
            if wait_state(t, s.flags, s.waits[1])['state'] == 1:
                break
        assert n == 189 and t.unpack(AVC_ACTIVE, '2B') == (2, 1)
        assert s.resume_to_park(1) == (word(t, DRIVER_FLAG), 1, 1)
        pulse(p, m, 0x80)
        inner = (*s.loops[1][1:3], 0x21)
        assert s.resume_to_park(1) == inner and m.reg(0xc00) == 0x2000
        alarm = self.clock.snapshot()
        assert alarm['armed'] == 1
        pulse(p, m, 0x8080)
        assert not m.armed and not any(m.inputs) and m.reg(0x4ac) == m.bank_off
        # Observer expectation only. Do not write a group size to guest RAM.
        flow.group_size = len(self.probe.units)
        with flow.watch():
            assert s.resume_to_park(1) == inner
            resume_outer(s)
            assert flow.notices == [0x420c0003, 0x420c0001]
            flow.snapshot('after END')
            assert not self.clock.snapshot()['armed'] and self.clock.snapshot()['now'] < alarm['deadline']
            run_writer(flow, self.clock)
            assert not flow.occupied
        self.log.append(('writer_reply', len(flow.spans), word(t, flow.busy)))
        return dict(empty_turns=n, alarm=alarm, pulses=[0x80, 0x8080], notices=flow.notices,
                    continuation=self.resume_movie())

    def resume_movie(self):
        """Follow the actual reply instead of assuming the mode-2 stage-5 post."""
        s, t, m, alarm = self.service, self.t, self.movie, self.clock
        assert wait_state(t, s.flags, s.waits[2])['bits'] == 4
        select_task(t, s.wait, s.tasks[2])
        t.cpu.context_restore(s.contexts[2])
        t.advance(s.wait.restore_wait, alarm.s.delay_park)
        saved = t.cpu.context_save()
        wake = t.unpack(s.tasks[2]+0x60, 'Q')[0]
        t.on_irq_stack(s.wait.unlock, s.wait.lock, thumb=False)
        assert not alarm.dispatch_at(wake)
        select_task(t, s.wait, s.tasks[2])
        t.cpu.context_restore(saved)
        ack = m.finish_stop(alarm.s.delay_resume)
        assert word(t, m.u.binder_table+0x190+0x30) == self.site.relay | 1
        assert self.end_route[0][2:4] == (0x04180101, 3)
        receiver = 0 if self.trial == 'unbound' else self.site.owner_event | 1
        assert self.end_route[1][2:] == (0x15, receiver, 3)
        assert t.unpack(self.base+0x12, 'BB') == (3, 0)

        return self.after_ack(wake, ack, receiver)

    def after_ack(self, wake, ack, receiver):
        s, t, m = self.service, self.t, self.movie
        route = self.end_route[:]
        backlog = word(t, m.u.dispatch_task+0x2c+12)
        assert backlog == 20 and m.dispatch.pending() == 1
        self.owner_chain.append(('at_ack', self.owner_queue()))
        # Compare *before* changing the schedule. In the unbound control
        # only, also check whether the prior dispatcher wake is a stage-5 post.
        calls = self.drain_unbound() if not receiver else []
        stage = t.unpack(self.base+0x12, 'BB')
        assert stage == (3, 0) and m.movie_posts() == [2]
        io = [r for r in m.timeline if r['event'] in ('open', 'write', 'close', 'flush', 'split')]
        assert [r['event'] for r in io] == ['open'] and not m.mux.path.stat().st_size
        assert m.owner_dispatch.pending() == 0x8000
        self.owner_chain.append(('pending', self.owner_queue()))
        owner = m.owner_dispatch
        select_task(t, s.wait, owner.tcb)
        t.cpu.context_restore(owner.context)
        t.advance(s.wait.restore_wait, self.site.owner_load)
        addr = t.cpu.reg_read(R1)+0x58
        assert addr == 0xc1811a80 and not word(t, addr)
        null_pc = 0x1038815a if self.build == 'C1.70' else 0x10387446
        self.until(self.site.owner_load, null_pc)
        assert not t.cpu.reg_read(R0)  # stop BEFORE ldr r4,[r0,#8]
        self.owner_chain.append(('remaining', self.owner_queue()))
        return dict(wake=wake, ack=ack['producer_ack'], route=route, depth=backlog, backlog=calls, owner=self.owner_chain,
                    configs=self.side_configs, stage=stage, posts=m.movie_posts(), io=io,
                    other_owner=[self.site.owner_load, addr, word(t, addr), null_pc, t.cpu.reg_read(LR)])

    def drain_unbound(self):
        s, t, m = self.service, self.t, self.movie
        # The dispatch task was already runnable. Resolve its unrelated
        # backlog in FIFO order before attributing a wake to this STOP.
        self.bind_side_profile()
        d, q, pc = m.dispatch, m.u.dispatch_task+0x2c, m.u.dispatch_call
        depth = word(t, q+12)
        assert depth and d.pending() == 1
        select_task(t, s.wait, d.tcb)
        t.cpu.context_restore(d.context)
        t.advance(s.wait.restore_wait, pc)
        calls = []
        for i in range(depth):
            packet, callback = registers(t.cpu, R0, R1)
            assert word(t, packet) == callback
            calls.append((packet, callback))
            if i+1 < depth:
                self.until(pc, pc+2)
                self.until(pc+2, pc)
        assert d.continue_until_park(pc, thumb=True) == (d.handle, 3, 0x21)
        assert not word(t, q+12) and not d.pending() and not m.higher.pending()
        return calls
