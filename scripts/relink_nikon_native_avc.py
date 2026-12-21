"""Build the synchronous encoder and the optional repeated-header negative control."""
import argparse
import subprocess

import relink_nikon_inputs as inputs

PATCH = '5d2de6589e83062ee6821d9977a7ed978ddab121ca074388a1ee88168910c882'
EXPECTED = 'fdc1ffb3b3324336dd777b536ea13c486b7a767a853ac54699200dea48993597'
REPEAT = 'bae22402e3bcfe433f8beb79e6dd07e23917d18dc2d8629ca4e73b51b5bdb315'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeat-headers', action='store_true', help='reproduce malformed MOV control')
    repeat = parser.parse_args().repeat_headers
    inputs.pinned(inputs.__file__, 'c34b8f863ae045e9fc5a96c033b4560196de8666aa3cff76522903f9d5264745')
    inputs.prepare()
    data = inputs.pinned('/patch/nikon-native-avc.patch', PATCH)
    subprocess.run(['patch', '-p1', '-F0'], cwd=inputs.OUT, input=data, check=True)
    path = inputs.OUT/'hw/arm/expeed6_h264.c'
    src = inputs.pinned(path, 'f12a8d844e6ebda23b3f39aacd8faa6e8848479a2a7bc64b873a872841a1b929')
    if repeat:
        start = src.index(b'        /* The guest removes SPS/PPS')
        end = src.index(b'; i < 3; i++)', start)
        path.write_bytes(src[:start] + b'        for (unsigned i = 0' + src[end:])
        inputs.pinned(path, '29500de795a0b8d5d97e33afb988a075122354b59b1870ca194625fd503cbd70')
    inputs.EXPECTED = REPEAT if repeat else EXPECTED
    inputs.relink()
