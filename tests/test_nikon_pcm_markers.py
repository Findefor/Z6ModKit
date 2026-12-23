"""Public timing and byte controls for the synthetic RX source."""
from hashlib import sha256
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import check_nikon_pcm_markers as pcm


class Clock(unittest.TestCase):
    def setUp(self):
        self.trace, self.source = [], bytearray()
        for i in range(3):
            start = i * 500500000
            end = start+500500000
            first = i*24024
            self.trace.append(f'RX arm {first} 96096 {start} {start} {end} ab 1 {2+i%2}')
            self.trace.append(f'TP {start+20834} raw {i+1}')
            data = b''.join(struct.pack('<HH', k & 0x3fff, (k >> 14) | ((k == first+1) << 14))
                            for k in range(first, first+24024))
            self.source.extend(data)
            self.trace.append(f'RX done {first} {end} ab 0 {sha256(data).hexdigest()}')

    def test_exact_bytes_and_block_order(self):
        blocks, events = pcm.ledger(self.trace)
        chosen, pulses = pcm.match(self.source, blocks, events)
        self.assertEqual(pulses, {1: 1, 2: 24025, 3: 48049})
        self.assertEqual(chosen, blocks)
        failures = pcm.negatives(self.source, blocks, events)
        self.assertEqual(set(failures), {'shift_one', 'repeat', 'swap'})
        for j in (0, 3, 7, 96097, len(self.source)-1):
            corrupt = self.source.copy()
            corrupt[j] ^= 0x40
            with self.assertRaises(ValueError):
                pcm.match(corrupt, blocks, events)

    def test_order_clock_and_hash_gates(self):
        for bad in [self.trace[1:], self.trace[:2]+self.trace[3:],
                    self.trace[:3]+self.trace, self.trace[::-1]]:
            with self.assertRaises(ValueError):
                pcm.match(self.source, *pcm.ledger(bad))
        for i, a, b in [(1, '20834', '20833'), (2, 'ab', 'ff'), (2, 'ab 0', 'ab 1'),
                        (2, '500500000', '500499999'), (3, '24024', '24025')]:
            bad = self.trace.copy()
            bad[i] = bad[i].replace(a, b)
            with self.assertRaises(ValueError):
                pcm.ledger(bad)

    def test_edit_moves_video_not_source(self):
        blocks, _ = pcm.ledger(self.trace)
        frames = [dict(sample=i+1, source_fe=i+1, raw_ns=t)
                  for i, t in enumerate((0, 33366667, 66733334))]
        events = {f['source_fe']: f['raw_ns'] for f in frames}
        pulses = {1: 0, 2: 1601, 3: 3203}
        result = pcm.positions(frames, events, blocks, pulses)
        self.assertEqual(result['coded']['within_one'], 3)
        self.assertEqual(result['coded']['aligned'], 'PASS')
        self.assertEqual(result['edited']['aligned'], 'FAIL')
        self.assertEqual(result['edited']['within_one'], 0)
        self.assertEqual(result['edited']['common'], 2)
        self.assertNotIn('edited_difference', result['rows'][0])
        self.assertEqual(result['rows'][1]['edited_difference'], '1601')
        with self.assertRaises(ValueError):
            pcm.positions(frames, events, blocks, {**pulses, 2: 1602})

    def test_partial_head_same_destination_reuse_and_padding(self):
        blocks, events = pcm.ledger(self.trace)
        old = blocks[0]
        # Three fresh complete/partial DMA blocks following an old write,
        # then a new arm on the old address, with no completion.
        for i in (3, 4):
            first = i*24024
            block = pcm.Block(first, 24024, i*500500000, (i+1)*500500000,
                              'other' if i == 3 else 'ab')
            if i == 3:
                data = b''.join(struct.pack('<HH', k & 0x3fff, k >> 14)
                                for k in range(first, first+24024))
                block.done = block.end
                block.digest = sha256(data).hexdigest()
            blocks.append(block)
        blocks[1].address = blocks[2].address = 'other'
        payload = self.source[(24024+42)*4:] + data + self.source[:12] + bytes(156)
        chosen, pulses, info = pcm.source_window(payload, blocks, events, first_index=24024+42)
        self.assertEqual(chosen, blocks[1:4])
        self.assertEqual(pulses, {3: 24024-42+1})
        self.assertEqual((info['fresh'], info['stale'], info['zeros']), (3*24024-42, 3, 39))
        for j in (0, 60, len(payload)-166, len(payload)-1):
            corrupt = payload.copy()
            corrupt[j] ^= 0x40
            with self.assertRaises(ValueError):
                pcm.source_window(corrupt, blocks, events, first_index=24024+42)
        with self.assertRaisesRegex(ValueError, 'different first RX frame'):
            pcm.source_window(payload[4:]+bytes(4), blocks, events, first_index=24024+42)
        old.address = 'different'
        with self.assertRaises(ValueError):
            pcm.source_window(payload, blocks, events, first_index=24024+42)
