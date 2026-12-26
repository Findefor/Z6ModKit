"""Read-only stage-35 additions to the unchanged stage-34 GDB observer."""
import inspect

from run_nikon_lifecycle import MOVIE


SITES = {
    # Duplicate #90 addresses here to keep the private capture host standard-library only.
    's35_source': (0x104924f0, 0x10491620),
    's35_helper': (0x1045c4ee, 0x1045b61a),
    's35_ready': (0x1045c35a, 0x1045b486),
    's35_movie': (0x104774b6, 0x104765e2),
    's35_wrap': (0x10325c50, 0x103252dc),
    's35_post': (0x1031624c, 0x103158d8),
    's35_put': (0x1031627a, 0x10315906),
    's35_ack': (0x1031627e, 0x1031590a),
    's35_get': (0x10315624, 0x10314cb0),
    's35_prepare': (0x10320c76, 0x10320302),
    's35_choose': (0x10320c8c, 0x10320318),
    's35_call': (0x10320cae, 0x1032033a),
    's35_number': (0x10319988, 0x10319014),
    's35_four': (0x103199fc, 0x10319088),
    's35_notify': (0x10326ec8, 0x10326554),
    's35_relay': (0x10323dc6, 0x10323452),
    's35_bound': (0x103248ba, 0x10323f46),
    's35_event': (0x103ee5cc, 0x103efcf0),
    's35_enqueue': (0x103eecd4, 0x103f03f8),
    's35_done': (0x103edc40, 0x103ef364),
    's35_code': (0x103edc68, 0x103ef38c),
    's35_change': (0x103e9dbe, 0x103eb4f4),
    's35_ui': (0x10204e3c, 0x10204e3c),
    's35_guard': (0x1020e644, 0x1020e618),
    's35_form': (0x1020e658, 0x1020e62c),
    's35_copy': (0x1020d370, 0x1020d342),
    's35_copied': (0x1020d374, 0x1020d346),
    's35_device': (0x1020ca7a, 0x1020ca76),
    's35_ring': (0x10228aae, 0x10228a06),
    's35_pop': (0x10228b52, 0x10228aaa),
    's35_sender': (0x10489216, 0x10488346),
    's35_upper': (0x1045aafa, 0x10459c26),
    's35_first': (0x1045acb8, 0x10459de4),
    's35_mask': (0x1045b996, 0x1045aac2),
    's35_device_send': (0x1020d37e, 0x1020d350),
    **MOVIE,
    's35_test': (0x102473d2, 0x10247296),
    's35_empty': (0x102473f0, 0x102472b4),
    's35_tail': (0x10247400, 0x102472c4),
    's35_handle': (0x10246ff2, 0x10246eb6),
    's35_reason': (0x10247008, 0x10246ecc),
    's35_request': (0x103f40e6, 0x103f580a),
    's35_check': (0x103f40f8, 0x103f581c),
    's35_result': (0x103f4102, 0x103f5826),
    's35_send': (0x103f410c, 0x103f5830),
    's35_work': (0x103f17d2, 0x103f2ef6),
    's35_admit': (0x103f17e8, 0x103f2f0c),
    's35_select': (0x103f17fe, 0x103f2f22),
    's35_signal': (0x10316284, 0x10315910),
    's35_state': (0x10326e9a, 0x10326526),
    's35_store': (0x103e7c26, 0x103e9372),
    's35_owner': (0x103ed63a, 0x103eed5e),
    's35_receive': (0x1031561c, 0x10314ca8),
}


def observe_stop(state, mem, cpu, snapshot, tag):
    import struct

    def words(ptr, n):
        return list(struct.unpack('<%dI' % n, cpu.read_memory(ptr, 4*n)))

    if not tag.startswith('s35_') and tag not in (
            'key', 'can', 'accepted', 'finished', 'phase', 'movie_edge', 'movie_store',
            'decision', 'dispatch'):
        return
    i = int(snapshot == 0xc296b808)
    r = state['regs']
    state['movie35'] = mem((0xc23e2bbc, 0xc23dff1c)[i], 1)
    tasks = words((0xc2b2a934, 0xc2b27c74)[i], 2)
    state['tasks35'] = [[t, mem(t+8)] if 0xc0000000 <= t < 0xd0000000 else [t, 0] for t in tasks]
    if tag in ('key', 's35_handle', 's35_test'):
        obj = r[5] if tag == 's35_test' else r[0]
        state['obj35'] = [obj, mem(obj+0x108), mem(obj+0x114, 1), mem(obj+0x118)]
        if tag == 'key':
            state['msg35'] = words(r[7], 10)
    if tag == 's35_post':
        state['data35'] = bytes(cpu.read_memory(r[1], r[2])).hex() if r[1] and 0 < r[2] <= 80 else ''
    if tag in ('s35_put', 's35_ack', 's35_signal', 's35_get', 's35_receive', 'phase', 's35_prepare'):
        q = (0xc23d9f14, 0xc23d7274)[i]
        state['queue35'] = words(q, 5)
        if tag != 's35_receive':
            ptr = r[13] if tag in ('s35_put', 's35_ack', 's35_signal') else r[0]
            state['job35'] = bytes(cpu.read_memory(ptr, 0x5c)).hex()
    if tag in ('s35_work', 's35_send', 's35_request', 's35_wrap', 's35_call'):
        state['byte35'] = mem(r[int(tag == 's35_send' or tag == 's35_call')], 1)
    if tag in ('s35_sender', 's35_ready'):
        state['input35'] = mem(r[4]+(12 if tag == 's35_ready' else 0), 1)
    if tag in ('s35_ui', 's35_event', 's35_enqueue', 's35_done', 's35_code'):
        ptr = r[int(tag not in ('s35_done', 's35_code'))]
        if 0xc0000000 <= ptr < 0xd0000000:
            state['payload35'] = mem(ptr, 1)
    if tag in ('s35_copy', 's35_copied', 's35_device', 's35_device_send'):
        ptr = r[int(tag.startswith('s35_device'))]
        if ptr:
            state['record35'] = words(ptr, 17)
    if tag in ('s35_ring', 's35_pop'):
        ring = (0xc23e3344, 0xc23e06a0)[i]
        count, head, last = words(ring+0xb40, 3)
        slot = r[0]-4 if tag == 's35_pop' else ring+36*((head+count) % 80)
        state['ring35'] = [count, head, last, slot, mem(slot), mem(slot+4, 1)]
    if tag in ('movie_store', 's35_form', 's35_request', 's35_wrap', 's35_work', 's35_post',
               's35_source', 's35_movie', 's35_store', 'dispatch', 'key'):
        state['stack35'] = words(r[13], 48)


def install(producer):
    """Call once before producer.main(). Defer new sites until the first accepted REC."""
    if set(SITES) & producer.EXTRA.keys():
        raise ValueError('duplicate STOP observer')
    producer.EXTRA.update(SITES)
    previous = producer.source

    def source():
        code = previous()
        setup = "    for tag, pc in sites.items():"
        marker = "                if self.tag.endswith('_message'):"
        if code.count(setup) != 1 or code.count(marker) != 1:
            raise ValueError('unexpected observer')
        code = code.replace(setup, '    stop_sites = %r\n' % (list(SITES),) +
                            setup + '\n        if tag in stop_sites: continue')
        call = """                if self.tag == 'accepted' and stop_sites:
                    for tag in stop_sites:
                        hook = Observe('*%#x' % sites[tag], gdb.BP_HARDWARE_BREAKPOINT, internal=True)
                        hook.tag = tag
                    stop_sites.clear()
                observe_stop(state, mem, cpu, snapshot, self.tag)
"""
        return inspect.getsource(observe_stop)+'\n'+code.replace(marker, call+marker)

    producer.source = source
