"""Run pinned qemu-expeed output-2 DMA with saved stock register writes."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

from analyze_frame_producer import BUILDS

ROOT = Path(__file__).resolve().parents[1]
PIN = '663416a2eebf9ea67c6e4fd3bfe5e05606525975'
MODEL = ROOT / 'work/vendor/frontend-model-663416a2'
TRACE = ROOT / 'docs/experiments/frontend-surface-trace.json'
MODEL_HASHES = {
    'expeed6.c': '2088be66b73e87317d80e615422cdb275da2d6846183550db9a2b3897cc1b6c2',
    'expeed6_mipu.c': 'cd10f10cf7c198cd9853fa6369a13e055acbf6d54d25d8e6ba264f7ed503a475',
    'expeed6_sif.c': '20216effc6d6f9ad6e87221988924fefc3d0993451188267f215907439fed1ff',
    'fe_model.c': '2c3bfabeb01aacd92f6dc7dc202f78733e58929efaffa160b1a8c5dc636a7f19',
    'fe_model.h': '42b8e364bb847fbe29aa4921b4a689c8f2c5c985bde373bef3a27e3e41695e3b',
    'fe_regs.h': '8a0cead92fb1d850ce337c737cc489bcdd0cf1913f51773850dff3d3550f208b',
    'mipu_model.c': '382c2c69925c40a2e9d428a23c6be54e34a926e070869a1eac5fd7301c771e72',
    'mipu_model.h': '4ffafea7520580bdf45792e9a0a53afb1f720ff891af01cb69fdde94887389ec',
    'mipu_regs.h': 'd1846802f63d6cacb730c634a8d4aabaa434fc44624b87c634318b6183d38b49',
    'sensor_model.c': 'f57a8bf11facb8f07ed2887ab516da16ef33fe834e579a0c1eb2de5c650c645a',
    'sensor_model.h': '22fa4f58244f43ac2f53c58a495a83c19ba91a46569b05835a02f6f7ae771000',
}
BASE, REG_BYTES = 0x20068000, 0x2000
CONTROL, FORMAT, WIDTH, HEIGHT, PITCH = 0x2006952C, 0x20069514, 0x20069518, 0x2006951C, 0x20069A08
START = (0x20068100, 0x20068104, 0x20068008)
DESTINATIONS = tuple(range(0x20069A50, 0x20069A60, 4))
READBACK = (0x20069A70, 0x20069A74, 0x20069A78, 0x20069A7C, 0x200682B0)
PACKED_ROW_BYTES = 1140  # Pinned model's MIPU_DPCM6_ROW, not guest pitch.
SENTINEL = 0xA5


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def pinned_model(directory):
    sources = {}
    for filename, expected in MODEL_HASHES.items():
        path = directory / filename
        source = path.read_bytes()
        if sha(source) != expected:
            raise OSError(f'source differs from {PIN}: {path}')
        sources[filename] = source
    return sources


def compile_probe(model, sources, tmp):
    device, core, sif = (sources[name] for name in ('expeed6_mipu.c', 'expeed6.c', 'expeed6_sif.c'))
    pieces = (
        core[core.index(b'#define RTOS_MEM_LO'):core.index(b'bool expeed6_fw_peek')],
        core[core.index(b'bool expeed6_dma_guard_ok'):core.index(b'void mipu_mem_read')],
        device[device.index(b'void fe_dgains'):device.index(b'static bool mipu_fe_covers')],
        sif[sif.index(b'#define PPC_STATUS'):sif.index(b'#define TYPE_EXPEED6_SIF')],
        sif[sif.index(b'#define PPC_COMMIT'):sif.index(b'#define PPC_STOP ')],
        sif[sif.index(b'static int expeed6_ppc_line'):sif.index(b'static void expeed6_ppc_assert')],
        sif[sif.rindex(b'static const struct', 0, sif.index(b'} ppc_unit_edges')):sif.index(b'static void expeed6_ppc_stop_ack')],
        sif[sif.index(b'static void expeed6_ppc_units_tick'):sif.index(b'static bool expeed6_ppc_w1c')],
        sif[sif.index(b'static uint64_t expeed6_sif_read'):sif.index(b'#define FE_RAW_RUN')],
    )
    (tmp / 'frontend_upstream.inc').write_bytes(b'\n'.join(pieces))
    exe = tmp / 'probe'
    subprocess.run(['cc', '-std=c11', '-O2', '-ffp-contract=off', '-I', str(tmp), '-I', str(model),
                    '-o', str(exe), str(Path(__file__).with_name('frontend_model_probe.c')),
                    *(str(model / n) for n in ('fe_model.c', 'sensor_model.c', 'mipu_model.c')),
                    '-lm'], check=True)
    return exe


def guest_snapshot(run, build):
    require(run['build'] == build and run['master_sha256'] == BUILDS[build][0] and run['status'] == 'PASS',
            f'{build}: saved trace does not describe the pinned successful guest run')
    enabled, withheld = run['enabled'], run['command_absent']
    require((enabled['command_mask'], withheld['command_mask']) == ('0x200', '0x0'),
            f'{build}: unexpected paired command masks')
    require(withheld['request'] is None and withheld['launch'] is None and withheld['surface'] == enabled['surface'],
            f'{build}: missing native no-launch control')
    request, launch = enabled['request'], enabled['launch']
    positive = {}
    for _, address, value in (request['output_register_writes'] + request['geometry_register_writes']
                             + launch['activation_stores']):
        address, value = int(address, 16), int(value, 16)
        require(BASE <= address < BASE + REG_BYTES and address % 4 == 0 and 0 <= value <= 0xFFFFFFFF,
                f'{build}: invalid saved register write')
        positive[address] = value
    require([positive[a] for a in (FORMAT, WIDTH, HEIGHT, PITCH, CONTROL, *START)] ==
            [6, 1514 << 16, 1006 << 16, 2272, 2, 0x80, 0x80, 0x200], f'{build}: unexpected output settings')
    surface = enabled['surface']
    selected = int(surface['backing_base'], 16)
    slot_capacity = int(surface['slot_capacity'], 16)
    ordinal = int(surface['ordinal'], 16)
    slots = [positive[a] for a in DESTINATIONS]
    span = positive[PITCH] * (positive[HEIGHT] >> 16)
    require(0 <= ordinal < len(slots) and slots[ordinal] == selected and span <= slot_capacity and
            len(set(slots)) == len(slots) and all(0 < slot and slot + span <= 0xFFFFFFFF for slot in slots) and
            all(abs(a - b) >= span for i, a in enumerate(slots) for b in slots[i + 1:]),
            f'{build}: mapped slots do not match the saved surface')

    # The saved negative run has no geometry or enable stores; its
    # address-table sentinel (see check_surface_producer.py) remains in place.
    no_launch = {addr: 0xA5A5A5A5 for addr in range(0x20069A50, 0x20069A70, 4)}
    # Independently vary ONLY the output-enable field in the positive snapshot.
    cleared_enable = positive.copy()
    cleared_enable[CONTROL] = 0
    return (positive, no_launch, cleared_enable), slots, span, selected


def make_register_image(writes):
    regs = bytearray(REG_BYTES)
    for address, value in writes.items():
        struct.pack_into('<I', regs, address - BASE, value)
    struct.pack_into('<2I', regs, 0x1D00, 1342 << 16, 2020 << 16)
    struct.pack_into('<4I', regs, 0x7D8, *(4096,) * 4)
    struct.pack_into('<256H', regs, 0x1600, *(16 * i for i in range(1, 257)))
    return regs


def run_probe(exe, writes, spans, sample):
    payload = struct.pack('<5I', *spans) + make_register_image(writes)
    raw = subprocess.run([exe, 'sample' if sample else 'control'], input=payload,
                         stdout=subprocess.PIPE, check=True).stdout
    reports = []
    previous_images = {}
    offset = 0
    for _ in range(3 if sample else 1):
        rb = struct.unpack_from('<10I', raw, offset)
        offset += 40
        rendered, count = struct.unpack_from('<2I', raw, offset)
        offset += 8
        entries = []
        require(rendered in (0, 1) and 0 <= count <= 4, 'invalid writer probe output')
        for _ in range(count):
            address, length = struct.unpack_from('<2I', raw, offset)
            offset += 8
            image = raw[offset:offset + length]
            require(len(image) == length and length > 0, 'truncated writer probe payload')
            offset += length
            baseline = previous_images.get(address)
            changed = length - image.count(SENTINEL)
            if baseline is not None:
                require(len(baseline) == length, 'changed model write length at the same slot')
                changed = sum(a != b for a, b in zip(baseline, image))
            entries.append(dict(address=hex(address), bytes=length, sha256=sha(image),
                                changed_previous_bytes=changed,
                                first_12_bytes=image[:12].hex(), last_12_bytes=image[-12:].hex()))
            previous_images[address] = image
        reports.append(dict(rendered=bool(rendered), writes=entries, guards_unchanged=True,
                            untouched_slots_unchanged=True,
                            preview_before={hex(r): hex(v) for r, v in zip(READBACK, rb[:5])},
                            preview_after={hex(r): hex(v) for r, v in zip(READBACK, rb[5:])}))
        require(not any(rb), 'pinned producer unexpectedly changed PREVIEW or group-5 status')
    pending, group4_before, group5_before, group4_after, group5_after, count = struct.unpack_from('<6I', raw, offset)
    offset += 24
    irqs = []
    for _ in range(count):
        intid, level = struct.unpack_from('<2I', raw, offset)
        offset += 8
        irqs.append(dict(intid=intid, level=level))
    require(offset == len(raw), 'unexpected writer probe trailing data')
    tick = dict(ppc_commit=hex(pending), group4_before=hex(group4_before), group5_before=hex(group5_before),
                group4_after=hex(group4_after), group5_after=hex(group5_after), irq_line_calls=irqs)
    require(pending == writes.get(START[0], 0) and not (group4_before or group5_before or group5_after) and
            ((pending == 0x80 and group4_after == 0x80 and irqs == [dict(intid=96, level=1)]) or
             (pending == 0 and group4_after == 0 and not irqs)), 'unexpected pinned SIF PPC unit tick')
    return reports, tick


def check_run(exe, data, build):
    (enabled, no_launch, clear_enable), slots, span, selected = guest_snapshot(data, build)
    spans = (span, *slots)
    (first, unchanged, second), tick_enabled = run_probe(exe, enabled, spans, sample=True)
    (absent,), tick_absent = run_probe(exe, no_launch, spans, sample=False)
    (cleared,), tick_cleared = run_probe(exe, clear_enable, spans, sample=False)
    expected_length = PACKED_ROW_BYTES * (enabled[HEIGHT] >> 16)
    for sample in (first, second):
        entries = sample['writes']
        require(sample['rendered'] and [entry['address'] for entry in entries] == [hex(a) for a in slots] and
                all(entry['bytes'] == expected_length and entry['changed_previous_bytes'] for entry in entries) and
                len({entry['sha256'] for entry in entries}) == 1, f'{build}: improper model writes to the four slots')
    require(first['writes'][0]['sha256'] != second['writes'][0]['sha256'], f'{build}: exposure scale did not change data')
    require(not unchanged['rendered'] and not unchanged['writes'] and not absent['rendered'] and not absent['writes'],
            f'{build}: unchanged key or no-launch fixture rendered pixels')
    require(cleared == first and tick_cleared == tick_enabled,
            f'{build}: clearing only output enable unexpectedly changed first render or separate PPC tick')
    return dict(status='PASS', master_sha256=data['master_sha256'], selected_surface=hex(selected),
                guest_pitch_bytes=enabled[PITCH], model_dpcm_row_bytes=PACKED_ROW_BYTES,
                payload_bytes=expected_length, first=first, unchanged_model_key=unchanged,
                changed_exposure_model_key=second, native_no_launch_snapshot=absent, output_enable_cleared=cleared,
                separate_ppc_tick=dict(enabled=tick_enabled, no_launch=tick_absent, enable_cleared=tick_cleared),
                matched_write_completion=None, architectural_guest_irq_entry=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-dir', type=Path, default=MODEL)
    parser.add_argument('--trace', type=Path, default=TRACE)
    parser.add_argument('--build', choices=BUILDS)
    args = parser.parse_args()
    if sys.byteorder != 'little':
        parser.error('This host probe uses little-endian fixture records.')
    try:
        sources = pinned_model(args.model_dir)
        raw_trace = args.trace.read_bytes()
        data = json.loads(raw_trace)
        builds = [args.build] if args.build else list(BUILDS)
        with TemporaryDirectory(prefix='z6-frontend-model-') as tmp:
            exe = compile_probe(args.model_dir, sources, Path(tmp))
            results = {build: check_run(exe, data[build], build) for build in builds}
    except (OSError, KeyboardInterrupt) as error:
        print(json.dumps(dict(status='BLOCKED', error=str(error) or 'interrupted')))
        return 2
    except (KeyError, OverflowError, TypeError, ValueError, struct.error, subprocess.CalledProcessError) as error:
        print(json.dumps(dict(status='FAIL', error=str(error))))
        return 1
    print(json.dumps(dict(pinned_source=f'abaeyens/qemu-expeed@{PIN}', source_sha256=MODEL_HASHES,
                          guest_trace_sha256=sha(raw_trace), results=results,
                          host_inputs=dict(sensor_size=[2020, 1342], exposure_factors=[1.0, 1.25],
                                           dgain_registers=[4096] * 4,
                                           compand='linear table 16,32,...,4096',
                                           memory_sentinel=hex(SENTINEL),
                                           scheduler='separate direct writer and PPC tick calls; no virtual IRQ delivery')),
                     indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
