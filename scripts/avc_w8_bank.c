/* Counterfactual channel-0 stream for the refill experiment only.
 * Reuse the pinned FE, MIPU develop, register decoding, timer and IRQ.
 * Neither this cursor nor either threshold exists in the pinned device.
 * The guest's alternating address stores are observed, never synthesized. */
#include "avc_w8_probe.c"

enum { WIDTH = 4, RAW_VEC = 0x310, Y_VEC = 0x488, C_VEC = 0x498 };
typedef struct {
    uint32_t raw, y, c;
} Entry;

static struct {
    Entry rows[2][WIDTH];
    unsigned cursor, current, dirty[2], ready[2], lead;
    uint64_t scene;
} banks;

/* Read-only observation of the next entry, not a guest register. */
unsigned bank_position(void)
{
    return (banks.current << 8) | banks.cursor;
}

static uint64_t scene_hash(void)
{
    return fe_hash(0xcbf29ce484222325ULL, s_scene.px, (size_t)s_scene.w * s_scene.h * 2);
}

void bank_reset(unsigned lead)
{
    memset(&banks, 0, sizeof(banks));
    banks.lead = lead;
    banks.scene = scene_hash();
}

/* Accumulate an entire vector before accepting the guest's +10 commit.
 * A settings-only commit is NOT another four descriptors. */
int bank_observe(unsigned off, unsigned value)
{
    for (unsigned b = 0; b < 2; ++b) {
        const unsigned base[] = {RAW_VEC + b * 16, Y_VEC + b * 32, C_VEC + b * 32};
        for (unsigned k = 0; k < 3; ++k)
            if (off >= base[k] && off < base[k] + 16)
                banks.dirty[b] |= 1u << (k * WIDTH + (off - base[k]) / 4);
    }
    if (off != 0x10 || value != 1) return 0;
    unsigned b = w8_read(0xfc);
    if (b > 1) return -1;
    unsigned updated = banks.dirty[b];
    banks.dirty[0] = banks.dirty[1] = 0;
    if (!updated) return 0;
    if (updated != 0xfff || banks.ready[b]) return -2;
    for (unsigned i = 0; i < WIDTH; ++i) {
        Entry e = {w8_read(RAW_VEC + b * 16 + 4*i),
                   w8_read(Y_VEC + b * 32 + 4*i),
                   w8_read(C_VEC + b * 32 + 4*i)};
        if (!e.raw || !e.y || !e.c) return -3;
        banks.rows[b][i] = e;
    }
    banks.ready[b] = 1;
    return 1 + b;
}

/* Return zero on starvation: no pixels, IRQ or fabricated fallback. */
int bank_fire(void)
{
    Expeed6MipuState *s = &unit;
    unsigned b = banks.current;
    if (banks.lead > 1 || !s->streaming[0] || s->stream_halt[0] ||
        s->status[0] || s->stream_timer[0]->due < 0) return -1;
    if (!banks.ready[b]) return 0;
    MipuJob j = {0};
    mipu_job_from_regs(&j, s->regs[0]);
    if (j.out_stream || MIPU_GET(s->regs[0], IN_MODE) != 3 || factor != 1.0f) return -2;
    Entry e = banks.rows[b][banks.cursor];
    j.in_addr = e.raw;
    j.y_addr = e.y;
    j.c_addr = e.c;
    now = s->stream_timer[0]->due / 1000;
    s->stream_timer[0]->due = -1;
    /* Input content is independent of gain and the IRQ ordinal. */
    uint64_t key = scene_hash();
    if (key != banks.scene) {
        s->fe_key = 0;
        banks.scene = key;
    }
    bool changed = mipu_fe_produce(s);
    if (!mipu_fe_covers(s, j.in_addr)) return -3;
    int rc = mipu_model_develop(&j, (MipuMem){s->as, mipu_mem_read, mipu_mem_write});
    if (rc) return -4;
    if (changed) mipu_host_develop(s, 0, &j);
    /* Two observationally distinct candidates: consumed last entry vs
     * need-next with one remaining. No host input can set this status. */
    unsigned remaining = WIDTH - ++banks.cursor;
    s->status[0] |= MIPU_ST_FRAME_DONE;
    if (remaining == banks.lead) s->status[0] |= 1u << 10;
    if (!remaining) {
        banks.ready[b] = 0;
        banks.current ^= 1;
        banks.cursor = 0;
    }
    mipu_update(s, 0);
    mipu_stream_arm(s, 0);
    return 1;
}
