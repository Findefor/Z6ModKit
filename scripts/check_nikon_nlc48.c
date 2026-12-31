/* Offline reference for one 1920x1080 Nikon lossless 12-bit stream.
 * Direct, MSB-first bit cursor; no QEMU or ztools dependencies. */
#include <stdint.h>
#include <stddef.h>

static int bits(const uint8_t *p, size_t n, size_t *at, unsigned count) {
    if (*at + count > n * 8) return -1;
    unsigned value = 0;
    while (count--) {
        size_t pos = (*at)++;
        value = (value << 1) | ((p[pos / 8] >> (7 - pos % 8)) & 1);
    }
    return (int)value;
}

int unpack48(const uint8_t *src, size_t size, uint8_t *dest, size_t capacity) {
    /* Category indexed table confirmed independently in both EG masters. */
    static const int code[] = {30,28,12,4,2,0,3,5,13,29,62,126,127};
    static const unsigned width[] = {5,5,4,3,3,2,3,3,4,5,6,7,7};
    if (!src || !dest || !size || size > (6u<<20) || capacity != 3110400) return 1;
    int previous[2][2] = {{512,512},{512,512}};
    size_t at = 0;
    for (unsigned row = 0; row < 1080; row++) {
        int last[2] = {previous[row&1][0], previous[row&1][1]};
        for (int x = 0; x < 1920; x++) {
            int prefix = 0, category = -1;
            for (unsigned length = 1; length <= 7 && category < 0; length++) {
                int bit = bits(src, size, &at, 1);
                if (bit < 0) return 2;
                prefix = prefix * 2 + bit;
                for (int i = 0; i < 13; i++)
                    if (code[i] == prefix && width[i] == length) category = i;
            }
            if (category < 0) return 3;
            int value = bits(src, size, &at, (unsigned)category);
            if (value < 0) return 4;
            if (category && value < (1 << (category-1))) value -= (1 << category)-1;
            int sample = last[x&1] + value;
            if (sample < 0 || sample > 4095) return 5;
            if (x < 2) previous[row&1][x] = sample;
            last[x&1] = sample;
            if (x&1) {
                unsigned pair = (unsigned)last[0] + 4096u*(unsigned)sample;
                *dest++ = pair;
                *dest++ = pair >> 8;
                *dest++ = pair >> 16;
            }
        }
    }
    /* Reject even one trailing byte or nonzero pad bit. */
    return (at+7)/8 != size || bits(src, size, &at, (unsigned)(size*8-at)) != 0;
}
