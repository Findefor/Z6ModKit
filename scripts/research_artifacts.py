"""Retain selected measurements, or materialize an independently sealed auxiliary set."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat

AUX = re.compile(r'(w1|input|regs|rows)-[0-9]+\.bin')
SCENE = '6be9a2c779b0598794ea661b47e2eabbd503da74bd46c111f2755893886c0d81'


def fingerprint(path, dest=None):
    """Stream without following links. Never overwrite an existing destination."""
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, 'st_flags', 0) & 0x40000000:
        raise ValueError(f'not a local regular file: {path}')
    h = hashlib.sha256()
    size = 0
    with path.open('rb') as src:
        if not os.path.samestat(info, os.fstat(src.fileno())):
            raise ValueError('file replaced during open')
        for chunk in iter(lambda: src.read(1 << 20), b''):
            if dest is not None:
                dest.write(chunk)
            h.update(chunk)
            size += len(chunk)
    after = path.lstat()
    if (not os.path.samestat(info, after) or info.st_mtime_ns != after.st_mtime_ns
            or info.st_size != size or size != after.st_size):
        raise ValueError('measurement changed during collection')
    return [size, h.hexdigest()]


def canonical_scene(destination):
    from run_w8_full_movie import scene
    scene(destination)  # existing deterministic generator, exclusive create
    if fingerprint(destination) != [48997136, SCENE]:
        raise ValueError('scene generator drift')


def inventory(directory):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('expected a local directory')
    return {f.name: fingerprint(f) for f in sorted(directory.iterdir()) if AUX.fullmatch(f.name)}


def collect(directory, output, targets=(), full=None):
    """Sidecar only: never replace or discard replay/, logs or original observations."""
    if full is not None and (not full.strip() or targets):
        raise ValueError('invalid full capture')
    manifest = inventory(directory)
    selected = set(manifest if full else targets)
    if not manifest or any(size == 0 for size, _ in manifest.values()) or selected - manifest.keys():
        raise ValueError('missing measurements or requested target')
    output.mkdir()
    for name in sorted(selected):
        copy_verified(directory / name, output / name, manifest[name])
    with (output / 'auxiliary.json').open('x') as out:
        json.dump(manifest, out, sort_keys=True, separators=(',', ':'))
    return dict(observed=len(manifest), saved=len(selected), reason=full)


def copy_verified(src, dest, expected):
    with dest.open('xb') as out:
        actual = fingerprint(src, out)
    if actual != expected or fingerprint(dest) != expected:
        raise ValueError(f'not identical: {dest.name}')


def distinct(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate auxiliary key')
        result[key] = value
    return result


def restore(manifest_path, sources, output):
    """Recreate files, NOT the experiment. Require recorded sizes, SHA-256 and exact names."""
    manifest = json.loads(manifest_path.read_text(), object_pairs_hook=distinct)
    if not isinstance(manifest, dict) or not manifest:
        raise ValueError('missing auxiliary manifest')
    for name, pair in manifest.items():
        if not (AUX.fullmatch(name) and isinstance(pair, list) and len(pair) == 2
                and type(pair[0]) is int and pair[0] > 0 and isinstance(pair[1], str)
                and re.fullmatch('[a-f0-9]{64}', pair[1])):
            raise ValueError('invalid auxiliary entry')
    by_content = {}
    for source in sources:
        for name, pair in inventory(source).items():
            # The PID in a row filename may change; a data type may not.
            by_content.setdefault((AUX.fullmatch(name)[1], *pair), source / name)
    matched = {}
    for name, pair in manifest.items():
        key = (AUX.fullmatch(name)[1], *pair)
        if key not in by_content:
            raise ValueError(f'BLOCKED: no matching measurement for {name}')
        matched[name] = by_content[key]
    output.mkdir()
    for name, src in matched.items():
        copy_verified(src, output / name, manifest[name])
    if inventory(output) != manifest:
        raise ValueError('incomplete restoration')
    return dict(restored=len(matched), sources=[str(p) for p in sources],
                manifest_sha256=fingerprint(manifest_path)[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    commands.add_parser('scene').add_argument('output', type=Path)
    capture = commands.add_parser('collect')
    capture.add_argument('source', type=Path)
    capture.add_argument('output', type=Path)
    replay = commands.add_parser('restore')
    replay.add_argument('manifest', type=Path)
    replay.add_argument('output', type=Path)
    replay.add_argument('sources', type=Path, nargs='+')
    opts = parser.parse_args()
    if opts.mode == 'collect':
        result = collect(opts.source, opts.output, json.loads(os.getenv('Z6_TARGETS', '[]')),
                         os.getenv('Z6_FULL_REASON') or None)
    elif opts.mode == 'restore':
        result = restore(opts.manifest, opts.sources, opts.output)
    else:
        canonical_scene(opts.output)
        result = dict(sha256=SCENE)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
