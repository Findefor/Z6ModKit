"""Recompute the aligned W2 model from the observed FE and pinned point developer.

The original quad developer is replayed once to check Y/C hashes, then
twice with individual green sites. Neither the W2 helper nor its packer
is used. No physical format or sensor claims follow from this check.
"""
import ctypes as ct
from hashlib import sha256
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import check_nikon_direct_color as cc
import check_nikon_live_color as live
import check_nikon_precision10 as precision
from check_nikon_cold import require
from run_w8_full_movie import MASTERS


HEIGHT, WIDTH = 1080, 1920
PLANE = HEIGHT * WIDTH * 3 // 2
SCENE = '6be9a2c779b0598794ea661b47e2eabbd503da74bd46c111f2755893886c0d81'


def digest(data):
    return sha256(data).hexdigest()


def unpack(data):
    """Decode 24-bit little-endian pairs, without assuming native endianness."""
    require(len(data) == 2 * PLANE, 'incomplete or padded W2')
    triples = np.frombuffer(data, np.uint8).reshape(2, HEIGHT, WIDTH//2, 3)
    words = triples.astype(np.uint32) @ np.array([1, 256, 65536], np.uint32)
    planes = np.empty((2, HEIGHT, WIDTH), np.uint16)
    planes[:, :, ::2] = words % 4096
    planes[:, :, 1::2] = words // 4096
    return planes


def components(planes):
    return planes[0], planes[1, :, ::2], planes[1, :, 1::2]


def characterize(actual, legacy):
    stats = {}
    for name, plane, old in zip(('Y', 'Cb', 'Cr'), components(actual), components(legacy)):
        low = plane & 15
        vertical = np.count_nonzero(plane[::2] != plane[1::2])
        filler = np.count_nonzero(plane != (old << 4))
        require(filler and np.any(low), 'degenerate 12-bit control: '+name)
        stats[name] = dict(minimum=int(plane.min()), maximum=int(plane.max()),
                           low_nibble=np.bincount(low.ravel(), minlength=16).tolist(),
                           differing_vertical_pairs=int(vertical), byte_shift_mismatches=int(filler))
    require(np.any(actual[1, :, ::2] != actual[1, :, 1::2]), 'indistinguishable Cb and Cr')
    return stats


def verify(data, expected, legacy):
    actual = unpack(data)
    require(np.array_equal(actual, expected), 'W2 does not match the pre-clamp reference')
    return characterize(actual, legacy)


def scene_variant(markers, preceding, generation):
    """A split patch is a pre-FE stimulus, not a change to the recorded RAW."""
    if not markers:
        return 'original'
    expected = f'D47 scene {generation} gr-gb'
    require(preceding == expected and markers.count(expected) == 1,
            'missing, repeated or out-of-order scene marker')
    return 'gr-gb'


def stimulus(scene, variant):
    if variant == 'gr-gb':
        scene[600:1200, 300:900] = 1600
        scene[600:1200:2, 301:900:2] = 1400
        scene[601:1200:2, 300:900:2] = 1800
    return scene


def observations(folder, generations):
    require(all(type(g) is int and 0 < g <= 600 for g in generations), 'invalid FE generation')
    lines = (folder/'points.log').read_text().splitlines()
    # The diagnostic W2 trace has a different BY mem ABI. Only bind the
    # synchronous FE→develop tuple here; consumer ownership is separate.
    rows = [s.split() for s in lines if s.startswith(('PX ', 'TP ', 'VF ', 'BY '))
            and not s.startswith('VF bars ')]
    starts = {}
    for i, row in enumerate(rows):
        if len(row) == 4 and row[0] == 'TP' and row[2] == 'raw':
            starts.setdefault(row[3], []).append(i)
    samples_by_fe = {}
    for i, line in enumerate(lines):
        if line.startswith('LC fe '):
            samples_by_fe.setdefault(line.split()[2], []).append(i)
    markers = [line for line in lines if line.startswith('D47 scene ')]
    result = {}
    for generation in generations:
        g = str(generation)
        start = live.once(starts.get(g, []), 'missing or repeated FE job')
        pos = live.once(samples_by_fe.get(g, []), 'missing or repeated LC fe')
        variant = scene_variant(markers, lines[pos-1] if pos else None, generation)
        result[generation] = observation(folder, generation, rows[start:start+6],
                                         lines[pos:pos+3], variant)
    return result


def observation(folder, generation, rows, lines, variant):
    g = str(generation)
    tp, px, fe, vf, develop, output = rows
    stamp = tp[1]
    ms = str(int(stamp)//1000000)
    require(len(px) == 6 and px[:5] == ['PX', ms, 'raw', g, '3459520'] and
            fe[:3] == ['BY', 'fe', g] and fe[4:] in
            [['15', str(mask), '3435200', '0'] for mask in (1, 2, 4, 8)] and
            len(vf) == 14 and vf[:12] == ['VF', stamp, 'job', g, '0', '3040', '12',
                                         '4', '4', '2014', '1130', '3024'] and
            len(output) == 6 and output[:4] == ['PX', ms, 'dev', fe[3]] and
            develop == ['TP', stamp, 'dev', fe[3], str(int(output[4], 16))],
            'invalid FE→develop tuple')
    dev = int(fe[3])
    job = dict(time=int(stamp), mirror=int(fe[5]), address=output[4], registers=vf[12],
               scene=variant,
               hashes=[px[5], output[5], vf[13]])
    sample = live.render(lines, job, generation)
    path = f'regs-{generation}.bin'
    regs = live.once([p for p in (folder/path, folder/'aux'/path) if p.is_file()],
                     'missing or ambiguous registers').read_bytes()
    require(len(regs) == 0x6000 and digest(regs) == job['registers'], 'register mismatch')
    return dev, job, sample, regs


DRIVER = r"""
/* Read and write callbacks are the original precision10 bounds checks.
 * The tap records floating point values, not the 10-bit intermediate.
 */
static float *points;
static void observe(void *opaque, uint32_t qx, uint32_t qy, float y, float cb, float cr)
{
    Precision10 *p = opaque;
    if (qx >= IN_W/2 || qy >= IN_H/2 || p->quads++ != qy*(IN_W/2)+qx ||
        !isfinite(y) || !isfinite(cb) || !isfinite(cr)) {
        p->fault = 1;
        return;
    }
    if (selected >= 0 && qx >= 23 && qx < 983 && qy >= 12 && qy < 552) {
        size_t ix = ((2*(qy-12)+selected)*960 + qx-23)*3;
        points[ix] = y;
        points[ix+1] = cb;
        points[ix+2] = cr;
    }
}

int evaluate(const void *regs, const void *raw, void *legacy, float *out, uint64_t address)
{
    uint32_t snapshot[MIPU_MODEL_REGS / sizeof(uint32_t)];
    memcpy(snapshot, regs, sizeof snapshot);
    points = out;
    for (selected = -1; selected < 2; selected++) {
        Precision10 p = { .raw = raw, .reference8 = selected == -1 ? legacy : NULL };
        MipuJob *j = &p.job;
        mipu_job_from_regs(j, snapshot);
        if (j->in_bits != 12 || j->in_pitch != RAW_PITCH || j->x0 != 4 || j->y0 != 4 ||
            j->w != IN_W || j->h != IN_H || j->in_addr != address ||
            j->tone_src != MIPU_SRC_REGS || j->matrix_src != MIPU_SRC_REGS ||
            j->rggb_src != MIPU_SRC_REGS) return EINVAL;
        j->out_stream = 0;
        j->y_addr = Y_ADDRESS;
        j->c_addr = C_ADDRESS;
        j->out_pitch = IN_W;
        int rc = mipu_model_develop(j, (MipuMem){&p, precision10_read, precision10_write});
        if (rc || p.fault || p.reads != IN_H || p.y_rows != IN_H ||
            p.c_rows != IN_H/2 || p.quads != IN_C) return EIO;
    }
    return 0;
}
"""


def compile_reference(model, scratch):
    source = scratch/'point.c'
    precision.generate(model, source)
    text = source.read_text()
    replace = precision.raw_model.checked_replace
    text = replace(text, '            QUAD_LIN(lin, x);', '''            QUAD_LIN(lin, x);
            if (selected == 0) lin[1] = SITE(f0[x+1], 1);
            if (selected == 1) lin[1] = SITE(f1[x], 2);''')
    text = replace(text, '            precision10_tap(mem.opaque, qx, qy, y, cb, cr);',
                   '            observe(mem.opaque, qx, qy, y, cb, cr);')
    text = replace(text, '#include "mipu_model.h"', '''#include "mipu_model.h"
static int selected;
static void observe(void *, uint32_t, uint32_t, float, float, float);''')
    source.write_text(text + DRIVER)
    binary = scratch/'point.so'
    subprocess.run(['cc', '-std=c11', '-O2', '-fPIC', '-shared', '-I', model,
                    '-I', Path(__file__).parent, source, '-lm', '-o', binary], check=True)
    dll = ct.CDLL(str(binary))
    dll.evaluate.argtypes = [ct.c_void_p]*4 + [ct.c_uint64]
    return dll


def reference(dll, regs, raw, job):
    legacy = np.empty(2014*1695, np.uint8)
    points = np.full((HEIGHT, WIDTH//2, 3), np.nan, np.float32)
    require(dll.evaluate(regs, raw, legacy.ctypes.data, points.ctypes.data,
                         int(job['address'], 16)) == 0 and np.isfinite(points).all(),
            'incomplete point replay')
    y = legacy[:2014*1130].reshape(1130, 2014)
    c = legacy[2014*1130:].reshape(565, 2014)
    require([digest(y), digest(c)] == job['hashes'][1:], 'original W8 mismatch')
    old = np.stack((y[24:1104, 46:1966], np.repeat(c[12:552, 46:1966], 2, axis=0)))
    # Keep binary32 rounding before the half-up conversion, as in the model.
    scaled = points * np.float32(4095)
    scaled[:, :, 1:] += np.float32(2048)
    values = np.floor(np.clip(scaled, 0, 4095) + np.float32(0.5)).astype(np.uint16)
    expected = np.stack((np.repeat(values[:, :, 0], 2, axis=1),
                         values[:, :, 1:].reshape(HEIGHT, WIDTH)))
    return expected, old.astype(np.uint16)


def samples(model, scene_path, folder, generation, data, *, master):
    """data=None is an input/reference-only pilot, never a payload PASS."""
    return _samples(model, scene_path, folder, {generation: data}, master)[generation]


def samples_many(model, scene_path, folder, by_generation, *, master):
    """Validate all payloads using one log index and one pair of pinned libraries."""
    require(isinstance(by_generation, dict) and by_generation and
            all(isinstance(data, bytes) and len(data) == 2*PLANE
                for data in by_generation.values()), 'missing or incomplete W2 batch')
    return _samples(model, scene_path, folder, by_generation, master)


def _samples(model, scene_path, folder, by_generation, master):
    model, folder = Path(model), Path(folder)
    jobs = observations(folder, by_generation)
    image = Path(master).read_bytes()
    master_hash = digest(image)
    build = live.once([key for key, value in MASTERS.items() if master_hash == value], 'unrecognized master')
    scene = live.marked_scene(Path(scene_path).read_bytes(), SCENE)
    result = {}
    with TemporaryDirectory(dir=os.environ.get('Z6_SCRATCH')) as tmp:
        scratch = Path(tmp)
        sensor = live.scale.frontend(model, scratch)
        dll = compile_reference(model, scratch)
        for generation, data in by_generation.items():
            # render_scene overwrites every marker bit on each call. The fixed
            # split patch is identical for the entire log and disjoint from it.
            result[generation] = evaluate(sensor, dll, scene, image, build,
                                          generation, data, jobs[generation])
    return result


def evaluate(sensor, dll, scene, image, build, generation, data, observation):
    dev, job, sample, regs = observation
    status, profile = cc.fingerprint(regs, image, build, 'nlog')
    require(status == 'nlog', 'partial profile')
    raw = live.render_scene(sensor, stimulus(scene, job['scene']), sample, generation)
    require(digest(raw) == job['hashes'][0], 'RAW12 mismatch')
    expected, legacy = reference(dll, regs, raw, job)
    sites = live.unpack_raw12(raw)[28:1108, 50:1970]
    unequal = int(np.count_nonzero(sites[::2, 1::2] != sites[1::2, ::2]))
    result = dict(build=build, generation=generation, develop=dev, profile=profile['digest'],
                  scene=job['scene'], unequal_green_pairs=unequal,
                  registers=job['registers'], raw=job['hashes'][0], w8=job['hashes'][1:],
                  reference_words_sha256=digest(expected.astype('<u2').tobytes()),
                  status='REFERENCE_ONLY')
    if data is not None:
        result['components'] = verify(data, expected, legacy)
        result.update(status='PASS', planes=[digest(data[:PLANE]), digest(data[PLANE:])])
    else:
        result['components'] = characterize(expected, legacy)
    result['spatial'] = ('PASS' if unequal and all(x['differing_vertical_pairs']
                                                  for x in result['components'].values()) else 'BLOCKED')
    return result
