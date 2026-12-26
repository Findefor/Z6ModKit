"""Two coded I_PCM groups need not be two visible sources."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_nikon_decision_file as gate
from test_w8_recorded_mov import atom, bit_bytes, mov, pack, picture, table, ue, unit


def two_groups(length):
    """Build a video-only parser fixture, not a substitute for guest or PCM validation."""
    nals = []
    for color in [(31, 83, 171), (32, 172, 81)]:
        nals.append(picture(True, color=color))
        for i in range(1, 15):
            bits = ue(0) + ue(5) + ue(0) + '0001' + f'{i*2:08b}' + '00'
            nals.append(b'\x01' + bit_bytes(bits + ue(0) + ue(1) + ue(8160) + '1'))
    packets = [unit(nal) for nal in nals]
    ftyp = atom(b'ftyp', b'qt  ')
    visual = bytearray(78)
    struct.pack_into('>HH', visual, 24, 1920, 1080)
    avc = atom(b'avc1', bytes(visual) + atom(b'avcC', mov.AVCC))
    tables = [
        atom(b'stsd', pack('II', 0, 1) + avc),
        table(b'stsc', 'III', [(1, 30, 1)]),
        table(b'stco', 'I', [(len(ftyp)+8,)]),
        atom(b'stsz', pack('III', 0, 0, 30) + b''.join(pack('I', len(p)) for p in packets)),
        table(b'stts', 'II', [(30, 1001)]), table(b'ctts', 'II', [(30, 0)]),
        table(b'stss', 'I', [(1,), (16,)]),
    ]
    header = bytes(12)+pack('II', 30000, 30030)
    mdia = atom(b'mdia', atom(b'mdhd', header) + atom(b'hdlr', bytes(8)+b'vide')
                + atom(b'minf', atom(b'stbl', b''.join(tables))))
    edits = atom(b'edts', table(b'elst', 'Iihh', [(length*1001, 1001, 1, 0)]))
    data = ftyp + atom(b'mdat', b''.join(packets)) + atom(
        b'moov', atom(b'mvhd', header) + atom(b'trak', edits+mdia))
    samples = mov.inspect_structure(data)['video']['samples']
    reads, sources = {}, []
    for i, raw in [(0, 228), (15, 251)]:
        s = samples[i]
        reads[i] = dict(generation=raw, planes=[s['planes']['y']['sha256'], s['nv12_chroma_sha256']])
        sources.append(dict(index=i, raw=raw, raw_ns=i+1, load=i+2, verified=True,
                            digest=s['sha256'], changes={'y': 1920*1080}))
    nals = [(i+2, gate.color.digest(nal)) for i, nal in enumerate(nals)]
    return sources, gate.fidelity.publication(samples, data, reads, nals)


class TestDecisionFile(unittest.TestCase):
    def test_edit_list(self):
        for length, expected, visible in [(14, [14, 0], 'FAIL'), (29, [14, 15], 'PASS')]:
            sources, timeline = two_groups(length)
            result = gate.presentation(sources, timeline)
            self.assertEqual([s['shown'] for s in sources], expected)
            self.assertFalse(sources[0]['idr_presented'])
            self.assertEqual(gate.stream.pair_verdict(sources)[0], 'PASS')
            self.assertEqual(result['visible_pair'], visible)
            self.assertEqual(result['continuity'], 'FAIL')
            with self.assertRaises(ValueError):
                gate.presentation(sources[:1], timeline)
            sources[1]['verified'] = False
            self.assertEqual(gate.verdict(sources)['visible_pair'], 'FAIL')

    def test_marker_wrap(self):
        job = dict(raw=257, stores=[dict(y='1234', time=10, rows=[1130, 565])])
        bus = dict(base='1234', time=20, bytes=[gate.fidelity.STEADY, 0, 0, 0, 0, 0, 0, 164696, 0])
        self.assertEqual(gate.fidelity.source_status(job, bus, 1), 'ambiguous_marker')
