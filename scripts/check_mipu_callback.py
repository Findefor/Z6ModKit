"""Instrument a disposable QEMU 9.1.0 virt machine with the pinned stream callback."""
import argparse
import hashlib
from pathlib import Path
import shutil

HERE = Path(__file__).parent
MODEL_HASH = "cd10f10cf7c198cd9853fa6369a13e055acbf6d54d25d8e6ba264f7ed503a475"
VIRT_HASH = "e038b13a5e1406008c91997d8fc1c7cdea9f2c2b4e9619f485e2fd16e43695f3"
HEADERS = {
    "mipu_model.h": "4ffafea7520580bdf45792e9a0a53afb1f720ff891af01cb69fdde94887389ec",
    "mipu_regs.h": "d1846802f63d6cacb730c634a8d4aabaa434fc44624b87c634318b6183d38b49",
}


def pinned(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected source revision: {path}")
    return data.decode()


def prepare(virt_file, model, output):
    virt = pinned(virt_file, VIRT_HASH)
    device = pinned(model / "expeed6_mipu.c", MODEL_HASH)
    start = device.index("#define MIPU_ST_FRAME_DONE")
    end = device.index("static uint64_t mipu_read(", start)
    callback = device[:device.index("*/") + 2] + "\n" + device[start:end]
    # Capture observations at the original call sites. Do not reorder device operations.
    callback = callback.replace("address_space_write(", "probe_plane_write(")
    callback = callback.replace("qemu_set_irq(s->irq[ch], l);",
                                'probe_mark(l ? "irq-up" : "irq-down", s->status[ch]);\n'
                                '        qemu_set_irq(s->irq[ch], l);')
    template = (HERE / "mipu_callback_probe.c").read_text()
    output.mkdir(parents=True, exist_ok=True)
    (output / "mipu_probe.inc").write_text(template.replace("/* PINNED_STREAM_FUNCTIONS */", callback))
    for name, digest in HEADERS.items():
        (output / name).write_text(pinned(model / name, digest))
    inc = '#include "qemu/guest-random.h"'
    init = "    create_gic(vms, sysmem);"
    if virt.count(inc) != 1 or virt.count(init) != 1:
        raise ValueError("QEMU board instrumentation site changed")
    new_virt = virt.replace(inc, inc + '\n#include "mipu_probe.inc"')
    (output / "virt.c").write_text(new_virt.replace(init, init + "\n    probe_install(vms, sysmem);"))
    shutil.copyfile(HERE / "mipu_callback_guest.S", output / "guest.S")


def check(path):
    events = {}
    current = None
    for line in path.read_text().splitlines():
        if line.startswith("MIPU-PROBE "):
            _, case, event, value = line.split()
            current = int(case)
            events.setdefault(current, []).append((event, int(value, 16)))
        elif line == "Taking exception 5 [IRQ] on CPU 0" and current is not None:
            events[current].append(("guest-irq-entry", 0))
    if list(events) != [1, 2, 3]:
        raise ValueError(f"Unexpected guest case sequence: {list(events)}")
    planes = [0x81000000, 0x81001000, 0x81000002,
              0x81002000, 0x81003000, 0x81002002]
    for case, rows in events.items():
        phase = [("callback-in", 0), ("irq-up", 0x1000)]
        if case != 2:
            phase += [("source", 1 if case == 1 else 2)]
            phase += [(event, addr) for addr in planes for event in ("write-in", "write-out")]
        y, c = (0x31, 0x61) if case < 3 else (0x32, 0x62)
        phase += [("callback-out", 0x1000), ("guest-irq-entry", 0),
                  ("handler", 99), ("status", 0x1000),
                  ("y0", y), ("c0", c), ("y1", y), ("c1", c), ("irq-down", 0)]
        if rows != phase:
            raise ValueError(f"Case {case} trace differs:\n{rows}")
        print(f"PASS tick {case}: {len(planes) if case != 2 else 0} RAM writes; "
              f"guest read Y/C {y:02x}/{c:02x} in both slots after callback")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    prep = modes.add_parser("prepare")
    prep.add_argument("virt_c", type=Path)
    prep.add_argument("model_dir", type=Path)
    prep.add_argument("output", type=Path)
    modes.add_parser("check").add_argument("trace", type=Path)
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare(args.virt_c, args.model_dir, args.output)
    else:
        check(args.trace)
