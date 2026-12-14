/* Run the pinned FE + MIPU job and stream timers against the same RAM as
 * the movie IIP. This adapter supplies the scene, FE settings and prior LUT
 * state. W8 addresses, crop and START come from the guest. */
#include "w8_bus.inc"
#include "fe_model.h"
#include "fe_regs.h"
#include <math.h>

typedef struct Expeed6MipuState Expeed6MipuState;
typedef struct { const uint8_t *y, *c; uint32_t w, h, gen; } Expeed6LvDevelop;
static SensorScene s_scene;
static float factor;
static float sensor_exposure_factor(void) { return factor; }
static const char *cluster_tag(void) { return ""; }
#define g_malloc malloc
#define g_free free
#define g_malloc0(n) calloc(1, n)
#define g_new0(type,n) calloc(n, sizeof(type))
static void *g_memdup2(const void *p, size_t n) { return memcpy(malloc(n), p, n); }
#define SCALE_MS 1000000
#define qemu_clock_get_ns(clock) (now * 1000)
#define timer_del(t) ((t)->due = -1)
#define expeed6_fe_frame_ns(as, interval) (interval)
#include "w8_upstream.inc"

static Expeed6MipuState unit;
static AddressSpace bus;
static QEMUTimer job[2], stream[2];
static uint32_t fe[0x2000 / 4];
static unsigned peer_reads;

void w8_init(void (*read)(void *, uint64_t, void *, size_t),
             void (*write)(void *, uint64_t, const void *, size_t),
             uint16_t *scene, unsigned width, unsigned height, unsigned pitch,
             const uint32_t *addresses, const uint16_t *tone, const uint16_t *gain)
{
    for (int i = 0; i < 2; i++) {
        free(unit.dev_job[i]);
        job[i].due = stream[i].due = -1;
    }
    free(unit.lv_y);
    free(unit.lv_c);
    now = peer_reads = 0;
    bus = (MipuMem){NULL, read, write};
    unit = (Expeed6MipuState){.as=&bus, .job_timer={job, job+1},
        .stream_timer={stream, stream+1}, .fe_regs=fe, .keep_develop=true};
    s_mipu_lv = &unit;
    s_scene = (SensorScene){width, height, scene};
    fe[FE_IN_W_REG/4] = fe[FE_RAWB_W_REG/4] = width << 16;
    fe[FE_IN_H_REG/4] = fe[FE_RAWB_H_REG/4] = height << 16;
    fe[FE_DGAIN1_REG/4] = fe[FE_DGAIN2_REG/4] = 4096;
    fe[FE_RAWB_DEPTH_REG/4] = 2;
    fe[FE_OUT2_PITCH_REG/4] = pitch;
    memcpy(fe + FE_OUT2_ADDR0_REG/4, addresses, 4 * sizeof(uint32_t));
    uint32_t *r = unit.regs[0];
    memcpy(r + MIPU_TONE_LUT_R_REG/4, tone, MIPU_TONE_N * 2);
    memcpy(r + MIPU_TONE_LUT_G_REG/4, tone, MIPU_TONE_N * 2);
    memcpy(r + MIPU_TONE_LUT_B_REG/4, tone, MIPU_TONE_N * 2);
    memcpy(r + MIPU_Y2Y_GAIN_TABLE_A_REG/4, gain, MIPU_Y2X_GAIN_N * 2);
}

bool w8_peer(Expeed6LvDevelop *d)
{
    bool have = expeed6_mipu_lv_develop(d);
    peer_reads += have;
    return have;
}

unsigned w8_hits(void) { return peer_reads; }
unsigned w8_generation(void) { return unit.lv_gen; }
unsigned w8_read(unsigned off) { return mipu_read(&unit, off, 4); }
void w8_write(unsigned off, unsigned val) { mipu_write(&unit, off, val, 4); }

/* The bench chooses when to service armed callbacks, not a sensor cadence. */
int w8_fire(int first, float exposure)
{
    QEMUTimer *t = first ? job : stream;
    if (t->due < 0) return -1;
    now = first ? t->due : t->due / 1000;
    t->due = -1;
    factor = exposure;
    if (first) mipu_job_cb0(&unit);
    else mipu_stream_cb0(&unit);
    return unit.streaming[0];
}
