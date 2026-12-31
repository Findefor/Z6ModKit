"""Independent, strict NLC8 framing. No audio, partial recovery or host mux."""
import ctypes
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from check_nikon_cold import require
from check_nikon_route47_samples import PLANE, unpack, components

CAP = 3 << 20


def decoder():
    with TemporaryDirectory() as tmp:
        path = str(Path(tmp)/'decoder.so')
        subprocess.run(['cc', '-shared', '-fPIC', '-std=c99', '-Wall', '-Werror', '-O3',
                        str(Path(__file__).with_suffix('.c')), '-o', path], check=True)
        run = ctypes.CDLL(path).unpack48
        run.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t]
        run.restype = ctypes.c_int

    def decode(data):
        require(isinstance(data, bytes), 'not a byte stream')
        buf = ctypes.create_string_buffer(PLANE)
        require(not run(data, len(data), buf, PLANE), 'invalid or trailing NEF data')
        return buf.raw

    return decode


def signature(packed):
    require(len(packed) == PLANE, 'wrong packed geometry')

    def mul(n):
        return n * 16777619 & 0xffffffff

    def word(i):
        return struct.unpack_from('<I', packed, i)[0]

    h = 2166136261
    for i in [*range(0, 1080, 31), 1079]:
        j = i*2880
        h ^= mul(mul(word(j)) ^ word(j+1440)) ^ word(j+2876)
        if i != 1079:
            h = mul(h)
    return h


def packets(data, *, first_sequence=1):
    """Require the caller’s independent first job; never recover it from the file."""
    require(0 < first_sequence < 2**32, "invalid initial job")
    pos = 0
    seq = first_sequence
    while pos < len(data):
        require(len(data)-pos >= 64, 'partial header')
        head = struct.unpack_from('<16I', data, pos)
        span, y, uv, offset = head[1], *head[8:11]
        require(data[pos:pos+4] == b'NLC8' and head[2] == seq and
                head[4:8] == (1920, 1080, 25, 1), 'foreign or missing frame')
        require(0 < y < CAP and 0 < uv < CAP and offset == (64+y+63)//64*64 and
                span == (offset+uv+4095)//4096*4096 and pos+span <= len(data),
                'ambiguous cap, bad geometry or truncated packet')
        require(not any(data[pos+64+y:pos+offset]) and not any(data[pos+offset+uv:pos+span]),
                'unexpected payload in padding')
        yield head, (data[pos+64:pos+64+y], data[pos+offset:pos+offset+uv])
        pos += span
        seq += 1
    require(pos and pos == len(data), 'empty file or incomplete last packet')


def digest(data):
    return sha256(data).hexdigest()


def decode_pair(packet, expected, decode):
    head, streams = packet
    raw = [decode(s) for s in streams]
    require(tuple(map(signature, raw)) == head[14:16], 'NLC8 signature')
    require(list(map(digest, raw)) == list(expected), 'full plane mismatch')
    return b''.join(raw)


def planar(data):
    return b''.join(p.astype('<u2', copy=False).tobytes() for p in components(unpack(data)))


def check_stream(data, references, decode):
    """Return a planar digest only after full, externally expected planes.

    References are ordered packed SHA-256 pairs; this alone says nothing
    about a file's provenance or the clock of the source.
    """
    parsed = list(packets(data))
    require(len(parsed) == len(references), 'lost entire packet')
    output = sha256()
    for packet, hashes in zip(parsed, references):
        output.update(planar(decode_pair(packet, hashes, decode)))
    return output.hexdigest()


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('clip', type=Path)
    parser.add_argument('references', type=Path, help='ordered JSON array of packed [Y, UV] SHA-256 pairs')
    args = parser.parse_args()
    print(check_stream(args.clip.read_bytes(), json.loads(args.references.read_text()), decoder()))
