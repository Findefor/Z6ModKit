/* Host-only client for the hash-pinned MIPU C API. One local register
 * fixture, then one 1920x1080 packed RGGB12 frame. No QEMU instance. */
#include "mipu_model.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { W = 1920, H = 1080, STRIDE = W * 3 / 2,
       SRC = 0x1000000, LUMA = 0x2000000, CHROMA = 0x3000000 };
static unsigned char raw[STRIDE * H], nv12[W * H * 3 / 2];
static size_t in_bytes, y_bytes, c_bytes;
static unsigned pitch = W;

static void require(int ok)
{
    if (!ok) {
        fputs("Unexpected color-bench input, job or transfer\n", stderr);
        exit(EXIT_FAILURE);
    }
}

static void load(void *unused, uint64_t address, void *dest, size_t count)
{
    require(address == SRC + in_bytes && count == STRIDE && in_bytes + count <= sizeof raw);
    memcpy(dest, raw + in_bytes, count);
    in_bytes += count;
}

static void store(void *unused, uint64_t address, const void *src, size_t count)
{
    require(count == W);
    if (address == LUMA + (y_bytes / W) * pitch) {
        require(y_bytes + W <= W * H);
        memcpy(nv12 + y_bytes, src, W);
        y_bytes += W;
    } else {
        require(address == CHROMA + (c_bytes / W) * pitch && c_bytes + W <= W * H / 2);
        memcpy(nv12 + W * H + c_bytes, src, W);
        c_bytes += W;
    }
}

int main(int argc, char **argv)
{
    uint32_t regs[MIPU_MODEL_REGS / sizeof(uint32_t)];
    MipuJob job = {0};
    MipuMem mem = {NULL, load, store};
    if (argc == 2 && !strcmp(argv[1], "--padded")) {
        pitch = 3024;
    } else {
        require(argc == 1);
    }
    require(fread(regs, 1, sizeof regs, stdin) == sizeof regs);
    require(fread(raw, 1, sizeof raw, stdin) == sizeof raw && getchar() == EOF);
    mipu_job_from_regs(&job, regs);
    require(job.matrix_src == MIPU_SRC_REGS && job.tone_src == MIPU_SRC_REGS &&
            job.rggb_src == MIPU_SRC_REGS && job.in_bits == 12 && !job.out_stream);
    require(job.w == W && job.h == H && !job.x0 && !job.y0 &&
            job.in_pitch == STRIDE && job.out_pitch == pitch && job.in_addr == SRC &&
            job.y_addr == LUMA && job.c_addr == CHROMA);
    require(mipu_model_develop(&job, mem) == 0);
    require(in_bytes == sizeof raw && y_bytes == W * H && c_bytes == W * H / 2);
    require(fwrite(nv12, 1, sizeof nv12, stdout) == sizeof nv12);
    return 0;
}
