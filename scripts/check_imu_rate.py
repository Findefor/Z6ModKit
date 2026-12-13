"""Compile the pinned Z30 shared IMU logic against a timestamped host bus."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


GYRO_SHA256 = '415193e21c2f6a6b958e11878f46122f3c3014ff39b04575010d7136adfe6465'
EMBED_SHA256 = 'c1e7e98b760173cebe5f7a8d8981173725ac048051c0bafa731925d0a8fc2fa5'


def take(label, source, first, last):
    """Keep source coordinates in host-compiler diagnostics."""
    return f'#line {first} "{label}"\n' + ''.join(source[first - 1:last])


def variant(original, policy):
    return f'#ifdef IMU_HOST_POLICY\n{policy}\n#else\n{original}#endif\n'


def host_arm(source):
    def g(first, last):
        return take('gyro_evr.c', source, first, last)

    arm = (
        g(1158, 1179)
        + variant('', '''    if (P.dirty && !imu_setup(2, 0)) {
        put_s(&o, "IMU restore failed"); return say(api, c, &o);
    }
    H.snapshot_valid = 0;''')
        + g(1180, 1185)
        + variant('', '    H.snapshot_valid = 1;')
        + g(1186, 1191)
        + variant(g(1192, 1192), '        P.cfg = 2; P.dirty = 0;')
        + g(1193, 1198)
        + variant('', '    if (!ok) imu_setup(2, 0);')
        + g(1199, 1229)
    )
    # Replace only platform reads and avoid truncating host hook addresses.
    for index, address in enumerate(('1021C360', '100B97B8', '100B9738')):
        access = f'*(volatile uint32_t *)0x{address}u'
        if arm.count(access) != 1:
            raise ValueError(f'cold-arm stage gate not found: {address}')
        arm = arm.replace(access, f'model_stage[{index}]')
    return arm.replace('(uint32_t)frame', '(uintptr_t)frame').replace(
        '(uint32_t)imu_tick', '(uintptr_t)imu_tick')


def compile_suite(root, fixture, temporary, suite):
    gyro_file = root / 'modules/gyro_evr/gyro_evr.c'
    embed_file = root / 'modules/gyro_evr/gyroflow_embed.inc'
    gyro, embed = gyro_file.read_bytes(), embed_file.read_bytes()
    if (sha256(gyro).hexdigest(), sha256(embed).hexdigest()) != (GYRO_SHA256, EMBED_SHA256):
        raise ValueError('source hashes differ from the reviewed Z30 pin')
    gyro, embed = (blob.decode('utf-8').splitlines(keepends=True) for blob in (gyro, embed))

    def g(first, last):
        return take('gyro_evr.c', gyro, first, last)

    def e(first, last):
        return take('gyroflow_embed.inc', embed, first, last)

    declarations = (
        g(42, 49) + g(79, 79) + g(115, 246) + g(358, 369)
        + e(10, 10) + e(23, 24) + e(37, 49) + e(53, 54)
        + e(116, 117) + e(132, 134) + e(188, 196) + e(202, 219)
    )
    transition = variant(g(573, 584), '''    /* Product log_open requests only 200 Hz, already implied by logging.
       Derive the target from current owners, not a possibly stale request hint. */
    uint32_t want_gcfg = logging ? GYRO_CFG_200 : gyro_rate(G.mode);
    H.desired_rate = want_gcfg;
    if (H.phase != HOST_READY || G.gcfg != want_gcfg) {
        if (now >= G.setup_at) imu_setup(0, want_gcfg);
        goto out;
    }
    G.req_cfg = 0;''')
    stop = variant(g(564, 567), '''        if (P.dirty && (H.phase != HOST_RESTORE_PENDING || now >= G.setup_at)) {
            if (P.cfg == 0) gz_keep();
            imu_setup(2, 0);
        }''')
    periodic_readback = variant(e(1535, 1536), '''    if (host_verified(host_custom(G.gcfg), pwr, gcfg, f, f1)) return 1;''')
    ring_trace = variant('', '        ring_packet_id[(G.ring_head + N_ASAMP - 1) % N_ASAMP] = g[0];')
    logic = (
        g(255, 271) + g(274, 333) + g(448, 452)
        + variant(g(453, 469), '#include "imu_rate_host_policy.h"')
        + g(470, 481) + e(402, 412) + e(625, 632) + e(1511, 1534)
        + periodic_readback + e(1537, 1542) + e(1571, 1586)
        + g(528, 563) + stop + g(568, 572) + transition
        + g(585, 685) + ring_trace + g(686, 699) + g(1121, 1127)
        + '#endif\n' + host_arm(gyro)
    )
    (temporary / 'z30_state.inc').write_text(declarations, encoding='utf-8')
    (temporary / 'z30_logic.inc').write_text(logic, encoding='utf-8')
    binary = temporary / 'probe'
    for optimization in ('-O0', '-O2'):
        for selected in ('original', 'policy') if suite == 'both' else (suite,):
            print(f'Host C11 {optimization} ({selected})', flush=True)
            define = ['-DIMU_HOST_POLICY'] if selected == 'policy' else []
            subprocess.run(
                ['cc', '-std=c11', optimization, '-Wall', '-Wextra', '-Werror', *define,
                 '-I', str(temporary), '-I', str(fixture.parent), str(fixture), '-o', str(binary)],
                check=True,
            )
            subprocess.run([str(binary)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_tree', type=Path, help='local pinned wonder-lantern-z30 source tree')
    parser.add_argument('--suite', choices=('both', 'original', 'policy'), default='both')
    args = parser.parse_args()
    with TemporaryDirectory(prefix='z6modkit-imu-rate-') as directory:
        try:
            compile_suite(args.source_tree, Path(__file__).with_suffix('.c'), Path(directory), args.suite)
        except ValueError as exc:
            parser.error(str(exc))


if __name__ == '__main__':
    main()
