"""Public counterexamples to joining a signal, wake and callback by proximity alone."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1]/'scripts'), *sys.path]):
    import check_nikon_display_dispatch as d
    import nikon_display_events as n


def event(name, line, **kw):
    fields = dict.fromkeys(n.FIELDS, 0)
    fields.update(task=1, flag=0xc1000020, handle=0x1000002, flag_id=0x1000002, pc=n.SITES[name][0])
    fields.update(kw)
    return d.Event(name, line, 0, 1, **fields)


def turn(word):
    app = 0xc181d9e4
    signal = 0xc181c584
    return [
        event('wait', 0, r0=signal, r1=0xffbbffff),
        event('wake', 1, r0=word, r5=0xffbbffff),
        event('clear', 2, r0=signal, r1=word),
        event('reset', 3, r4=0xc1000020, r6=0xffffffff ^ word, bits=word),
        event('worker', 4, r0=word),
        event('event9', 5, r0=app, r1=9),
        event('after9', 6),
        event('test', 7, r4=word),
        event('event6', 8, r4=word, r0=app, r1=6, mode=1, vector=0x10545201),
        event('vector', 9, r0=6, r3=0x10545201, r14=0x1053ffdb),
        event('after6', 10),
    ]


class DisplayDispatch(unittest.TestCase):
    def test_separate_arm_and_thumb(self):
        thumb, helper = n.probes()
        arm = n.arm_calls()
        for points, translator in ((n.ARM, arm), (n.THUMB, thumb)):
            for pair in points.values():
                for pc in pair:
                    self.assertIn(f'case {pc:#x}:'.encode(), translator)
        for forbidden in (b'qemu_clock', b'cpu_memory_rw_debug', b'env->regs', b'qemu_system'):
            self.assertNotIn(forbidden, helper)
        self.assertIn(b'0x20000000u', arm)
        self.assertIn(b'0x20000000u', thumb)

    def test_order_and_build(self):
        line = 'EV37 1054004a '+'0 '*(len(n.FIELDS)-1)
        self.assertEqual(d.stamp(d.parse(['TP 10 stop', line, 'TP 13 stop'], 0)[0]), [10, 13])
        for trace, i in (([line], 1), ([line+'b'], 0), (['TP 2 stop', line, 'TP 1 stop'], 0)):
            with self.assertRaises(ValueError):
                d.parse(trace, i)

    def test_missing_wake_or_unrelated_dispatch(self):
        full = turn(0x2080)
        self.assertEqual(d.wake_turn(full, 0), 0x2080)
        self.assertEqual(d.wake_turn(turn(0x80)[:8]+[full[-1]], 0), 0x80)
        for alt in (full[:1]+full[2:], turn(0x80), full[:8]+full[8:9]+full[8:],
                    full[:3]+[full[3]._replace(r4=0xc1000040)]+full[4:],
                    full[:9]+[full[9]._replace(r14=0x1053ff95)]+full[10:],
                    full[:9]+[full[9]._replace(r3=0x105452dd)]+full[10:]):
            with self.assertRaises(ValueError):
                d.wake_turn(alt, 0)

    def test_one_signal_cannot_explain_two_sets(self):
        req = event('signal', 2, r0=0xc181c584, r1=0x2000)
        commit = event('set', 3, r0=0x2080, r4=req.flag, r5=req.handle, r6=0x2000, bits=0x80)
        self.assertEqual(d.posted([req, commit], 0), [commit])
        for alt in ([req], [req, commit, commit], [req._replace(r0=req.r0+8), commit],
                    [req, commit._replace(r0=0x2000)], [req, commit._replace(task=2)]):
            with self.assertRaises(ValueError):
                d.posted(alt, 0)

    def test_waiter_is_not_an_enqueued_message(self):
        common = dict(mailbox=0x1000009, box=0xc2800120, pkt=0xc3110040, queue=0xc209fa58, code=0x2d)
        put = event('send', 1, r0=common['queue'], r1=common['pkt'], **common)
        push = event('enqueue', 2, r4=put.box, head=2, **common)
        direct = event('handoff', 3, r0=2, r4=put.box, r5=put.pkt, **common)
        sent = event('sent', 4, r4=put.box, **common)
        rx = event('receive', 5, r0=put.pkt, task=2, **common)
        prefix = [put, push, direct, sent]
        self.assertTrue(d.mailbox(prefix+[rx], 0, False)['direct'])
        for bad in (direct._replace(task=2), direct._replace(r4=put.box+36)):
            with self.assertRaises(ValueError):
                d.mailbox([put, push, bad, sent, rx], 0, False)
        for bad in (rx._replace(pkt=0xc3110050), rx._replace(task=3), rx._replace(code=0x2c)):
            with self.assertRaises(ValueError):
                d.mailbox(prefix+[bad], 0, False)
        with self.assertRaises(ValueError):
            d.mailbox([put, push, sent, rx], 0, False)

    def test_check_publisher_against_controller_and_wait_object(self):
        tx = [event('receive', 0), event('down_done', 1), event('status', 2, r0=4, r1=5),
              event('notify', 3, r0=4, r1=5), event('post', 4), event('signal', 5, r1=d.BIT),
              event('set', 6, r6=d.BIT)]
        rx = [event(name, j, task=2) for j, name in enumerate(
              ('wait', 'wake', 'event9', 'take', 'start', 'started', 'exit'), 7)]
        valid = [e._replace(signal=n.RAM['signal'][0]-4) for e in tx+rx]
        d.ownership(valid, 0)
        def move(e):
            return e._replace(signal=e.signal+8, handle=e.handle+1,
                              flag_id=e.flag_id+1, flag=e.flag+32)
        for bad in (valid[:2]+[e._replace(task=3) for e in valid[2:7]]+valid[7:],
                    valid[:7]+list(map(move, valid[7:])),
                    [e._replace(task=3) if e.name in ('start', 'started') else e for e in valid],
                    [e._replace(flag_id=e.handle+1) if e.name == 'post' else e for e in valid]):
            with self.assertRaises(ValueError):
                d.ownership(bad, 0)

    def test_delivery_is_a_snapshot_before_clear(self):
        full = turn(0x2000)
        wake = full[1]._replace(bits=0x2004)
        park = event('park', 0, r1=wake.task, r4=wake.flag)
        got = event('deliver', 0, task=2, r0=wake.task, r1=0x2000, bits=0x2000, r4=wake.flag)
        self.assertEqual(d.delivery([full[0], park, got, wake], wake), 'delivered')
        for wrong in (got._replace(r1=0x2004), got._replace(r0=3), got._replace(r4=0)):
            with self.assertRaises(ValueError):
                d.delivery([full[0], park, wrong, wake], wake)
        extra = event('reset', 5, r6=0xffffbfff)
        self.assertEqual(d.wake_turn(full[:5]+[extra]+full[5:], 0), 0x2000)

    def test_defer_reads_last_store_not_setter_attempt(self):
        call = event('setter', 1, r0=0, r14=0x1054183f)
        write = event('write', 2, r0=0xc181dab8, r4=0, caller=call.r14, d7=1)
        ignored = event('setter', 3, r0=1)
        read = event('defer', 4, r14=0x10543c45)
        self.assertEqual(d.history([call, write, ignored, read], 0, read)['source'], '0x1054183f')
        for wrong in (write._replace(r0=0), write._replace(r4=1), write._replace(caller=5)):
            with self.assertRaises(ValueError):
                d.history([call, wrong, ignored, read], 0, read)
        with self.assertRaises(ValueError):
            d.history([call, write, ignored._replace(d7=1), read], 0, read)

    def test_controller_cannot_disconnect_on_a_veto(self):
        read = event('row_read', 1, r0=0xc1819614, row=0xc1819614, r1=4, method=0x10246f0f,
                     live=1, channel=6)
        tail = [event('guard', 2, r0=1, live=1), event('disconnect', 3, r1=0x1042fce3),
                event('action', 4, r0=0x1042fcf5), event('down', 5, live=1, r0=0x3300),
                event('down_done', 6)]
        ctrl = event('controller', 0)
        self.assertEqual(d.disconnect([ctrl, read]+tail, 0, 0)['retries'], 0)
        for wrong in (read._replace(r2=6, index108=6), read._replace(r1=3),
                      read._replace(method=read.method+4), read._replace(task=3)):
            with self.assertRaises(ValueError):
                d.disconnect([ctrl, wrong]+tail, 0, 0)
        with self.assertRaises(ValueError):
            d.disconnect([ctrl, read]+tail[:-1]+[tail[-1]._replace(live=1)], 0, 0)

    def test_coalescing_follows_actual_or_until_wake(self):
        post = event('set', 1, r4=0xc1000020, r6=0x2000, r0=0x2000)
        add = event('set', 2, r4=post.flag, r6=0x80, bits=post.r0, r0=0x2080)
        again = add._replace(line=3, bits=add.r0)
        wake = event('wake', 4, bits=0x2080, r0=0x2080)
        self.assertEqual(d.coalescing([post, add, again, wake], post, [wake]), [0x2000, 0x2080])
        for bad in (add._replace(bits=0), add._replace(r0=0x80), add._replace(name='reset'),
                    add._replace(flag=0xc1000040)):
            with self.assertRaises(ValueError):
                d.coalescing([post, bad, again, wake], post, [wake])

    def test_lower_bound_excludes_nested_and_unresolved_time(self):
        a = event('svc', 2, extra=0x80300500, r0=0x1000157, r1=1, caller=0x1035c4c1)
        b = event('resume', 3)._replace(lo=6, hi=12)
        begin, end = event('set', 1), event('wake', 7)
        unresolved = (a._replace(line=4, lo=6, hi=12), b._replace(line=5))
        self.assertEqual(d.service_time([(a, b), unresolved], begin, end)['min_ns'], 5)
        with self.assertRaises(ValueError):
            d.service_time([(a, b), (a, b)], begin, end)
