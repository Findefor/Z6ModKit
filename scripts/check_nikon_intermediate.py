"""Offline intermediate-layout bounds and callback controls, not a physical decoder."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from analyze_frame_producer import BASE, BUILDS
import avc_w8_mipu
from check_nikon_consumer import Consumers, FORMAT_BIT, SOURCE, chart, packed_row
import check_nikon_mipu
from check_nikon_packing import align, check_geometry, inspect as inspect_ports
from check_y2c_order import HEADERS, PINS
import movie_iip_model

STOCK = (2014, 1130)
REPORTED = (3626, 2038)
ODD_CONTROL = (2027, 1131)
SOURCE_PIN = '663416a2'
SOURCES = {
    'docs/mipu.rst': '72627ced04dfac00b451561ec2c35eaaf613f9a794d2a3b463476c575cd911ef',
    'qemu/expeed6_hdmi.c': 'bf4766591e2b8fb1e218a404cf8dd72e3a8dd98b7115944a9e3a3b63838befa0',
    'qemu/mipu_model.c': PINS[SOURCE_PIN],
    **{f'qemu/{name}': digest for name, digest in HEADERS.items()},
}
DRIVER = r'''
#include "mipu_model.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define IN 0x10000000u
#define Y  0x20000000u
#define C  0x30000000u
#define RAW 0x40000000u

static MipuJob job;
static uint8_t *input, *luma, *chroma;
static size_t read_rows, y_rows, c_rows, raw_rows, raw_bytes;
static int raw_out;

static void check(int ok)
{
    if (!ok) {
        fputs("Unexpected MIPU callback, geometry or payload\n", stderr);
        exit(EXIT_FAILURE);
    }
}

static void read_row(void *opaque, uint64_t address, void *dest, size_t count)
{
    size_t offset = read_rows * job.in_pitch;
    check(read_rows++ < job.h && address == IN + offset);
    check(count == (raw_out ? raw_bytes : job.in_pitch));
    memcpy(dest, input + offset, count);
}

static void write_row(void *opaque, uint64_t address, const void *src, size_t count)
{
    if (raw_out) {
        check(raw_rows < job.h && address == RAW + raw_rows * job.rawout_pitch);
        check(count == raw_bytes && !memcmp(src, input + raw_rows * job.in_pitch, count));
        raw_rows++;
        return;
    }
    check(count == (job.w & ~1u));
    if (address >= C) {
        check(c_rows < job.h / 2 && address == C + c_rows * job.out_pitch);
        memcpy(chroma + c_rows++ * count, src, count);
    } else {
        check(y_rows < (job.h & ~1u) && address == Y + y_rows * job.out_pitch);
        memcpy(luma + y_rows++ * count, src, count);
    }
}

int main(int argc, char **argv)
{
    check(argc == 6);
    job.frame_w = job.w = (unsigned)atoi(argv[1]);
    job.frame_h = job.h = (unsigned)atoi(argv[2]);
    job.in_bits = atoi(argv[3]);
    job.in_pitch = (unsigned)atoi(argv[4]);
    job.out_pitch = (unsigned)atoi(argv[5]);
    job.in_addr = IN;
    job.y_addr = Y;
    job.c_addr = C;
    job.rawout_addr = RAW;
    job.rawout_pitch = job.in_pitch + 16;
    raw_bytes = (job.w * job.in_bits + 7) / 8;
    const size_t input_size = (size_t)job.in_pitch * job.h;
    const size_t y_size = (size_t)(job.w & ~1u) * (job.h & ~1u);
    input = malloc(input_size);
    luma = malloc(y_size);
    chroma = malloc(y_size / 2);
    check(input && luma && chroma);
    check(fread(input, 1, input_size, stdin) == input_size && getchar() == EOF);
    // Synthetic color path: unity gain, identity matrix and monotone tone tables.
    for (int c = 0; c < 4; c++) job.rggb_gain[c] = 256;
    for (int c = 0; c < 3; c++) {
        job.matrix[4 * c] = 1024;
        job.ycc[4 * c] = 1.0f;
        for (int i = 0; i < MIPU_TONE_N; i++) job.tone[c][i] = i * 120;
    }
    job.y2x_gain_weight[0] = 256;
    for (int i = 0; i < MIPU_Y2X_GAIN_N; i++) {
        job.y2y_gain[0][i] = job.y2c_gain[0][i] = 4096;
    }
    const MipuMem mem = { NULL, read_row, write_row };
    check(mipu_model_develop(&job, mem) == 0);
    check(read_rows == (job.h & ~1u) && y_rows == read_rows && c_rows == job.h / 2);
    raw_out = 1;
    read_rows = 0;
    check(mipu_model_raw_out(&job, mem) == (long)(raw_bytes * job.h));
    check(read_rows == job.h && raw_rows == job.h);
    check(fwrite(luma, 1, y_size, stdout) == y_size);
    check(fwrite(chroma, 1, y_size / 2, stdout) == y_size / 2);
    free(input);
    free(luma);
    free(chroma);
    return 0;
}
'''


def footprints(width):
    """Minimum occupied bytes in one row, excluding terminal stride padding."""
    result = {
        'byte': width,
        'packed10': (10 * width + 7) // 8,
        'packed12': (12 * width + 7) // 8,
        'paired12_full_group': 3 * ((width + 1) // 2),
        'split12_tight': width + (width + 1) // 2,
        'split12_aligned_start': align(width, 16) + (width + 1) // 2,
        'word16': 2 * width,
    }
    if width % 2 == 0:
        component = (12 * (width // 2) + 7) // 8
        result['Cb_Cr_separate_tight_row_segments'] = 2 * component
        result['Cb_Cr_separate_aligned_row_segments'] = align(component, 16) + component
    return result


def build_probe(upstream, scratch):
    for name, expected in SOURCES.items():
        data = (upstream / name).read_bytes()
        if sha256(data).hexdigest() != expected:
            raise ValueError(f'wrong upstream input: {name}')
        if name.startswith('qemu/mipu_'):
            (scratch / Path(name).name).write_bytes(data)
    driver = scratch / 'driver.c'
    driver.write_text(DRIVER)
    exe = scratch / 'footprint'
    subprocess.run(['cc', '-std=c11', '-O2', '-I', scratch, driver, scratch / 'mipu_model.c',
                    '-lm', '-o', exe], check=True)
    return exe


def model_controls(exe, width, height, narrow, wide, bits):
    raw_bytes = (width * bits + 7) // 8
    in_pitch = align(raw_bytes, 16) + 16
    active = np.arange(raw_bytes, dtype=np.uint32)[None, :]
    rows = np.arange(height, dtype=np.uint32)[:, None]
    raw = np.full((height, in_pitch), 0xA6, dtype=np.uint8)
    raw[:, :raw_bytes] = (13 * active + 47 * rows) & 255
    data = raw.tobytes()
    commands = [str(n) for n in (width, height, bits, in_pitch)]
    a, b = [subprocess.check_output([exe, *commands, str(pitch)], input=data) for pitch in (narrow, wide)]
    row_bytes = width & ~1
    y_rows = height & ~1
    if a != b or len(a) != row_bytes * (y_rows + height // 2) or len(set(a)) < 4:
        raise ValueError('Y/C pitch-only control changed payload or lacked contrast')
    return dict(raw_bits=bits, rawout_row_bytes=raw_bytes, rawout_rows=height, raw_input_pitch=in_pitch,
                raw_output_pitch=in_pitch + 16, raw_sha256=sha256(data).hexdigest(),
                y_c_row_bytes=row_bytes, y_c_rows=[y_rows, height // 2],
                y_c_sha256=sha256(a).hexdigest())


def consumer_controls(words, width, pitch):
    # Short row fixtures preserve width and avoid the shim's fixed address overlap.
    # Deliberately unequal steps and supplied C location in the host one-shot.
    height = 8
    vector = list(words)
    vector[4:6] = [pitch, pitch + 16]
    vector[8] = height << 16 | width
    vector[10] = align(pitch * height, 128)
    probe = Consumers(vector)
    lanes = chart(width, height)

    def run(layout, low=0, format_flag=0):
        planes = [packed_row(samples, step, layout, low) for samples, step in zip(lanes, vector[4:6])]
        for addr, plane in zip((SOURCE, probe.source_c), planes):
            probe.cpu.mem_write(addr, plane.tobytes())
        return probe.iip(words[0] ^ format_flag, planes)

    tight = run('split12')
    if tight != run('split12', low=1) or tight != run('split12', format_flag=FORMAT_BIT):
        raise ValueError('IIP modeled reads or output changed under poison-tail or format-only arm')
    interleaved = run('paired12-le')
    if not all(a != b for a, b in zip(interleaved, run('paired12-le', low=1))):
        raise ValueError('IIP failed visible byte-prefix positive control')
    return dict(y_c_pitch=vector[4:6], y_c_read_bytes=width, y_c_rows=[height, height // 2],
                unchanged_on_tail_or_format=tight, changed_on_prefix=True)


def inspect(build, master, upstream, consumer_model):
    image = master.read_bytes()
    if sha256(image).hexdigest() != BUILDS[build][0]:
        raise ValueError(f'{build}: unrecognized master input')
    # Select the existing locally pinned #54 shim, for this standalone invocation only.
    check_nikon_mipu.MODEL = movie_iip_model.MODEL = avc_w8_mipu.MODEL = consumer_model
    rows = []
    with TemporaryDirectory() as tmp:
        exe = build_probe(upstream, Path(tmp))
        ports = inspect_ports(image, build)
        geometries = check_geometry(image, build, (STOCK, REPORTED, ODD_CONTROL))
        for narrow, wide in zip(geometries['1']['w8'], geometries['0']['w8']):
            width, height = wide['active']
            narrow_step, wide_step = narrow['pitch'][0], wide['pitch'][0]
            fits = {name: dict(bytes=size, spare=wide_step-size) for name, size in footprints(width).items()}
            producer = model_controls(exe, width, height, narrow_step, wide_step, 12)
            row = dict(narrow=narrow, wide=wide, candidates=fits, model=producer)
            if width % 2 == 0:
                row['iip'] = consumer_controls(ports['mode7']['windows'][8]['words'], width, wide_step)
            if (width, height) == STOCK and build == 'C1.70':
                row['raw14_control'] = model_controls(exe, width, height, narrow_step, wide_step, 14)
            rows.append(row)
    mipu_controls = (0x404, 0x408, 0x410, 0x42c, 0xe14)
    return dict(status='PASS', build=build, master_sha256=BUILDS[build][0], load_base=BASE,
                native_pcs=ports['pcs'], native_offsets=ports['file_offsets'],
                mipu_modes=[ports[key]['mipu_registers'] for key in ('mode6', 'mode7')],
                mipu_changed_controls={mode: {hex(off): [hex(pc), value]
                                             for group in ports['mipu_mode_changes']
                                             for pc, off, value in group[mode] if off in mipu_controls}
                                       for mode in ('mode6', 'mode7')},
                iip_format_control=ports['iip_controls']['format_zero'],
                iip_native=[ports[key]['windows'][8]['words'] for key in ('mode6', 'mode7')],
                hdmi={depth: geo['hdmi'] for depth, geo in geometries.items()}, w8=rows,
                source_sha256=SOURCES)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=BUILDS)
    parser.add_argument('--master', type=Path, required=True)
    parser.add_argument('--upstream', type=Path, required=True)
    parser.add_argument('--consumer-model', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(inspect(args.build, args.master, args.upstream, args.consumer_model), indent=2))


if __name__ == '__main__':
    main()
