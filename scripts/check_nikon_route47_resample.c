/* Offline callback probe against the pinned, unmodified stand model.
 * Compile without NDEBUG. No guest or camera access. */
#include "iip_model.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void source(void *state, uint64_t address, void *data, size_t size)
{
    (void)state;
    memset(data, address < 0x90000000 ? 67 : 163, size);
}

static void observe(void *state, uint64_t address, const void *data, size_t size)
{
    unsigned *count = state;
    unsigned plane = address >= 0xb0000000;
    uint64_t start = plane ? 0xb0000000 : 0xa0000000;
    assert(address == start + 2880 * count[plane] && size == 1920);
    for (size_t i = 0; i < size; i++) {
        assert(((const unsigned char *)data)[i] == (plane ? 163 : 67));
    }
    count[plane]++;
}

int main(void)
{
    for (unsigned full = 0; full < 2; ++full) {
        IipImage src = {0x80000000, 0x90000000, 3024, 3024, 2014, 1130, 0};
        IipImage dst = {0xa0000000, 0xb0000000, 2880, 2880, 1920, 1080, full};
        unsigned count[2] = {0};
        MipuMem mem = {count, source, observe};
        int result = iip_model_resample(&src, &dst, mem);
        assert(!result && count[0] == 1080 && count[1] == (full ? 1080 : 540));
        printf("full_c=%u: Y %u C %u rows of 1920, %u bytes\n",
               full, count[0], count[1], 1920 * (count[0] + count[1]));
    }
    return 0;
}
