"""Generate private widened variants of two pinned GPL model sources.

Keep byte *addresses*, list/descriptor reads and window topology unchanged.
Guest memory supplies the top eight bits. A generation-scoped software
extension supplies bits 1:0 at the *same* offsets. No packed W8 inference.
"""
from hashlib import sha256

MIPU = '382c2c69925c40a2e9d428a23c6be54e34a926e070869a1eac5fd7301c771e72'
IIP = '91489d27bc439b5842f0842f0499cc29b87b918c0ffa033e4186fcaf2df0b105'
DECL = r"""
extern int word_sensor, word_path;
extern unsigned word_quads, word_read_count, word_write_count;
extern uint64_t word_base, word_pitch, word_y, word_c;
extern uint8_t low8[2014*1695], low1[1920*1620];
"""
GLOBALS = r"""
int word_sensor, word_path;
unsigned word_quads, word_read_count, word_write_count;
uint64_t word_base, word_pitch, word_y, word_c;
uint8_t low8[2014*1695], low1[1920*1620];

static uint16_t quantize_word(float x)
{
    return x <= 0 ? 0 : x >= 1023 ? 1023 : (uint16_t)(x + 0.5f);
}
"""
TAP = r"""            if (word_sensor) {
                if (qw != 1007 || qh != 565 || word_quads++ != qy * qw + qx) {
                    abort();
                }
                unsigned dy = 2*qy*2014 + 2*qx, dc = 2014*1130 + qy*2014 + 2*qx;
                uint16_t yy = quantize_word(1023.0f*y);
                uint16_t u = quantize_word(512.0f+1023.0f*cb);
                uint16_t v = quantize_word(512.0f+1023.0f*cr);
                low8[dy] = low8[dy+1] = low8[dy+2014] = low8[dy+2015] = yy & 3;
                low8[dc] = u & 3;
                low8[dc+1] = v & 3;
                yrow[2*qx] = yrow[2*qx+1] = yy >> 2;
                crow[2*qx] = u >> 2;
                crow[2*qx+1] = v >> 2;
                continue;
            }
"""
PIXELS = r"""
/* The pinned model uses EV_HOST logical offsets for private intermediate
 * images. Only owned scratch has a second half. Guest endpoints must match
 * the scoped input window or the actual scheduled output pair. */
static uint8_t *word_scratch(MipuMem m, uint64_t a, size_t n)
{
    IipEval *e = m.opaque;
    unsigned k = (a - EV_HOST) / EV_SLOT;
    size_t off = (a - EV_HOST) % EV_SLOT;
    if (k >= (unsigned)e->nbuf || !e->buf[k].own || off+n > e->buf[k].len) {
        abort();
    }
    return e->buf[k].p + e->buf[k].len + off;
}

static void word_read(MipuMem m, uint64_t a, uint16_t *d, size_t n)
{
    uint8_t b[32768];
    const uint8_t *lo = NULL;
    if (n > sizeof(b)) {
        abort();
    }
    m.read(m.opaque, a, b, n);
    if (word_path && a >= EV_HOST) {
        lo = word_scratch(m, a, n);
    } else if (word_path) {
        uint64_t off = a - word_base;
        if (!word_pitch || off / word_pitch >= 1695 || off % word_pitch + n > 2014) {
            abort();
        }
        lo = low8 + off / word_pitch * 2014 + off % word_pitch;
        word_read_count += n;
    }
    for (size_t i = 0; i < n; i++) {
        d[i] = lo ? ((unsigned)b[i] << 2) | lo[i] : b[i];
    }
}

static void word_write(MipuMem m, uint64_t a, const uint16_t *p, size_t n)
{
    uint8_t b[32768], *lo = NULL;
    if (n > sizeof(b)) {
        abort();
    }
    if (word_path && a >= EV_HOST) {
        lo = word_scratch(m, a, n);
    } else if (word_path && a >= word_y && a - word_y < 1920*1080) {
        if (n != 1920 || a - word_y != word_write_count) {
            abort();
        }
        lo = low1 + word_write_count;
        word_write_count += n;
    } else if (word_path && a >= word_c && a - word_c < 1920*540) {
        if (n != 1920 || 1920*1080 + a - word_c != word_write_count) {
            abort();
        }
        lo = low1 + word_write_count;
        word_write_count += n;
    }
    for (size_t i = 0; i < n; i++) {
        b[i] = word_path ? p[i] >> 2 : p[i];
        if (lo) {
            lo[i] = p[i] & 3;
        }
    }
    m.write(m.opaque, a, b, n);
}
"""
PLANAR = r"""
static void word_planar(const uint8_t *high, uint16_t *out)
{
    if (word_quads != 1007*565 || word_write_count != 1920*1620 || word_read_count != 5343106) {
        abort();
    }
    for (unsigned i = 0; i < 1920*1620; i++) {
        unsigned j = i < 2073600 ? i : 2073600 + (i&1)*518400 + (i-2073600)/2;
        out[j] = ((unsigned)high[i] << 2) | low1[i];
    }
}
"""


def pinned(source, expected):
    if sha256(source).hexdigest() != expected:
        raise ValueError('different upstream pixel model')
    return source.decode()


def widen_mipu(source):
    text = pinned(source, MIPU)
    site = '            yrow[2 * qx] = yrow[2 * qx + 1] = clamp8(255.0f * y);'
    return text.replace('int mipu_model_develop(', GLOBALS+'\nint mipu_model_develop(').replace(site, TAP+site)


def widen_iip(source):
    text = pinned(source, IIP)
    i = text.index('static void resample_plane(')
    j = text.index('static const uint8_t block_owner')
    # Widen only pixel rows/accumulators. No changes to geometry or interpolation.
    p = text[i:j].replace('uint8_t', 'uint16_t').replace('uint16_t *xin', 'uint8_t *xin')
    for size in ('(size_t)sw * bpu', '(size_t)dw * bpu', 'dst->w'):
        p = p.replace('malloc('+size+')', 'malloc(2 * '+size+')')
    p = p.replace('realloc(b->p, b->w', 'realloc(b->p, 2 * b->w')
    p = p.replace('realloc(row, (size_t)tw * 2)', 'realloc(row, (size_t)tw * 4)')
    p = p.replace('memset(row, 128, dst->w);',
                  'for (unsigned k = 0; k < dst->w; k++) { row[k] = word_path ? 512 : 128; }')
    p = p.replace('? 128 :', '? (word_path ? 512 : 128) :')
    p = p.replace('mem.read(mem.opaque, sa +', 'word_read(mem, sa +')
    p = p.replace('mem.write(mem.opaque,', 'word_write(mem,')
    p = p.replace('uint32_t *acc', 'uint64_t *acc').replace('dw * bpu, sizeof(uint32_t)',
                                                          'dw * bpu, sizeof(uint64_t)')
    p = p.replace('dw * bpu * sizeof(uint32_t)', 'dw * bpu * sizeof(uint64_t)')
    decl = ('static void word_read(MipuMem, uint64_t, uint16_t *, size_t);\n'
            'static void word_write(MipuMem, uint64_t, const uint16_t *, size_t);\n')
    rest = text[j:].replace('p ? p : calloc(1, len)', 'p ? p : calloc(word_path ? 2 : 1, len)')
    return text[:i]+DECL+decl+p+rest+PIXELS
