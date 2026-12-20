import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_w1_next as next_w1
import check_nikon_w1_route as route


BUILD = 'C1.70'
HEADER, _, (OLD, NEW) = next_w1.TARGETS[BUILD]
SITES = dict(zip(next_w1.KINDS, next_w1.PCS[BUILD]))
STACK = 0xC1000100
NODE_A, NODE_B = 0xC2000010, 0xC2000020


def pb(kind, address=0, node=0, value=0, *, stack=STACK, cpu=0, header=HEADER, lr=0x102CE429):
    registers = SITES[kind], header, address, node, value, stack, lr
    return f'PB {cpu} {kind} ' + ' '.join(f'{r:08x}' for r in registers)


def push(address, node, count, kind='tail', cpu=0):
    return [pb('in-' + kind, address, stack=STACK+0x10, cpu=cpu),
            pb(kind, address, node, count, cpu=cpu)]


def pop(address, node, count, cpu=0):
    return [pb('drop', node=node, value=count, stack=STACK-0x10, cpu=cpu),
            pb('pop', address, node, cpu=cpu)]


def ru(pc, *, stack=STACK+0x10, address=OLD):
    registers = [HEADER, 0, 0, 0, HEADER-0x70, address, 0, 0, 0, 0, 0, 0, 0, stack, 0]
    return f'RU {pc:08x} ' + ' '.join(f'{r:08x}' for r in registers)


def visits(lines):
    return next_w1.reconstruct(next_w1.events(lines, BUILD), HEADER)


class NextW1Test(unittest.TestCase):
    def test_fifo_and_node_reuse_with_distinct_insertion(self):
        lines = push(OLD, NODE_A, 1) + push(NEW, NODE_B, 2) + pop(OLD, NODE_A, 1)
        lines += push(OLD, NODE_A, 2) + pop(NEW, NODE_B, 1) + pop(OLD, NODE_A, 0)
        history = visits(lines)
        self.assertEqual([visit[-1].descriptor for visit in history], [OLD, NEW, OLD])
        self.assertEqual([visit[1].index for visit in history], [1, 3, 7])
        self.assertEqual(history[1][3], (NEW, OLD))

    def test_head_insert_changes_real_queue_order(self):
        lines = push(OLD, NODE_A, 1) + push(NEW, NODE_B, 2, kind='head')
        lines += pop(NEW, NODE_B, 1) + pop(OLD, NODE_A, 0)
        self.assertEqual([visit[-1].descriptor for visit in visits(lines)], [NEW, OLD])

    def test_wrong_order_node_count_or_cpu_rejected(self):
        start = push(OLD, NODE_A, 1) + push(NEW, NODE_B, 2)
        cases = {
            'wrong order': start + pop(NEW, NODE_B, 1),
            'wrong object': start + pop(NEW, NODE_A, 1),
            'wrong count': start + pop(OLD, NODE_A, 0),
            'duplicate node': start + push(OLD, NODE_A, 3) + pop(OLD, NODE_A, 2),
            'wrong CPU': start + pop(OLD, NODE_A, 1)[:1] + pop(OLD, NODE_A, 1, cpu=1)[1:],
        }
        for case, lines in cases.items():
            with self.subTest(case=case), self.assertRaises(ValueError):
                visits(lines)

    def test_missing_and_interrupted_checkpoints(self):
        complete = push(OLD, NODE_A, 1) + pop(OLD, NODE_A, 0)
        for lines in (complete[:2], complete[:3], complete[1:], complete[:2]+complete[3:],
                      complete+['PB error register'], complete+['PB 0 tail'],
                      complete+push(NEW, NODE_B, 1)[:1]):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                visits(lines)

    def test_exact_native_call_cannot_borrow_equal_address(self):
        queued, returned = route.SITES[BUILD][-2:]
        start = push(OLD, NODE_A, 1) + [ru(queued)] + pop(OLD, NODE_A, 0) + [ru(returned)]
        start += push(OLD, NODE_B, 1)
        selected = dict(pop_index=len(start), turn=48, descriptor=OLD, pool_route=('pool+70', HEADER-0x70))
        normal = start + [ru(queued)] + pop(OLD, NODE_B, 0, cpu=1) + [ru(returned)]
        self.assertEqual(next_w1.selected(normal, visits(normal), BUILD, selected)['node'], NODE_B)
        wrong_stack = start + [ru(queued, stack=STACK+0x30)] + pop(OLD, NODE_B, 0) + [ru(returned, stack=STACK+0x30)]
        for lines in (wrong_stack, normal[:-1], start+[ru(queued), ru(returned)]):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                next_w1.selected(lines, visits(lines), BUILD, selected)

    def test_upstream_requires_source_rotation_and_same_companion(self):
        source, companion = HEADER-0x60, HEADER-0x20
        rotate_lr, companion_lr, ready_lr, frame_lr = next_w1.CALLERS[BUILD]
        ready_node = 0xC2000030
        ready_stack = STACK+0x18
        source_tail = [
            pb('in-tail', OLD, stack=STACK+0x10, header=source),
            pb('tail', OLD, NODE_A, 1, header=source),
        ]
        lines = source_tail + [
            pb('drop', node=NODE_A, header=source, stack=STACK-0x10),
            pb('pop', OLD, NODE_A, header=source),
            pb('in-tail', OLD, header=source, stack=STACK+0x10, lr=rotate_lr),
            pb('tail', OLD, NODE_B, 1, header=source),
            pb('in-tail', OLD, header=companion, stack=STACK+0x10, lr=companion_lr),
            pb('tail', OLD, NODE_A, 1, header=companion),
            pb('in-tail', OLD, stack=ready_stack+0x10, lr=ready_lr),
            pb('tail', OLD, ready_node, 1, stack=ready_stack),
            pb('drop', node=NODE_A, header=companion, stack=ready_stack-0x10),
            pb('pop', OLD, NODE_A, header=companion, stack=ready_stack),
            pb('framea8', OLD, value=0xC2300010, header=0, stack=ready_stack+0x28, lr=frame_lr),
        ] + pop(OLD, ready_node, 0, cpu=1)
        history = visits(lines)[0]
        take = dict(descriptor=OLD, insert=history.insert._asdict(), pop=history.pop._asdict())
        rows = list(next_w1.events(lines, BUILD))
        traced = next_w1.upstream(rows, HEADER, BUILD, take)
        self.assertEqual(traced['source_insert']['node'], NODE_A)
        self.assertEqual(traced['source_rotate']['node'], NODE_B)

        def upstream_with(interleaving):
            altered = lines[:8] + interleaving + lines[8:]
            altered_rows = list(next_w1.events(altered, BUILD))
            visit = visits(altered)[0]
            altered_take = dict(descriptor=OLD, insert=visit.insert._asdict(),
                                pop=visit.pop._asdict())
            return altered_rows, altered_take

        def on_cpu1(*indices):
            interleaving = []
            for index in indices:
                fields = lines[index].split()
                fields[1] = '1'
                fields[-2] = f'{int(fields[-2], 16)+0x2000:08x}'
                interleaving.append(' '.join(fields))
            return interleaving

        reused_rows, reused_take = upstream_with(on_cpu1(10, 11, 6, 7))
        self.assertEqual([(visit.insert.index, visit.pop.index)
                          for visit in next_w1.reconstruct(reused_rows, companion)], [(7, 9), (11, 15)])
        with self.assertRaisesRegex(ValueError, 'companion.*generation'):
            next_w1.upstream(reused_rows, HEADER, BUILD, reused_take)
        # A foreign CPU can prepend and remove a different node without
        # ending the selected node's membership, even as the count changes.
        other_node, other_stack = 0xC2000040, STACK+0x2000
        unrelated = [
            pb('in-head', NEW, cpu=1, header=companion, stack=other_stack+0x10),
            pb('head', NEW, other_node, 2, cpu=1, header=companion, stack=other_stack),
            pb('drop', node=other_node, value=1, cpu=1, header=companion, stack=other_stack-0x10),
            pb('pop', NEW, other_node, cpu=1, header=companion, stack=other_stack),
        ]
        other_rows, other_take = upstream_with(unrelated)
        traced = next_w1.upstream(other_rows, HEADER, BUILD, other_take)
        self.assertEqual((traced['companion_tail']['index'], traced['companion_pop']['index']), (7, 15))
        for index, value, message in (
            (9, 1, 'insertion count'),
            (10, 0, 'removal count'),
            (14, 1, 'removal count'),
        ):
            invalid = [row._replace(value=value) if row.index == index else row for row in other_rows]
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, message):
                next_w1.upstream(invalid, HEADER, BUILD, other_take)
        with self.assertRaisesRegex(ValueError, 'interrupted pool history'):
            next_w1.upstream([row for row in other_rows if row.index != 11],
                             HEADER, BUILD, other_take)

        for index in (0, 3, 6, 11, 12):
            with self.subTest(index=index), self.assertRaises(ValueError):
                next_w1.upstream(rows[:index]+rows[index+1:], HEADER, BUILD, take)
        substitutions = {
            'zero frame': {12: dict(value=0)},
            'reused source node': {5: dict(node=NODE_A), 7: dict(node=NODE_B),
                                   10: dict(node=NODE_B), 11: dict(node=NODE_B)},
            'invalid rotated count': {5: dict(value=0xffffffff)},
            'unrelated frame stack': {12: dict(stack=0xDEAD6100)},
            'ready node reused by rotation': {5: dict(node=ready_node)},
            'companion node reused by rotation': {5: dict(node=NODE_A)},
            'null rotation node': {5: dict(node=0)},
            'unrelated ready activation': {
                index: dict(stack=rows[index].stack+0x100) for index in range(8, 13)
            },
        }
        for label, changes in substitutions.items():
            invalid = [row._replace(**changes.get(i, {})) for i, row in enumerate(rows)]
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, 'source rotation or frame'):
                next_w1.upstream(invalid, HEADER, BUILD, take)
