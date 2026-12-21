"""Fingerprint and replay one fresh HPD contrast, using the existing DDC fixture."""
import argparse
from hashlib import sha256
import json
import os
import shutil
from pathlib import Path
import sys
from unittest.mock import patch

import run_nikon_ddc as ddc


def checksum(path):
    digest = sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(4 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def capture(build, master, upstream, output, arm, hpd_ms, schedule, factory):
    # The existing launcher separately verifies the untouched master, upstream
    # scripts and flash embedding. This hook only captures the input manifest
    # at the host-side boundary before the actual experiment guest starts.
    prepare = ddc.full.prepare

    def witnessed_prepare(*args):
        drive, *fixture = prepare(*args)
        original_main = drive.main

        def main():
            if Path.cwd().name == 'defaults':
                if factory:
                    # Optional byte-for-byte provisioning reuse. Validate the
                    # digest against a fresh arm's manifest in the comparison.
                    shutil.copyfile(factory, 'factory.bin')
                    return 0
                # This provisioning guest is not part of the measured trace.
                sys.stdout.flush()
                sys.stderr.flush()
                with Path('provision.log').open('wb') as log:
                    stdout, stderr = os.dup(1), os.dup(2)
                    try:
                        os.dup2(log.fileno(), 1)
                        os.dup2(log.fileno(), 2)
                        return original_main()
                    finally:
                        sys.stdout.flush()
                        sys.stderr.flush()
                        os.dup2(stdout, 1)
                        os.dup2(stderr, 2)
                        os.close(stdout)
                        os.close(stderr)
            inputs = [Path('flash.img'), Path('card.img'), Path('../scene.bin'),
                      Path('../defaults/factory.bin'), *sorted(Path('exmcu').glob('*'))]
            manifest = {
                'build': build, 'master': ddc.full.MASTERS[build], 'arm': arm,
                'hpd_ms': hpd_ms, 'schedule': schedule,
                'factory_reused': bool(factory),
                'files': {str(f): checksum(f) for f in inputs},
            }
            Path('../lane-delay-inputs.json').write_text(json.dumps(manifest, indent=2)+'\n')
            return original_main()

        drive.main = main
        return drive, *fixture

    code = build.removeprefix('C').replace('.', '')
    with patch.object(ddc.full, 'prepare', witnessed_prepare), patch.dict(
            os.environ, LAB_LANE=code, LAB_LANE_DELAY=code, LAB_LANE_HPD_MS=str(hpd_ms)):
        config = ddc.launch(build, master, upstream, output, arm, 'record',
                            ddc.request(1, 10, 'off'), observer='state', schedule=schedule)
    print(json.dumps(config, sort_keys=True))
    if config['quit_resets']:
        raise SystemExit('host FAIL: QMP quit reset; check guest closure separately')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', choices=ddc.full.MASTERS)
    for name in ('master', 'upstream', 'output'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('--arm', choices=('late', 'sham'), default='late')
    parser.add_argument('--hpd-ms', type=int, choices=range(21000, 23001),
                        metavar='21000..23000', default=22000)
    parser.add_argument('--schedule', choices=('preview', 'normal'), default='preview')
    parser.add_argument('--factory', type=Path, help='reuse measured provisioning bytes')
    capture(**vars(parser.parse_args()))


if __name__ == '__main__':
    main()
