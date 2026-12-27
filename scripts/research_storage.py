"""Host-side admission and retention for offline jobs. No guest or Docker dependency."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from research_artifacts import AUX

GIB = 1 << 30
RESERVE = 30 * GIB


def shared_work():
    """Linked worktrees must not each assume they have a separate free disk."""
    git_dir = subprocess.check_output(
        ['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'], text=True)
    return Path(git_dir.strip()).parent / 'work'


def free(root):
    return shutil.disk_usage(root).free


def locked_file(path):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    fp = os.fdopen(fd, 'r+')
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid():
        fp.close()
        raise ValueError('unsafe budget slot')
    return fp


@contextmanager
def reserve(root, peak):
    """Reusable advisory slots. The child inherits its lease even if the host wrapper dies."""
    if type(peak) is not int or peak <= 0:
        raise ValueError('a positive peak in bytes is required')
    root.mkdir(exist_ok=True, mode=0o700)
    if root.is_symlink():
        raise ValueError('budget directory is a link')
    slot = None
    try:
        with locked_file(root / 'gate.lock') as gate:
            fcntl.flock(gate, fcntl.LOCK_EX)
            total = 0
            for path in sorted(root.glob('*.lease')):
                with locked_file(path) as other:
                    try:
                        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        size = int(other.read())
                        if size <= 0:
                            raise ValueError('invalid reservation')
                        total += size
                        continue
                    if slot is None:
                        slot = os.fdopen(os.dup(other.fileno()), 'r+')
            available = free(root)
            if available < RESERVE + total + peak:
                raise RuntimeError(f'BLOCKED: available={available}, floor={RESERVE}, '
                                   f'active={total}, requested={peak}')
            if slot is None:
                slot = tempfile.NamedTemporaryFile(mode='w+', dir=root, suffix='.lease',
                                                   delete=False)
                fcntl.flock(slot, fcntl.LOCK_EX)
            slot.seek(0)
            slot.truncate()
            slot.write(str(peak))
            slot.flush()
        yield slot.fileno()
    finally:
        if slot is not None:
            slot.close()


def usage(directory):
    """Path count and allocated data blocks. Hard links once, APFS clones may overlap."""
    seen = set()
    count = size = 0
    for base, dirs, names in os.walk(directory, onerror=raise_error):
        for name in names:
            s = (Path(base) / name).lstat()
            if stat.S_ISREG(s.st_mode):
                count += 1
                key = (s.st_dev, s.st_ino)
                if key not in seen:
                    size += s.st_blocks * 512
                    seen.add(key)
    return count, size


def raise_error(error):
    raise error


def run(work, stage, peak, command, accept=None, targets=(), full=None):
    if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', stage) or not command
            or work.is_symlink() or (work / stage).is_symlink()):
        raise ValueError('provide one stage name and a command')
    if full is not None and (not full.strip() or targets):
        raise ValueError('full capture needs a reason and no targets')
    if any(not AUX.fullmatch(name) for name in targets):
        raise ValueError('name exact auxiliary targets')
    work.mkdir(exist_ok=True)
    directory = work / stage
    directory.mkdir(exist_ok=True)
    budget = work / '.storage'
    if directory.stat().st_dev != work.stat().st_dev:
        raise ValueError('stage on a different filesystem')
    with reserve(budget, peak) as lease:
        n, size = usage(directory)
        start = free(work)
        scratch = Path(tempfile.mkdtemp(prefix='scratch-', dir=directory))
        identity = scratch.stat()
        mode = 'full' if full else ('target' if targets else 'minimal')
        env = dict(os.environ, Z6_SCRATCH=str(scratch), Z6_STAGE=str(directory),
                   Z6_CAPTURE=mode, Z6_TARGETS=json.dumps(targets), Z6_FULL_REASON=full or '')
        if mode != 'full':
            for key in ('LAB_ROWS', 'LAB_W1', 'LAB_INPUTS', 'LAB_BYTES', 'LAB_ROW_PC'):
                env.pop(key, None)
        report = dict(stage=stage, peak=peak, mode=mode, targets=targets, reason=full,
                      time=int(time.time()), accepted=False, scratch=scratch.name)
        try:
            subprocess.run(command, env=env, check=True, pass_fds=(lease,))
            if accept:
                subprocess.run(accept, env=env, check=True, pass_fds=(lease,))
                if (directory.is_symlink() or scratch.is_symlink()
                        or not os.path.samestat(identity, scratch.lstat())):
                    raise RuntimeError('scratch directory replaced')
                # Only a newly created, explicitly disposable workspace. Never stage outputs.
                shutil.rmtree(scratch)
                report.update(accepted=True, scratch=None)
        finally:
            after, blocks = usage(directory)
            report.update(files_delta=after-n, allocated_delta=blocks-size,
                          host_used_delta=start-free(work), free_after=free(work))
            line = json.dumps(report, sort_keys=True)
            print(line, file=sys.stderr, flush=True)
            with locked_file(budget / 'stages.jsonl') as log:
                fcntl.flock(log, fcntl.LOCK_EX)
                log.seek(0, os.SEEK_END)
                print(line, file=log)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', required=True)
    parser.add_argument('--peak-gib', type=int, required=True)
    collect = parser.add_mutually_exclusive_group()
    collect.add_argument('--target', action='append', default=[])
    collect.add_argument('--full', metavar='REASON')
    parser.add_argument('--accept', nargs='+', help='separate verifier argv for disposable scratch')
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.command[:1] != ['--']:
        parser.error('separate the producer command with --')
    run(shared_work(), args.stage, args.peak_gib * GIB, args.command[1:],
        args.accept, args.target, args.full)


if __name__ == '__main__':
    main()
