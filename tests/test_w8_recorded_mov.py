"""Public synthetic tests: no camera file, FFmpeg or fixture media needed."""

from hashlib import sha256
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import w8_recorded_mov as mov


def pack(fmt, *args):
    return struct.pack('>' + fmt, *args)


def atom(kind, content):
    return pack('I4s', len(content)+8, kind) + content


def table(kind, fmt, rows):
    return atom(kind, pack('II', 0, len(rows)) + b''.join(pack(fmt, *r) for r in rows))


def ue(value):
    binary = f'{value+1:b}'
    return '0'*(len(binary)-1) + binary


def bit_bytes(bits):
    bits += '0'*(-len(bits) % 8)
    return int(bits, 2).to_bytes(len(bits)//8, 'big')


def picture(idr, *, mb_count=120*68, mb_type=25, color=(31, 83, 171)):
    bits = ue(0) + ue(7 if idr else 5) + ue(0) + ('0000' if idr else '0001')
    bits += ('1' if idr else '') + ('00000000' if idr else '00000010')
    bits += '00' + ue(0) + ue(1)
    if idr:
        align = lambda value: value + '0'*(-len(value) % 8)
        block = bytes([color[0]])*256 + bytes([color[1]])*64 + bytes([color[2]])*64
        unit = bit_bytes(align(ue(mb_type))) + block
        content = bit_bytes(align(bits + ue(mb_type))) + block + unit*(mb_count-1) + b'\x80'
    else:
        content = bit_bytes(bits + ue(mb_count) + '1')
    # The synthetic payloads contain no byte sequence requiring an EPB.
    assert b'\0\0\3' not in content
    return bytes([0x65 if idr else 0x01]) + content


def unit(slice_nal):
    return b'\0\0\0\2\x09\xf0' + pack('I', len(slice_nal)) + slice_nal


def miniature(*, first=None, last=None, sync=((1,),), composition=((0, 3), (1, 0)),
              timing=((2, 1),), mdat_tail=b'', chunk_delta=0, edit=(2, 1, 1, 0)):
    first = picture(True) if first is None else first
    last = picture(False) if last is None else last
    ftyp = atom(b'ftyp', b'qt  ')
    packets = [unit(first), unit(last)]
    mdat = atom(b'mdat', b''.join(packets) + mdat_tail)
    visual_entry = bytearray(78)
    struct.pack_into('>HH', visual_entry, 24, 1920, 1080)
    avc1 = atom(b'avc1', bytes(visual_entry) + atom(b'avcC', mov.AVCC))
    tables = [
        atom(b'stsd', pack('II', 0, 1)+avc1),
        table(b'stsc', 'III', [(1, 2, 1)]),
        table(b'stco', 'I', [(len(ftyp)+8+chunk_delta,)]),
        atom(b'stsz', pack('IIIII', 0, 0, 2, len(packets[0]), len(packets[1]))),
        table(b'stts', 'II', timing), table(b'ctts', 'II', composition),
        table(b'stss', 'I', sync),
    ]
    mdhd = atom(b'mdhd', bytes(12)+pack('II', 25, 2))
    minf = atom(b'minf', atom(b'stbl', b''.join(tables)))
    mdia = atom(b'mdia', mdhd + atom(b'hdlr', bytes(8)+b'vide') + minf)
    edts = atom(b'edts', table(b'elst', 'Iihh', [edit]))
    mvhd = atom(b'mvhd', bytes(12)+pack('II', 25, 2))
    return ftyp + mdat + atom(b'moov', mvhd + atom(b'trak', edts+mdia))


class RecordedMovTests(unittest.TestCase):
    def test_edit_list_excludes_idr_presentation_but_not_its_pixels(self):
        track = mov.inspect_structure(miniature())['video']
        first, last = track['samples']
        self.assertEqual(track['sync'], [1])
        self.assertEqual((track['sample_count'], track['presented_count'], track['edited_out_indices']),
                         (2, 1, [1]))
        self.assertEqual((first['kind'], last['kind'], last['reference_idr']), ('I_PCM', 'P_SKIP', 1))
        self.assertEqual(last['skipped_macroblocks'], 8160)
        expected = bytes([31])*(1920*1080) + bytes([83])*(960*540) + bytes([171])*(960*540)
        self.assertEqual(first['sha256'], last['sha256'])
        self.assertEqual(last['sha256'], sha256(expected).hexdigest())
        nv12 = bytes([83, 171]) * (960*540)
        self.assertEqual(last['nv12_chroma_sha256'], sha256(nv12).hexdigest())
        self.assertEqual([x['mean'] for x in last['planes'].values()], [31, 83, 171])
        self.assertEqual(track['ctts_counted'], 1)  # zero-count offset does not reorder anything

    def test_fresh_second_picture_distinct_from_repeat(self):
        track = mov.inspect_structure(miniature(last=picture(True, color=(32, 172, 81)),
                                                sync=((1,), (2,))))['video']
        first, last = track['samples']
        self.assertNotEqual(first['sha256'], last['sha256'])
        self.assertEqual(last['reference_idr'], 2)

    def test_reject_container_structure_and_slice_mutations(self):
        for params in (dict(sync=((2,),)), dict(composition=((2, 3),)),
                       dict(composition=((3, 0),)), dict(timing=((1, 2),)),
                       dict(chunk_delta=1), dict(mdat_tail=b'\0'), dict(edit=(2, 1, 2, 0)),
                       dict(last=picture(False, mb_count=8159)),
                       dict(first=picture(True, mb_type=24)),
                       dict(last=picture(False)[:-1])):
            with self.subTest(params=list(params)), self.assertRaises((AssertionError, struct.error)):
                mov.inspect_structure(miniature(**params))
        with self.assertRaises(AssertionError):
            list(mov._nal_parts(pack('I', 20) + b'\x09\xf0'))
