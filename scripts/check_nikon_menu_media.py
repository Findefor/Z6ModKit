"""Offline baseline AVC verification for one to three clips of a single guest boot.

The caller supplies independently verified registration, choice, boot and clip
boundaries. RAW, W1 and journal ordinals span the boot; encoder inputs restart
at zero. No clip's file or image credit depends on the next clip succeeding.
"""
from fractions import Fraction
from pathlib import Path

import check_nikon_session as session
import check_nikon_session_media as media
from check_nikon_session_media import direct, display, fidelity, mov, prod, require


INPUTS = ('aux', 'second', 'third')


def check_card(folder, cfg, clips):
    """Walk both FAT copies once. Reject extra entries, loops and shared clusters."""
    require(type(clips) is int and 1 <= clips <= len(INPUTS), 'invalid clip count')
    names = [f'DSC_{i:04d}.MOV' for i in range(1, clips+1)]
    require({p.name for p in folder.glob('*.MOV')} == set(names) ==
            {name for name in cfg['final'] if name.endswith('.MOV')}, 'wrong MOV set')
    card = folder/'card.img'
    with card.open('rb') as image:
        def read(offset, length):
            image.seek(offset)
            data = image.read(length)
            require(len(data) == length, 'short FAT read')
            return data

        def word(data, offset, length=4):
            return int.from_bytes(data[offset:offset+length], 'little')

        mbr = read(0, 512)
        base = word(mbr, 454)*512
        require(base == 4194304 and mbr[510:] == b'\x55\xaa', 'wrong partition')
        boot = read(base, 512)
        cluster = 512*boot[13]
        start = base + 512*word(boot, 14, 2)
        span = 512*word(boot, 36)
        require(word(boot, 11, 2) == 512 and boot[16] == 2 and cluster
                and 0 < span < 16*1024**2, 'wrong FAT geometry')
        fat = read(start, span)
        require(fat == read(start+span, span), 'different FAT copies')
        data = start + 2*span
        used = set()

        def chain(number):
            while number < 0xffffff8:
                require(2 <= number < span//4 and number not in used, 'invalid or shared FAT cluster')
                used.add(number)
                yield read(data+(number-2)*cluster, cluster)
                number = word(fat, 4*number) & 0xfffffff

        def directory(number):
            entries = {}
            for block in chain(number):
                for offset in range(0, cluster, 32):
                    row = block[offset:offset+32]
                    if not row[0]:
                        return entries
                    if row[0] != 0xe5 and not row[11] & 8:
                        require(row[:11] not in entries, 'duplicate FAT entry')
                        entries[row[:11]] = row
            return entries

        def first(row):
            return word(row, 26, 2) | (word(row, 20, 2) << 16)

        entries = directory(word(boot, 44))
        for name in (b'DCIM       ', b'100NZ6_2   '):
            require(name in entries and entries[name][11] & 16, 'missing FAT directory')
            entries = directory(first(entries[name]))
        keys = [name.replace('.', '').encode('ascii') for name in names]
        require({key for key in entries if key.endswith(b'MOV')} == set(keys), 'wrong FAT MOV set')
        for ordinal, (key, name) in enumerate(zip(keys, names), 1):
            row = entries[key]
            movie = folder/name
            length = word(row, 28)
            require(not row[11] & 16 and length == movie.stat().st_size and length > 0
                    and session.phase.digest(movie) == cfg['final'][name], 'wrong guest MOV')
            with movie.open('rb') as stream:
                for block in chain(first(row)):
                    size = min(length, cluster)
                    require(size and stream.read(size) == block[:size], 'wrong FAT movie bytes')
                    length -= size
                require(not length, 'short FAT movie')
            if ordinal < 3:
                media.check_card(card, movie, ordinal=ordinal)
    require(len({cfg['final'][name] for name in names}) == clips, 'duplicated MOV')


def provenance(sources, times, reg, enabled):
    """A hidden IDR can feed visible skips; a stale W1 is never a fresh source."""
    expected = 'nlog' if enabled else 'off'
    old, unknown, visible = [], [], set()
    for source in sources:
        sample = source['index']+1
        if source.get('w1') is not None and source['w1'] < reg['f1']:
            old.append(dict(sample=sample, shown=source['shown'], w1=source['w1'],
                            dev=source['dev'], load=source['load']))
        elif not source['verified']:
            unknown.append(sample)
        else:
            require(source['profile'] == expected and reg['publish'] < source['raw_ns']
                    and times['start'] < source['raw_ns'] <= source['w1'] < source['load']
                    < min(times['key'], reg['release']), 'foreign or late source')
            if source['shown']:
                visible.add(source['raw'])
    return dict(visible_sources=sorted(visible), source='PASS' if visible else 'BLOCKED',
                purity='FAIL' if old else 'BLOCKED' if unknown or not sources else 'PASS',
                old_w1=old, unresolved=unknown)


def pictures(folder, cfg, model, scene, lines, history, traffic, records, reg, seal, proof, inputs):
    jobs, writes, reads, _ = traffic
    current, old = {}, []
    aux = folder/'aux'
    for k, record in records.items():
        consumed = record['consumed']
        if not consumed:
            continue
        dev = consumed['dev']
        if consumed['ns'] < reg['f1']:
            frame = (inputs/f'input-{k}.bin').read_bytes()
            require(frame == (aux/f'w1-{dev}.bin').read_bytes(), 'wrong stale W1 bytes')
            old.append(dict(index=k, verified=False, boot=seal, raw=None, digest=session.digest(frame),
                            load=reads[k]['time'], packet=record['packet'], w1=consumed['ns'],
                            dev=dev, status='old_w1', previous_fe=consumed['fe']))
        else:
            current[k] = record
    if current:
        old.extend(session.pictures(aux, cfg, model, scene, lines, jobs, writes, reads, current,
                                    reg, seal, proof, inputs, history, writer_limit=None))
    return old


def publication(path, cfg, lines, times, reads, nals, sources, inputs, report):
    """Reuse the historical trace, VCL, edit, decode and PCM checks for every ordinal."""
    closing = prod.life.close_times(lines, cfg['build'], times['stop'])
    taps, loads = media.trace(lines, nals, False)
    require(set(reads) == set(loads), 'missing or extra encoder read')
    for i, read in reads.items():
        ns = nals[i][0]
        require(read['time'] == ns and taps[i][3:6] == [str(read['slot']), *read['pair']]
                and loads[i] == ['PX', str(ns//10**6), 'read', str(i), str(read['slot']),
                                 *read['pair'], '0', '0', *read['planes']], 'not an actual PX read')
    data = path.read_bytes()
    video, audio = report['video'], report['audio']
    count = video['sample_count']
    require(0 < count <= len(nals) and video['timescale'] == 30000
            and report['sha256'] == cfg['final'][path.name]
            and times['start'] < nals[0][0] <= nals[-1][0] < closing['fs_close'], 'invalid publication')
    timeline = media.publication(data, video, reads, nals, False)
    ctts = media.timing(data, video)
    for t, s in zip(timeline, video['samples']):
        t.update(ctts=s['offset'], stored_pts=s['pts'], stored_presented=s['presented'],
                 edited_pts=int(s['zero_extended_edited_pts']) if t['presented'] else None)
    bound = direct.inputs(inputs, lines, timeline, reads, sources, times)
    coded = media.decoded(path, timeline, bound, True)
    shown = media.decoded(path, timeline, bound, False)
    visible = display.visible(timeline, bound)
    visible.update(media.shown_pairs(timeline, bound))
    payload = mov.one(mov.boxes(data), 'mdat')
    pcm = direct.pcm(path, data, report)
    delta = Fraction(audio['sample_count']) - Fraction(count*1001*48000, 30000)
    movie_time = Fraction(report['movie_duration'], report['movie_timescale'])
    clock = not delta and movie_time == Fraction(count*1001, 30000)
    summary = dict(status='PASS', sha256=report['sha256'], bytes=len(data), coded=count,
                   presented=len(shown), distinct_idrs=len({s['digest'] for s in bound}),
                   pcm_frames=audio['sample_count'], pcm_delta_frames=str(delta), pcm_sha256=pcm,
                   clock='PASS' if clock else 'FAIL', movie_time=str(movie_time), scene_sync='UNVERIFIED',
                   mdat_sha256=fidelity.digest(data[payload.body:payload.end]), edit=video['elst'],
                   edited_out=video['edited_out_indices'], ctts=ctts, stss=video['sync'],
                   idrs=[s['index']+1 for s in bound], coded_counts=direct.counts(timeline, bound, coded),
                   shown_counts=direct.counts([t for t in timeline if t['presented']], bound, shown))
    return dict(media=summary, closing=closing, visible=visible, sources=bound, timeline=timeline,
                movement=media.movement(timeline, bound, reads), host='PASS',
                unpublished=[[k, r['time'], r['generation']] for k, r in reads.items() if k >= count])


def compare_m1(clip, baseline):
    """Compare visible IDR sources at equal accepted START-to-key duration.

    The historical argument is the full verified M1 report, not a second
    observation. A visible IDR counts at its actual input read, even when
    its first presentation is a skip. Do not equate this with playback time.
    """
    build = clip['build']
    require(build in ('C1.70', 'C1.62') and baseline['build'] == build
            and baseline['name'] == build[1:].replace('.', '')+'M1'
            and baseline['host'] == 'PASS', 'foreign M1 control')
    control, = baseline['clips']
    require(control['color']['profile'] == 'nlog', 'not an M1 profile')
    if clip['media']['status'] != 'PASS' or control['media']['status'] != 'PASS':
        return dict(status='BLOCKED', reason='no closed movie')
    duration = min(c['times']['key']-c['times']['start'] for c in (clip, control))
    require(duration > 0, 'empty common interval')

    def eligible(record):
        start = record['times']['start']
        sources = record['sources']
        require([s['index']+1 for s in sources] == record['media']['idrs'], 'wrong IDR set')
        shown = [t['source_read'] for t in record['timeline'] if t['presented']]
        require(len(shown) == record['media']['presented']
                and all(s['shown'] == shown.count(s['index']+1) for s in sources), 'wrong presentations')
        reads = [s for s in sources if s['shown'] and start < s['load'] < start+duration]
        verified = [s for s in reads if s['verified']]
        require(all(start < s['raw_ns'] <= s['w1'] < s['load']
                    and s['profile'] == record['color']['profile'] for s in verified), 'foreign source')
        raws = sorted({s['raw'] for s in verified})
        return dict(count=len(raws), raws=raws, idrs=[s['index']+1 for s in verified],
                    unknown_idrs=[s['index']+1 for s in reads if not s['verified']],
                    presentations=sum(s['shown'] for s in verified),
                    movie=record['media']['sha256'], profile=record['color']['profile'])

    current, reference = eligible(clip), eligible(control)
    return dict(status='PASS', interval_ns=duration, basis='visible IDR loads after accepted START',
                clip=current, m1=reference, difference=current['count']-reference['count'])


def guard_limit(rows):
    # A rejected last offer can follow release. Bound even that guard
    # by the observed phase-6 exit, not the old 48 s trial length.
    phase, = [r for r in rows if r['tag'] == 'phase' and r['phase'] == 6]
    return phase['t']


def analyze_clip(folder, cfg, lines, rows, events, times, image, model, scene, seal, ordinal,
                 history, traffic, clips, *, reg, enabled):
    """Validate a section after the caller has bound its user action, graph and REC interval."""
    if not __debug__:
        raise RuntimeError('run with assertions enabled')
    folder = Path(folder)
    build = cfg['build']
    require(build in ('C1.70', 'C1.62') and type(enabled) is bool and type(ordinal) is int
            and type(clips) is int and 1 <= ordinal <= len(INPUTS) and 0 <= clips <= len(INPUTS)
            and ordinal <= clips+1, 'wrong build, choice or ordinal')
    require(display.ddc.host_status(cfg) == 'PASS', 'incomplete host termination')
    jobs, writes, reads, nals = traffic
    session.audit.stable_inputs(history, writes, reads)
    current = {k: v for k, v in jobs.items() if ordinal == 1 or v['time'] >= reg['f1']}
    require(current and times['start'] < times['key'] <= times['stop'], 'missing jobs or REC interval')
    inputs = folder/INPUTS[ordinal-1]
    path = folder/f'DSC_{ordinal:04d}.MOV'
    records = {}
    if ordinal <= clips:
        check_card(folder, cfg, clips)
        report = mov.inspect_movie(path)
        count = report['video']['sample_count']
        seq = [r for r in rows if r['t'] >= reg['f1']]
        records, worker = session.drain_deliveries(
            seq, lines, build, events, times, jobs, writes, reads, nals, count,
            menu_word=0x10001 if enabled else 1, end_ns=guard_limit(rows))
    else:
        require(not path.exists() and path.name not in cfg['final'], 'unexpected unclosed MOV')
        taps, loads = media.trace(lines, nals, False)
        require(set(reads) == set(loads), 'unbound encoder read')
    active = {v['raw'] for v in current.values()}
    used = [reads[k]['generation'] for k in (records or reads) if reads[k]['generation'] in active]
    # Even a clip with no attributable IDR must independently check the live profile.
    witnesses = used or [v['raw'] for v in current.values() if v['stores']]
    proof = session.color_proof(lines, rows, build, image, enabled, current, folder/'aux', reg,
                                witnesses, complete=False, menu=True)
    if not used:
        proof['used'] = {}
    result = dict(build=build, registration=reg, times=times, color=proof)
    if ordinal > clips:
        result.update(media=dict(status='BLOCKED', emitted=len(nals), taps=len(taps), loads=len(loads),
                                 reason='no closed guest MOV'), source='BLOCKED', purity='BLOCKED')
        return result
    sources = pictures(folder, cfg, model, scene, lines, history, traffic, records, reg, seal, proof, inputs)
    result.update(publication(path, cfg, lines, times, reads, nals, sources, inputs, report))
    result.update(provenance(result['sources'], times, reg, enabled))
    result.update(worker=worker, credit=session.prior.credit(result['sources'], reg, seal))
    return result
