"""Assemble a private synthetic ARM translation unit from independently pinned MIT sources.

No SDK install path or Z7 II call site is linked. The public adapter alone
cannot be used as a camera or firmware image.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from nikon_route47_model import sub

PINS = {
 'capture.c': 'b2fabf4fb16b19de854466d3b07e9a7d09f0af43219cc338558f785c00fad1d7',
 'controls.h': '25aa7f0e636d4793f289c8f9fafb7dd1e2870fb080ea27ddb28d46b0d0efe5f9',
 'record.h': 'b2d007247ef3d912c0c09d90ec0e8469a0ca8e05d49d1da7604823e0d643cf9a',
 'lossless.h': '7dc4f3dfdd0678cf2080863d6c318c3ee6e55f78f29b4dacc986a4e3b9f22827',
}


def region(s, a, b=None):
    start = s.index(a)
    return s[start:s.index(b, start) if b else None]


def source(root):
    def checked(name):
        data = (root/name).read_bytes()
        if sha256(data).hexdigest() != PINS[name]:
            raise ValueError('wrong upstream '+name)
        return data.decode()
    c, keys, card, enc = map(checked, PINS)
    base = Path(__file__).parent
    nef = (base/'nikon_nef48_guest.c').read_text()
    if sha256(nef.encode()).hexdigest() != '9b25404760b960fca059a11e70757ebf104d94953be20d0ebd0908643011ea6d':
        raise ValueError('changed NEF transport')
    service = region(nef, 'static void result(', 'static void finish(')
    service = sub(service,'static void result(', '__attribute__((section(".callback"))) static void result(')
    pending = region(c, '    publish(&last_activity,now);', '\n}\n\nstatic void on_wait')
    # Z6 II profile gate is outside observe(). Never fake a Z7 II table bitmap.
    pending = sub(pending, region(pending,'    if (BYTE(c+0x1508u)', '    const u32 seq='), '')
    pending = sub(pending,'    const u32 seq=WORD(work+8u);','')
    copy_frame = region(enc,'static u32 copy_frame(', '    /* Invalidate only CPU')
    copy_frame = sub(copy_frame, '(u32)frame.data','INPUT')
    copy_frame = sub(copy_frame, '        s->luma=y;\n        s->chroma=uv;', '        return CHANGED;')
    copy_frame += """    if (signature(dst)!=y || signature(dst+PLANE)!=uv) return CHANGED;
    return 0;
}
"""
    capture = region(card,'static void capture_step(', 'static void finish_recording(')
    capture = sub(capture, region(capture,'    if (!load(&range_active)', ' { stop_stream(MODE)'),
                  '    if (!load(&range_active) || !bound())')
    capture = sub(capture,'if (error==OLD_PREVIEW && !n && next<layout->slots) return;',
                  '/* No exclusion of old previews in this experiment. */')
    codec = sub(region(enc,'static u32 encode_frame('), '    return 0;\n}', '    clean(base,p->span);\n    return 0;\n}')
    # Freeze in the completion task, then encode only the frozen request
    # in the card task. Never copy a second time after the slot can move.
    codec = sub(codec, 'u32 error=copy_frame(s);', 'u32 error=s->request==out[57] ? 0 : CHANGED;')
    control = region(keys,'        const u32 state=load(&session);','\n    }\n    claimed_key')
    control = sub(control,'!encoder_pending && !WORD(0xb26b38c8u)', '!encoder_pending && !PHASE')
    fields = region(card, 'static struct part', 'static struct task')
    menu = (base/'nikon_guest_menu.c').read_text().replace('copy(', 'menu_copy(')
    menu = menu.replace('.text.entry','.text.init49')
    menu = 'static int plugin_switch(U desired);\n'+menu
    menu = sub(menu,'    LIVE=(B)desired;', '    if (!plugin_switch(desired)) { event(6,key,old);return 1; }\n    LIVE=(B)desired;')
    parts = {
        'transport': region(nef, 'typedef unsigned U;', 'static U signature(')+service,
        'menu': menu, 'state': region(c,'enum stage', 'static int mapped(')+region(c,'static void stop_stream(', 'static int metadata('),
        'types': region(enc,'struct packet {','static struct z72_buffer'),
        'slot': region(c,'static u32 slot(', 'static int descriptor('),
        'signature': region(c,'static u32 row_signature(', '/* The completion worker'),
        'pending': pending, 'copy': copy_frame, 'encode': codec,
        'fields': fields, 'capture': capture, 'control': control,
        'write': region(card,'static int write_packet(', 'static void begin_recording('),
        'finish': region(card,'static void finish_recording(', 'static void capture_worker('),
        'packet': region(card,'static struct packet *packet_at(', 'static void capture_step('),
    }
    text = (base/'nikon_movie49.c').read_text()
    parts['transport'] = sub(parts['transport'], region(nef,'static void copy(', '/* FHD25'), '')
    for name,value in parts.items():
        text = sub(text,'/*@'+name+'*/',value)
    if '/*@' in text or '0xb1' in text or '0xb2' in text or 'CALL(' in text:
        raise ValueError('unbound Z7 II code')
    return text


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plugin',type=Path)
    print(source(parser.parse_args().plugin))
