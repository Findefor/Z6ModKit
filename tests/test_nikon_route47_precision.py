"""Host-only W2 diagnostic. No emulator, firmware or guest files required."""
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / 'work/trees/z6-media-next/Z6ModKit/work/local/virtual/upstream/qemu'
PINS = {
    'mipu_model.c': '382c2c69925c40a2e9d428a23c6be54e34a926e070869a1eac5fd7301c771e72',
    'mipu_model.h': '4ffafea7520580bdf45792e9a0a53afb1f720ff891af01cb69fdde94887389ec',
    'mipu_regs.h': 'd1846802f63d6cacb730c634a8d4aabaa434fc44624b87c634318b6183d38b49',
}

PACK = r"""
#include <assert.h>
#include <stdint.h>
#include <string.h>
#define MIPU_TONE_MAX 32768
#define MIPU_SRC_REGS 0
typedef struct {
    unsigned in_bits, tone_src, matrix_src, rggb_src, x0, y0, w, h, tone_offset;
    int rggb_gain[4], rggb_in_offset[4], rggb_out_offset[4];
    float ycc[9], y2y_gain[1], y2c_gain[1], y2x_gain_weight[1];
} MipuJob;
static float y2x_gain_blend(const float *t, const float *w, float y)
{
    return t[0] * w[0] + 0 * y;
}
#include "nikon_route47_precision.h"
int main(void)
{
    uint8_t bytes[3023];
    uint16_t src[2014];
    for (unsigned i = 0; i < 4096; ++i) {
        uint16_t pair[2] = {i, i ^ 4095};
        assert(route47_pack(bytes, 3, pair, 2));
        unsigned word = bytes[0] + 256*bytes[1] + 65536*bytes[2];
        assert(word % 4096 == i && word / 4096 == (i ^ 4095));
    }
    for (unsigned i = 0; i < 2014; i++) {
        src[i] = (i * 263 + 0xabc) & 4095;
    }
    for (unsigned n = 1920; n <= 2014; n += 94) {
        memset(bytes, 0x55, sizeof(bytes));
        unsigned len = n * 3 / 2;
        assert(route47_pack(bytes+1, len, src, n));
        assert(bytes[0] == 0x55 && bytes[len+1] == 0x55);
        for (unsigned i = 0; i < n; i += 2) {
            unsigned p = 1 + 3*i/2;
            unsigned word = bytes[p] + 256*bytes[p+1] + 65536*bytes[p+2];
            assert(word == src[i] + 4096u*src[i+1]);
        }
        assert(!route47_pack(bytes+1, len-1, src, n));
        assert(!route47_pack(bytes+1, len+1, src, n));
        assert(!route47_pack(bytes+1, len, src, n-1));
        memset(bytes, 0x55, sizeof(bytes));
        src[n-1] = 4096;
        assert(!route47_pack(bytes+1, len, src, n));
        for (unsigned i = 0; i < sizeof(bytes); i++) assert(bytes[i] == 0x55);
        src[n-1] = 0;
    }
    static float tone[3*32769];
    for (unsigned i = 0; i < 3*32769; i++) tone[i] = (i % 32769) / 32768.0f;
    const float matrix[] = {1,0,0, 0,1,0, 0,0,1};
    MipuJob j = {.in_bits=12, .w=2, .h=2, .rggb_gain={256,256,256,256},
                 .ycc={0,1,0, 0,-1,1, 1,-1,0}, .y2y_gain={1}, .y2c_gain={1},
                 .y2x_gain_weight={1}};
    float a[] = {8000,8008}, b[] = {8016,8024};
    uint16_t y[4], c[4];
    assert(route47_pair(&j, tone, matrix, a, b, 0, y, c));
    assert(y[0] == 1001 && y[1] == 1001 && y[2] == 1002 && y[3] == 1002);
    assert(c[0] == 2050 && c[1] == 2047 && c[2] == 2049 && c[3] == 2046);
    assert(!route47_pair(&j, tone, matrix, a, b, 2, y, c));
    j.in_bits = 8;
    assert(!route47_pair(&j, tone, matrix, a, b, 0, y, c));
    j.in_bits = 12;
    j.tone_src = 1;
    assert(!route47_pair(&j, tone, matrix, a, b, 0, y, c));
    j.tone_src = 0;
    b[0] = NAN;
    assert(!route47_pair(&j, tone, matrix, a, b, 0, y, c));
    assert(y[0] == 1001 && c[0] == 2050);
    assert(route47_code(-1) == 0 && route47_code(0.5f) == 1 && route47_code(4096) == 4095);
}
"""

PINNED = r"""
#include <assert.h>
static uint8_t raw[6], legacy[6];
static unsigned reads, writes;
static void read_raw(void *ctx, uint64_t addr, void *dest, size_t count)
{
    assert(count == 3 && addr == 1 + 3*reads && reads < 2);
    memcpy(dest, raw + 3*reads++, count);
}
static void write_old(void *ctx, uint64_t addr, const void *src, size_t count)
{
    assert(count == 2 && addr == 10 + 2*writes && writes < 3);
    memcpy(legacy + 2*writes++, src, count);
}
int main(void)
{
    MipuJob j = {.in_bits=12, .in_addr=1, .in_pitch=3, .w=2, .h=2,
                 .y_addr=10, .c_addr=14, .out_pitch=2,
                 .rggb_gain={256,256,256,256}, .matrix={1024,0,0,0,1024,0,0,0,1024},
                 .ycc={0,1,0, 0,-1,1, 1,-1,0}, .y2x_gain_weight={256,0}};
    uint32_t knots[MIPU_TONE_N];
    tone_knots(knots);
    for (unsigned k = 0; k < 3; k++)
        for (unsigned i = 0; i < MIPU_TONE_N; i++) j.tone[k][i] = 2*knots[i];
    for (unsigned i = 0; i < MIPU_Y2X_GAIN_N; i++)
        j.y2y_gain[0][i] = j.y2c_gain[0][i] = 4096;
    for (unsigned delta = 0; delta < 2; delta++) {
        unsigned top = 1000 + 4096*(1001+delta), bottom = 1003 + 4096*1008;
        for (unsigned k = 0; k < 3; k++) {
            raw[k] = top >> (8*k);
            raw[3+k] = bottom >> (8*k);
        }
        reads = writes = 0;
        assert(!mipu_model_develop(&j, (MipuMem){NULL, read_raw, write_old}));
        assert(reads == 2 && writes == 3);
        assert(legacy[0] == 62 && legacy[4] == 128 && legacy[5] == 128);
        assert(test_y[0] == 1001+delta && test_y[1] == 1001+delta);
        assert(test_y[2] == 1003 && test_y[3] == 1003);
        assert(test_c[0] == 2055-delta && test_c[1] == 2047-delta);
        assert(test_c[2] == 2053 && test_c[3] == 2045);
    }
}
"""


@unittest.skipUnless(shutil.which('cc'), 'C compiler unavailable')
class Route47Precision(unittest.TestCase):
    def run_c(self, source):
        with tempfile.TemporaryDirectory(dir=os.environ.get('Z6_SCRATCH')) as temp:
            binary = Path(temp) / 'probe'
            subprocess.run(['cc', '-std=c11', '-I', ROOT / 'scripts', '-I', MODEL,
                            '-x', 'c', '-', '-lm', '-o', binary],
                           input=source, text=True, check=True)
            subprocess.run([binary], check=True)

    def test_row_answers_and_invalid_inputs(self):
        self.run_c(PACK)

    @unittest.skipUnless(MODEL.is_dir(), 'offline pinned MIPU source unavailable')
    def test_raw_bit_before_byte_collision(self):
        for name, digest in PINS.items():
            self.assertEqual(sha256((MODEL / name).read_bytes()).hexdigest(), digest)
        source = (MODEL / 'mipu_model.c').read_text()
        entry = 'int mipu_model_develop('
        store = '            yrow[2 * qx] ='
        self.assertEqual(source.count(entry), 1)
        self.assertEqual(source.count(store), 1)
        source = source.replace(entry, '#include "nikon_route47_precision.h"\n'
                                'static uint16_t test_y[4], test_c[4];\n' + entry)
        source = source.replace(store, '            if (!route47_pair(j, tone_lin, mat, f0, f1, x, '
                                'test_y, test_c)) abort();\n' + store)
        self.run_c(source + PINNED)
