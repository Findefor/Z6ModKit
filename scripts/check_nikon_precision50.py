"""Offline host MIPU collisions, not guest W8 ownership or physical precision."""
import argparse
import ctypes as ct
import json
from pathlib import Path
import subprocess

import numpy as np

import check_nikon_movie49 as movie
import check_nikon_route47_samples as samples
import nikon_route47_model as route
from check_nikon_cold import require
from check_nikon_raw_precision import pack_raw12, unpack_raw12

digest = samples.digest
WIDTH, HEIGHT = 2014, 1130
Y = WIDTH * HEIGHT
RUNS = {
    '170T': (75, '591ddfeac793ab0a626213b6e1eff638261bfe1f06f9e581bf23828bd8681530'),
    '162U': (74, '465446df98a9789a3b41068d29a7fdff10fbd3b4d0b2a6469004650533cb7bf6'),
}

DRIVER = r"""
static void observe(void *opaque, uint32_t x, uint32_t y, float l, float cb, float cr)
{
    Precision10 *p = opaque;
    unsigned index = p->quads++;
    if (index != y*1007+x || index >= IN_C) {
        p->fault = 1;
        return;
    }
    float *out = (float *)p->middle + 3*index;
    out[0] = l;
    out[1] = cb;
    out[2] = cr;
}

int replay(const void *regs, const void *raw, void *legacy, float *points, uint64_t address)
{
    uint32_t snapshot[MIPU_MODEL_REGS / sizeof(uint32_t)];
    memcpy(snapshot, regs, sizeof snapshot);
    Precision10 p = {.raw=raw, .reference8=legacy, .middle=(uint16_t *)points};
    MipuJob *j = &p.job;
    mipu_job_from_regs(j, snapshot);
    if (j->in_bits != 12 || j->in_pitch != RAW_PITCH || j->x0 != 4 || j->y0 != 4 ||
        j->w != IN_W || j->h != IN_H || j->in_addr != address ||
        j->tone_src != MIPU_SRC_REGS || j->matrix_src != MIPU_SRC_REGS ||
        j->rggb_src != MIPU_SRC_REGS) return EINVAL;
    j->out_stream = 0;
    j->y_addr = Y_ADDRESS;
    j->c_addr = C_ADDRESS;
    j->out_pitch = j->w;
    direct_generation = direct_count = 0;
    memset(direct47, 0xa5, sizeof direct47);
    int rc = mipu_model_develop(j, (MipuMem){&p, precision10_read, precision10_write});
    return rc || p.fault || p.reads != IN_H || p.y_rows != IN_H ||
           p.c_rows != IN_H/2 || p.quads != IN_C || direct_count != 2160;
}
"""


def compile_model(model, scratch):
    source = scratch/'precision50.c'
    samples.precision.generate(model, source)
    text = source.read_text()
    for key, before in [('int mipu_model_develop(', route.PLANE),
                        ('    for (uint32_t qy = 0;', route.START),
                        ('            float lin[3];', route.PAIR),
                        ('        mem.write(mem.opaque, j->y_addr + (uint64_t)(2 * qy) *', route.PACK)]:
        text = route.sub(text, key, before+key)
    header = Path(__file__).with_name('nikon_route47_precision.h')
    require(digest(header.read_bytes()) ==
            '33557510a2606e787f87d53fdfc4b8d384dad2719f579534e673812d8de00d62', 'changed tap')
    text = route.sub(text, '"/tools/nikon_route47_precision.h"', '"nikon_route47_precision.h"')
    text = route.sub(text, 'precision10_tap(mem.opaque, qx, qy, y, cb, cr);',
                     'observe(mem.opaque, qx, qy, y, cb, cr);')
    text = route.sub(text, '#include "mipu_model.h"', '#include "mipu_model.h"\n'
                     'static void observe(void *, uint32_t, uint32_t, float, float, float);')
    source.write_text(text + DRIVER)
    binary = scratch/'precision50.so'
    subprocess.run(['cc', '-std=c11', '-O2', '-fPIC', '-shared', '-I', model,
                    '-I', header.parent, source, '-lm', '-o', binary], check=True)
    dll = ct.CDLL(str(binary))
    dll.replay.argtypes = [ct.c_void_p]*4 + [ct.c_uint64]
    return dll


def develop(dll, regs, address, raw):
    require(len(raw) == 3040*1138 and len(regs) == 0x6000, 'short input')
    w8 = np.empty(Y*3//2, np.uint8)
    points = np.full((565, 1007, 3), np.nan, np.float32)
    require(not dll.replay(regs, raw, w8.ctypes.data, points.ctypes.data, address)
            and np.isfinite(points).all(), 'incomplete develop')
    direct = bytes((ct.c_uint8 * (2*samples.PLANE)).in_dll(dll, 'direct47'))
    return w8, samples.unpack(direct), points, direct


def roi(w8):
    y = w8[:Y].reshape(HEIGHT, WIDTH)[24:1104, 46:1966]
    c = w8[Y:].reshape(565, WIDTH)[12:552, 46:1966]
    return np.stack((y[::2, ::2], c[:, ::2], c[:, 1::2]), axis=-1)


def quads(direct):
    return np.stack((direct[0, :, ::2], direct[1, :, ::2], direct[1, :, 1::2]),
                    axis=-1).reshape(540, 2, 960, 3).transpose(0, 2, 1, 3)


def hashes(frame):
    w8, _, _, direct = frame
    return [digest(data) for data in (w8[:Y], w8[Y:], direct[:samples.PLANE],
                                       direct[samples.PLANE:])]


def packed(raw, codes):
    data = np.frombuffer(pack_raw12(codes), np.uint8).reshape(1138, 3040).copy()
    data[:, 3033:] = np.frombuffer(raw, np.uint8).reshape(1138, 3040)[:, 3033:]
    return data.tobytes()


def audit(folder, master, scene, model, scratch):
    fe, seal = RUNS[folder.name]
    lines, image, cfg, _, _ = movie.sealed(folder, master, seal)
    dev, job, sample, regs = samples.observations(folder, [fe])[fe]
    seen = movie.direct.frames(lines, folder, image, cfg['build'])
    require(seen[1][dev] == fe, 'different FE')
    scene = samples.live.marked_scene(scene.read_bytes(), samples.SCENE)
    sensor = samples.live.scale.frontend(model, scratch)
    raw = samples.live.render_scene(sensor, samples.stimulus(scene, job['scene']), sample, fe)
    require(digest(raw) == job['hashes'][0], 'different RAW')
    dll = compile_model(model, scratch)
    run = lambda data: develop(dll, regs, int(job['address'], 16), data)
    baseline = run(raw)
    require(hashes(baseline) == job['hashes'][1:] + seen[2][dev, fe], 'plane mismatch')
    codes = unpack_raw12(raw)
    require(packed(raw, codes) == raw, 'RAW round trip')
    reference, _ = samples.reference(samples.compile_reference(model, scratch), regs, raw, job)
    require(np.array_equal(reference, baseline[1]), 'independent point mismatch')
    report = dict(build=cfg['build'], fe=fe, dev=dev, raw=digest(raw),
                  master=digest(image), seal=seal, scene=job['scene'],
                  mipu=digest((model/'mipu_model.c').read_bytes()),
                  registers=job['registers'], planes=hashes(baseline),
                  source=digest((scratch/'precision50.c').read_bytes()))
    report.update(search(run, raw, codes, baseline))
    report['spatial'] = spatial(run, raw, codes)
    report['status'] = 'PASS'
    verify(report)
    return report


def verify(report):
    """Check internal consistency only. A report alone never reruns a collision."""
    require(report['status'] == 'PASS' and len(report['planes']) == 4, 'incomplete report')
    lane = {'C1.70': '170T', 'C1.62': '162U'}[report['build']]
    require((report['fe'], report['seal']) == RUNS[lane] and report['dev'] == report['fe']+2 and
            samples.MASTERS[report['build']] == report['master'], 'wrong build or seal')
    collisions = report['collisions']
    require(set(collisions) == {f'{name}.{bit}' for name in ('Y', 'Cb', 'Cr')
                                for bit in range(4)}, 'incomplete bit coverage')
    for key, case in collisions.items():
        name, bit = key.split('.')
        channel = ('Y', 'Cb', 'Cr').index(name)
        require(case['raw'] != report['raw'] and case['before'] != case['after'],
                'same input')
        require(len(case['planes']) == 4 and len(case['site']) == 2, 'missing witness')
        y, x = case['site']
        require(y in range(28, 1108, 2) and x in range(50, 1970, 2), 'outside active tap')
        for quad in (case['before'], case['after']):
            require(np.shape(quad) == (2, 2) and np.all((np.asarray(quad) >= 0) &
                                                       (np.asarray(quad) <= 4095)), 'invalid RAW')
        require(case['planes'][:2] == report['planes'][:2] and
                [a != b for a, b in zip(case['planes'][2:], report['planes'][2:])] ==
                [channel == 0, channel != 0], 'wrong planes')
        direct = np.asarray(case['direct'])
        require(direct.shape == (2, 2, 3) and np.all((direct >= 0) & (direct <= 4095)),
                'invalid direct values')
        expected = np.zeros((2, 3), dtype=int)
        expected[:, channel] = 1 << int(bit)
        require(np.array_equal(direct[0] ^ direct[1], expected) and
                case['changed'] == (4 if channel == 0 else 2), 'wrong direct delta')
        points = np.asarray(case['preclamp'], np.float32)
        scaled = points * np.float32(255) + np.array([0, 128, 128], np.float32)
        quantized = np.floor(np.clip(scaled, 0, 255) + np.float32(.5))
        require(points.shape == (2, 3) and np.all(quantized == case['w8']) and
                points[0, channel] != points[1, channel],
                'pre-clamp mismatch')
    phases = report['spatial']
    require(len(phases) == 2 and phases[0]['raw'] != phases[1]['raw'] and
            all(a != b for a, b in zip(phases[0]['planes'], phases[1]['planes'])),
            'invalid phase controls')
    for phase in phases:
        require(len(phase['planes']) == 4, 'missing phase plane')
        verify_triplets(phase['first'])


def verify_triplets(first):
    triplets = np.asarray(first)
    require(triplets.shape == (2, 3) and triplets.dtype.kind in 'iu' and
            np.all((0 <= triplets) & (triplets <= 4095)), 'invalid phase samples')
    a, b = triplets
    require(all(x != y for x, y in zip(a[1:], b[1:])), 'no vertical chroma')


def proof(base, variant, channel, bit):
    """Compare every byte, including outside the W2 ROI, not just the changed quad."""
    require(np.array_equal(base[0], variant[0]), 'different legacy bytes')
    masks = [a ^ b for a, b in zip(samples.components(base[1]), samples.components(variant[1]))]
    require(all(not np.any(mask) for k, mask in enumerate(masks) if k != channel),
            'other direct component changed')
    mask = masks[channel]
    require(np.any(mask) and np.all((mask == 0) | (mask == 1 << bit)),
            'not an isolated bit')
    return int(np.count_nonzero(mask))


def search(run, raw, codes, baseline):
    original = quads(baseline[1])
    legacy = roi(baseline[0])
    found = {}
    # Parallel screening only. Every accepted hit is rerun on the original
    # full frame with just one RAW site changed.
    rng = np.random.default_rng(50)
    for site in range(8):
        changed = codes.copy()
        region = changed[28:1108, 50:1970]
        if site < 4:
            row, col = divmod(site, 2)
            channel = region[row::2, col::2]
            channel += (channel < 4095)
        else:
            delta = rng.integers(-32, 33, (540, 960, 3))
            for k, (row, col) in enumerate(((0, 0), (0, 1), (1, 0), (1, 1))):
                channel = region[row::2, col::2]
                channel[:] = np.clip(channel + delta[:, :, (0, 1, 1, 2)[k]], 0, 4095)
        trial = run(packed(raw, changed))
        other = quads(trial[1])
        valid = np.all(roi(trial[0]) == legacy, axis=-1)
        diff = original ^ other
        for k, name in enumerate(('Y', 'Cb', 'Cr')):
            for bit in range(4):
                key = f'{name}.{bit}'
                if key in found:
                    continue
                match = valid & np.any(diff[:, :, :, k] == 1 << bit, axis=2)
                match &= np.all((diff == 0) | (diff == 1 << bit), axis=(2, 3))
                match &= np.count_nonzero(diff, axis=(2, 3)) == np.count_nonzero(
                    diff[:, :, :, k], axis=2)
                if not np.any(match):
                    continue
                y, x = map(int, np.argwhere(match)[0])
                r, c = 28+2*y, 50+2*x
                single = codes.copy()
                single[r:r+2, c:c+2] = changed[r:r+2, c:c+2]
                data = packed(raw, single)
                variant = run(data)
                count = proof(baseline, variant, k, bit)
                points = [frame[2][y+12, x+23].tolist() for frame in (baseline, variant)]
                require(points[0] != points[1], 'no pre-clamp difference')
                found[key] = dict(site=[r, c], before=codes[r:r+2, c:c+2].tolist(),
                                  after=single[r:r+2, c:c+2].tolist(),
                                  raw=digest(data), planes=hashes(variant), changed=count,
                                  w8=legacy[y, x].tolist(), preclamp=points,
                                  direct=[quads(frame[1])[y, x].tolist()
                                          for frame in (baseline, variant)])
    require(len(found) == 12, 'incomplete nibble evidence')
    return dict(collisions=found)


def spatial(run, raw, codes):
    frames = []
    for phase in (0, 1):
        chart = codes.copy()
        chart[28:1108, 50:1970:2] = 1400 if phase else 1800
        chart[28:1108, 51:1970:2] = 1800 if phase else 1400
        data = packed(raw, chart)
        frame = run(data)
        require(np.array_equal(frame[1][0, :, ::2], frame[1][0, :, 1::2]), 'not paired Y')
        require(np.all(chart[28:1108, 50:1970:2] + chart[28:1108, 51:1970:2] == 3200),
                'different pair means')
        frames.append(dict(raw=digest(data), planes=hashes(frame),
                           first=quads(frame[1])[0, 0].tolist(),
                           w8=roi(frame[0])[0, 0].tolist()))
    require(all(a != b for a, b in zip(frames[0]['planes'], frames[1]['planes'])),
            'positive control failed')
    return frames


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', nargs='*', type=Path)
    args = parser.parse_args()
    if len(args.inputs) == 1:
        verify(json.loads(args.inputs[0].read_text()))
    elif len(args.inputs) == 5:
        print(json.dumps(audit(*args.inputs), sort_keys=True))
    else:
        parser.error('expected folder master scene model scratch, or report alone')
