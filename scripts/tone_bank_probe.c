/* Standalone client of the pinned qemu-expeed MIPU model. Input is local,
 * little-endian: one packed target, followed by complete register images. */
#include "mipu_model.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void check(int ok, const char *expression)
{
    if (!ok) {
        fprintf(stderr, "failed: %s\n", expression);
        exit(EXIT_FAILURE);
    }
}
#define CHECK(test) check((test), #test)

enum { WIDTH = 8, HEIGHT = 4, RAW_PITCH = 16, RAW = 0x1000, Y = 0x2000, C = 0x3000 };

typedef struct {
    unsigned reads, ywrites, cwrites;
    uint8_t raw[HEIGHT * RAW_PITCH], y[HEIGHT * WIDTH], c[HEIGHT * WIDTH / 2];
} Target;

static void read_raw(void *opaque, uint64_t address, void *out, size_t count)
{
    Target *t = opaque;
    CHECK(t->reads < HEIGHT && address == RAW + t->reads * RAW_PITCH && count == RAW_PITCH);
    memcpy(out, t->raw + t->reads * RAW_PITCH, count);
    t->reads++;
}

static void write_plane(void *opaque, uint64_t address, const void *row, size_t count)
{
    Target *t = opaque;
    CHECK(count == WIDTH);
    if (address < C) {
        CHECK(t->ywrites < HEIGHT && address == Y + t->ywrites * WIDTH);
        memcpy(t->y + t->ywrites * WIDTH, row, count);
        t->ywrites++;
    } else {
        CHECK(t->cwrites < HEIGHT / 2 && address == C + t->cwrites * WIDTH);
        memcpy(t->c + t->cwrites * WIDTH, row, count);
        t->cwrites++;
    }
}

int main(void)
{
    Target t = {0};
    MipuMem mem = {&t, read_raw, write_plane};
    MipuJob baseline = {0};
    uint32_t regs[MIPU_MODEL_REGS / sizeof(uint32_t)];
    CHECK(fread(t.raw, 1, sizeof t.raw, stdin) == sizeof t.raw);

    for (unsigned run = 0; run < 5; run++) {
        CHECK(fread(regs, 1, sizeof regs, stdin) == sizeof regs);
        MipuJob job;
        memset(&job, 0, sizeof job);  /* Include padding in the non-tone comparison. */
        mipu_job_from_regs(&job, regs);
        CHECK(job.matrix_src == MIPU_SRC_REGS && job.tone_src == MIPU_SRC_REGS &&
               job.rggb_src == MIPU_SRC_REGS && job.in_bits == 12);
        t.reads = t.ywrites = t.cwrites = 0;
        CHECK(mipu_model_develop(&job, mem) == 0);
        CHECK(t.reads == HEIGHT && t.ywrites == HEIGHT && t.cwrites == HEIGHT / 2);
        memset(job.tone, 0, sizeof job.tone);
        if (run == 0)
            memcpy(&baseline, &job, sizeof job);
        else
            CHECK(memcmp(&baseline, &job, sizeof job) == 0);
        CHECK(fwrite(t.y, 1, sizeof t.y, stdout) == sizeof t.y);
        CHECK(fwrite(t.c, 1, sizeof t.c, stdout) == sizeof t.c);
    }
    CHECK(getchar() == EOF);
    return 0;
}
