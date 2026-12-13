/* Host-only bus and clock for check_imu_rate.py; no device access. */
#include <assert.h>
#include <inttypes.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define EVR_PRODUCT 1
struct z30_module_api { uint32_t (*get_property)(uint32_t); };
#include "z30_state.inc"

enum { CAPACITY = 1024, SEED = 1000, TICK_US = 20000 };
struct observation { uint64_t captured; unsigned period, reads; };
static struct observation observations[CAPACITY];
static unsigned generated, queued, rejected, reject_reg, flushes, dropped;
static unsigned attempts[256], reads[256];
enum fault_kind { NO_FAULT, FAIL_WRITE, IGNORE_WRITE, FAIL_READ };
struct injection { enum fault_kind kind; uint8_t reg; unsigned call, hits; };
static struct injection injections[2];
static uint16_t fifo[CAPACITY];
static uint8_t sensor[256];
static const uint8_t persistent[] = {R_GCFG, R_FIFO_CFG1, R_FIFO_CFG, R_PWR};
static const uint8_t stock[] = {0x06, 0x01, 0x00, 0x03};
static uint64_t now_us, next_sample;
static int recording;
static uint32_t choice;
static uintptr_t model_evr_hook, model_imu_hook;
static volatile uint32_t model_stage[3];
static uint32_t model_root[12];
static uint64_t model_pool[(POOL_BYTES + 7) / 8];
static struct lstate log_state;
static struct raw raw_log[LOG_BUF / RAW_BYTES];
#ifdef IMU_HOST_POLICY
/* Side trace; the original e-VR angle-ring format has no raw packet IDs. */
static uint16_t ring_packet_id[N_ASAMP];
#endif

static unsigned physical_period(void)
{
    if ((sensor[R_PWR] & 0x0c) != 0x0c) return 0;
    switch (sensor[R_GCFG]) {
    case GYRO_CFG_100: return 10000;
    case GYRO_CFG_200: return 5000;
    default: return 0; /* The fixture only emits the two tested custom modes. */
    }
}

static void advance_clock(uint64_t target)
{
    assert(target >= now_us);
    if (next_sample) {
        unsigned period = physical_period();
        assert(period);
        while (next_sample <= target) {
            if (sensor[R_FIFO_CFG1] == 2 && sensor[R_FIFO_CFG] == 0x40) {
                assert(generated < CAPACITY && queued < CAPACITY);
                fifo[queued++] = SEED + generated;
                observations[generated++] = (struct observation){next_sample, period, 0};
            }
            next_sample += period;
        }
    }
    now_us = target;
}

static int32_t mock_bus(uint32_t bus) { assert(bus == 1); return 0; }

static enum fault_kind fault_at(uint8_t reg, unsigned call, int write)
{
    for (unsigned i = 0; i < sizeof injections / sizeof *injections; i++) {
        struct injection *fault = &injections[i];
        if (fault->kind && fault->reg == reg && fault->call == call &&
            write == (fault->kind != FAIL_READ)) {
            fault->hits++;
            return fault->kind;
        }
    }
    return NO_FAULT;
}

static int32_t mock_transfer(uint32_t bus, void *argument)
{
    struct xfer *x = argument;
    assert(bus == 1 && x->op == 1 && x->addr == IMU_ADDR);
    uint8_t reg = x->tx[0];
    if (x->tx_len == 2) {
        assert(x->rx_len == 0 && P.dirty == 1);
        enum fault_kind fault = fault_at(reg, ++attempts[reg], 1);
        if (reg == reject_reg || fault == FAIL_WRITE) {
            rejected++;
            reject_reg = 0;
            return -1;
        }
        if (fault == IGNORE_WRITE) return 0;
        if (reg == R_SPR) {
            assert(x->tx[1] == 2);
            flushes++;
            dropped += queued;
            queued = 0;
        } else {
            unsigned before = physical_period();
            sensor[reg] = x->tx[1];
            unsigned after = physical_period();
            if (before != after) next_sample = after ? now_us + after : 0;
        }
        return 0;
    }

    assert(x->tx_len == 1);
    if (fault_at(reg, ++reads[reg], 0) == FAIL_READ) return -1;
    if (reg == R_FIFO_COUNT) {
        assert(x->rx_len == 2);
        x->rx[0] = (uint8_t)(8 * queued);
        x->rx[1] = (uint8_t)((8 * queued) >> 8);
    } else if (reg == R_FIFO_DATA) {
        unsigned packets = x->rx_len / 8;
        assert(packets && x->rx_len == packets * 8 && packets <= queued);
        for (unsigned i = 0; i < packets; i++) {
            uint16_t id = fifo[i];
            uint8_t packet[8] = {0x20, (uint8_t)id, (uint8_t)(id >> 8), 0, 0, 0, 0, 0};
            memcpy(x->rx + i * 8, packet, sizeof packet);
            assert(++observations[id - SEED].reads == 1);
        }
        queued -= packets;
        memmove(fifo, fifo + packets, queued * sizeof *fifo);
    } else {
        assert(x->rx_len == 1);
        *x->rx = sensor[reg];
    }
    return 0;
}

static void *mock_alloc(uint32_t bytes, uint32_t flags)
{
    assert(bytes == POOL_BYTES && flags == 0);
    return model_pool;
}

#define BUS_OPEN mock_bus
#define BUS_CLOSE mock_bus
#define BUS_XFER mock_transfer
#define IMU_ROOT ((volatile uint8_t *)model_root)
#define POOL_ALLOC mock_alloc
#define EVR_HOOK_CELL (&model_evr_hook)
#define IMU_HOOK_CELL (&model_imu_hook)

static uint64_t time_us(void) { return now_us; }
static void barrier(void) {}
static void frame(void) {}
static void enter_gyro(void) {}
static void gz_keep(void) {}
static int gz_load(int32_t values[3]) { (void)values; return 0; }
static void period_ctl(int active) { (void)active; }
static void cal_window(int final) { (void)final; assert(!"calibration outside fixture"); }
static int32_t diag_t(uint64_t when) { return (int32_t)(when / 1000); }
static void diag(int event, uint64_t when, int32_t a, int32_t b)
{ (void)event; (void)when; (void)a; (void)b; }
static void diag4(int event, uint64_t when, int32_t a, int32_t b, int32_t c, int32_t d)
{ diag(event, when, a, b); (void)c; (void)d; }
static void first_frame_check(uint64_t now) { (void)now; }
static void frames_take(void) {}
static void frames_ring(void) {}
static void acc_update(void) {}
static void log_flush(void) { assert(!"recording exceeds fixture buffer"); }
static int state_alloc(void) { return 1; }
static int embed_waiting(void) { return 0; }
static int movfs_recording(void) { return recording; }
static void embed_run(uint64_t now, int retry) { (void)now; (void)retry; }
static void diag_report(void) {}
static void log_close(uint64_t now) { (void)now; L.open = 0; }
static void log_poll(uint64_t now) { (void)now; L.open = recording; }

#include "z30_logic.inc"

static uint32_t get_choice(uint32_t key) { assert(key == GYRO_KEY); return choice; }
static const struct z30_module_api api = {get_choice};

static void reset(void)
{
    memset(&G, 0, sizeof G);
    memset(&P, 0, sizeof P);
    memset(&D, 0, sizeof D);
    memset(&log_state, 0, sizeof log_state);
    memset(model_pool, 0, sizeof model_pool);
    memset(sensor, 0, sizeof sensor);
    memset(attempts, 0, sizeof attempts);
    memset(reads, 0, sizeof reads);
    memset(injections, 0, sizeof injections);
#ifdef IMU_HOST_POLICY
    memset(&H, 0, sizeof H);
    memset(ring_packet_id, 0, sizeof ring_packet_id);
    H.fifo_uncertain = 1;
#endif
    for (unsigned i = 0; i < sizeof stock; i++) sensor[persistent[i]] = stock[i];
    sensor[R_WHOAMI] = 0x42;
    Lp = &log_state;
    L.buf = (uint8_t *)raw_log;
    model_root[0x2c / 4] = 1;
    model_imu_hook = model_evr_hook = next_sample = 0;
    generated = queued = rejected = reject_reg = flushes = dropped = 0;
    recording = 0;
    now_us = 1000000;
}

static void tick_after(unsigned elapsed)
{
    advance_clock(now_us + elapsed);
    if (model_imu_hook) {
        assert(model_imu_hook == (uintptr_t)imu_tick);
        ((void (*)(uint32_t))model_imu_hook)(1);
    }
}

static unsigned changed(void)
{
    unsigned mask = 0;
    for (unsigned i = 0; i < sizeof stock; i++)
        if (sensor[persistent[i]] != stock[i]) mask |= 1u << i;
    return mask;
}

static uint64_t stamp(struct raw record) { return ((uint64_t)record.hi << 32) | record.lo; }

static void start_warm(void)
{
    reset();
    choice = 0x100;
    struct context context = {0};
    arm(&api, &context);
    assert(context.armed && model_evr_hook == (uintptr_t)frame && model_imu_hook != 0);
    assert(P.cfg == 0 && P.dirty == 1 && G.odr_us == 10000 && physical_period() == 10000);
    /* A just-rendered e-VR frame and the next scheduled menu poll. */
    unsigned counts = reads[R_FIFO_COUNT];
    P.tick = CHOICE_TICKS - 1;
    tick_after(TICK_US);
    assert(G.mode == M_STD && !L.open && G.ring_head == 2);
    assert(generated == 2 && queued == 0 && reads[R_FIFO_COUNT] == counts + 1 && reads[R_FIFO_DATA] == 1);
}

#ifndef IMU_HOST_POLICY
static void rate_case(const char *label, unsigned fault, unsigned expected_old, unsigned expected_new)
{
    start_warm();
    recording = 1;
    reject_reg = fault;
    tick_after(TICK_US);
    assert(L.open && generated == 4 && reads[R_FIFO_COUNT] == 1 && L.used == 0);
    assert(queued == expected_old && dropped == 2 - expected_old);
    assert(G.gcfg == GYRO_CFG_200 && G.odr_us == 5000 && G.t_last == 0 && !G.req_cfg);
    assert(!G.setup_fails && D.check_tick == 0 && rejected == (fault != 0));
    unsigned actual = physical_period();
    assert(actual == (fault == R_GCFG ? 10000 : 5000));
    unsigned reg_reads = reads[R_GCFG], reg_writes = attempts[R_GCFG], initial_flushes = flushes;
    tick_after(TICK_US);
    unsigned total = expected_old + expected_new;
    assert(L.used == total * RAW_BYTES && G.ring_head == 2 + total && reads[R_FIFO_COUNT] == 2);
    assert(queued == 0 && reads[R_FIFO_DATA] == 1 + (total + 1) / 2);
    assert(D.check_tick == 1 && reads[R_GCFG] == reg_reads && attempts[R_GCFG] == reg_writes);
    printf("%s actual=%u us software=%u us old=%u new=%u; sample [rate: captured -> stamped, us]:",
           label, actual, G.odr_us, expected_old, expected_new);
    for (unsigned i = 0; i < total; i++) {
        unsigned original = raw_log[i].v[0] - SEED;
        assert(original == (expected_old ? 2 : 4) + i);
        struct observation known = observations[original];
        uint64_t emitted = stamp(raw_log[i]);
        assert(known.reads == 1 && emitted == G.ring[2 + i].t_us);
        assert(emitted == now_us - (uint64_t)(total - 1 - i) * 5000);
        uint64_t early = i == 0 && fault ? 5000 : 0;
        assert(emitted == known.captured + early);
        printf(" %u:%" PRIu64 "->%" PRIu64, 1000000 / known.period, known.captured, emitted);
    }
    printf("; FIFO count reads=1, data reads=%u\n", (total + 1) / 2);

    struct raw early[6];
    assert(total <= sizeof early / sizeof *early);
    memcpy(early, raw_log, total * sizeof *early);
    for (unsigned i = 1; i < CHECK_TICKS - 1; i++) tick_after(TICK_US);
    assert(D.check_tick == CHECK_TICKS - 1 && reads[R_GCFG] == reg_reads);
    tick_after(TICK_US);
    unsigned retry = fault == R_GCFG;
    assert(D.check_tick == 0 && reads[R_GCFG] == reg_reads + 1);
    assert(D.reconf == retry && attempts[R_GCFG] == reg_writes + retry);
    assert(flushes == initial_flushes + retry && physical_period() == 5000 && !G.setup_fails);
    unsigned after_check = L.used / RAW_BYTES;
    tick_after(TICK_US);
    assert(L.used / RAW_BYTES == after_check + 4);
    for (unsigned i = after_check; i < after_check + 4; i++) {
        struct observation known = observations[raw_log[i].v[0] - SEED];
        assert(stamp(raw_log[i]) == known.captured && known.reads == 1);
    }
    assert(memcmp(early, raw_log, total * sizeof *early) == 0);
    printf("  check on logging tick %u: reconf=%u retry=%u; next batch correct; prior records unchanged\n",
           CHECK_TICKS, D.reconf, retry);

    recording = 0;
    choice = 3;
    P.tick = CHOICE_TICKS - 1;
    unsigned before_stop_reads = reads[R_FIFO_COUNT];
    tick_after(TICK_US);
    assert(!L.open && G.mode == M_OFF && P.cfg == 2 && P.dirty == 0 && changed() == 0);
    assert(reads[R_FIFO_COUNT] == before_stop_reads && flushes == initial_flushes + retry);
    puts("  idle: four stock registers restored, no FIFO read/flush");
}

static void setup_faults(void)
{
    reset();
    struct context cold = {0};
    choice = 0; /* e-VR selected; setup precedes hook installation. */
    reject_reg = R_FIFO_CFG1;
    arm(&api, &cold);
    assert(!cold.armed && !model_imu_hook && !model_evr_hook && P.dirty == 1);
    assert(changed() == 13 && rejected == 1 && G.setup_fails == 1);
    tick_after(2 * SETUP_RETRY_US);
    assert(changed() == 13 && attempts[R_GCFG] == 1 && !reads[R_FIFO_COUNT]);
    puts("cold arm: one failure; three registers changed, dirty=1, no hook and no timed restore");

    reset();
    struct context hooked = {0};
    choice = 0x103; /* e-VR off, Gyroflow enabled, but not recording yet. */
    arm(&api, &hooked);
    assert(hooked.armed && model_imu_hook && P.cfg == 2 && !P.dirty && changed() == 0);
    reject_reg = R_FIFO_CFG1;
    recording = 1;
    tick_after(TICK_US);
    uint64_t deadline = G.setup_at;
    assert(P.cfg == 2 && P.dirty == 1 && changed() == 13 && deadline == now_us + SETUP_RETRY_US);
    recording = 0;
    tick_after(SETUP_RETRY_US - 1);
    assert(P.cfg == 2 && P.dirty == 1 && changed() == 13 && attempts[R_GCFG] == 1);
    reject_reg = R_GCFG;
    tick_after(1);
    assert(P.cfg == 2 && P.dirty == 1 && changed() == 1 && G.setup_fails == 2);
    assert(G.setup_at == now_us + SETUP_RETRY_US);
    tick_after(SETUP_RETRY_US);
    assert(P.cfg == 2 && P.dirty == 0 && changed() == 0 && attempts[R_GCFG] == 3);
    assert(!reads[R_FIFO_COUNT] && flushes == 1 && rejected == 2);
    puts("installed tick: partial setup -> dirty=1; idle restore retained dirty on write failure; next retry restored all");
}
#else
static void inject(unsigned slot, enum fault_kind kind, uint8_t reg, unsigned call)
{
    injections[slot] = (struct injection){kind, reg, call, 0};
}

static void stock_snapshot_intact(void)
{
    assert(H.snapshot_valid && P.gcfg_stock == stock[0] && P.fcfg1_stock == stock[1]);
    assert(P.fcfg_stock == stock[2] && P.pwr_stock == stock[3]);
}

static void expect_ready(unsigned epoch, unsigned rate, uint64_t boundary)
{
    assert(H.phase == HOST_READY && H.sample_epoch == epoch && H.epoch_start == boundary);
    assert(H.desired_rate == rate && H.verified_valid && H.verified.rate == rate);
    assert(H.verified.power == (stock[3] | 0x0c) && H.verified.fifo1 == 2 && H.verified.fifo == 0x40);
    assert(!H.fifo_uncertain && P.cfg == 0 && P.dirty && G.gcfg == rate);
    assert(G.odr_us == physical_period());
}

static void assert_first_batch(unsigned ring_start)
{
    assert(D.check_tick == 1 && L.used == 4 * RAW_BYTES && G.ring_head == ring_start + 4);
    assert(!queued);
    for (unsigned i = 0; i < 4; i++) {
        unsigned id = raw_log[i].v[0] - SEED;
        assert(id < generated);
        struct observation known = observations[id];
        assert(known.reads == 1 && known.period == 5000);
        assert(known.captured == H.epoch_start + (i + 1) * known.period);
        assert(stamp(raw_log[i]) == known.captured && G.ring[ring_start + i].t_us == known.captured);
        assert(ring_packet_id[ring_start + i] == SEED + id);
    }
    for (unsigned id = 2; id < generated - 4; id++) assert(observations[id].reads == 0);
    assert(dropped == generated - 6);
}

static void policy_rate(const char *label, enum fault_kind kind, uint8_t reg, unsigned stale)
{
    start_warm();
    expect_ready(1, GYRO_CFG_100, now_us - TICK_US);
    unsigned data_reads = reads[R_FIFO_DATA];
    if (kind) inject(0, kind, reg, 1 + (kind == FAIL_READ ? reads[reg] : attempts[reg]));
    recording = 1;
    tick_after(TICK_US);
    uint64_t interrupted = now_us;
    assert(H.gaps == 1 && H.gap_start == interrupted);
    assert(L.open && L.used == 0 && reads[R_FIFO_DATA] == data_reads && G.ring_head == 2);
    assert(generated == 4 && observations[2].period == 10000 && !observations[2].reads);
    assert(observations[3].captured == interrupted && !observations[3].reads);
    assert(queued == stale);

    if (kind) {
        assert(injections[0].hits == 1 && G.setup_fails == 1);
        assert(H.phase == HOST_TRANSITION && H.sample_epoch == 1 && H.fifo_uncertain);
        assert(H.desired_rate == GYRO_CFG_200 && !H.gap_end && G.odr_us == 10000 && !G.t_last);
        assert(H.verified_valid == !(kind == FAIL_READ && reg != R_FIFO_COUNT));
        if (H.verified_valid) assert(H.verified.rate == (reg == R_GCFG ? GYRO_CFG_100 : GYRO_CFG_200));
        unsigned rate_writes = attempts[R_GCFG];
        tick_after(TICK_US);
        tick_after(SETUP_RETRY_US - TICK_US - 1);
        assert(H.phase == HOST_TRANSITION && L.used == 0 && G.ring_head == 2);
        assert(!D.check_tick && reads[R_FIFO_DATA] == data_reads && attempts[R_GCFG] == rate_writes);
        tick_after(1);
        assert(attempts[R_GCFG] == rate_writes + 1 && reads[R_FIFO_DATA] == data_reads);
        assert(now_us == interrupted + SETUP_RETRY_US && !L.used);
    }

    assert(H.gaps == 1 && H.gap_end == now_us);
    expect_ready(2, GYRO_CFG_200, now_us);
    tick_after(TICK_US);
    assert_first_batch(2);
    printf("policy %s: stale at transition=%u, gaps=%u, resumed at %" PRIu64
           ", first captured=stamped=%" PRIu64 " us before periodic readback\n",
           label, stale, H.gaps, H.gap_end, stamp(raw_log[0]));
}

static void policy_stop_retry(void)
{
    start_warm();
    recording = 1;
    inject(0, FAIL_WRITE, R_SPR, attempts[R_SPR] + 1);
    tick_after(TICK_US);
    assert(H.phase == HOST_TRANSITION && queued == 2);
    unsigned data_reads = reads[R_FIFO_DATA];
    inject(1, IGNORE_WRITE, R_GCFG, attempts[R_GCFG] + 1);
    recording = 0;
    choice = 3;
    P.tick = CHOICE_TICKS - 1;
    tick_after(TICK_US);
    assert(injections[1].hits == 1 && !L.open && !L.used && reads[R_FIFO_DATA] == data_reads);
    assert(H.phase == HOST_RESTORE_PENDING && P.dirty && changed() == 1);
    assert(H.desired_rate == 0 && H.verified_valid && H.verified.rate == GYRO_CFG_200);
    assert(H.fifo_uncertain && H.sample_epoch == 1 && H.gaps == 1 && !H.gap_end);
    stock_snapshot_intact();
    unsigned writes = attempts[R_GCFG];
    tick_after(SETUP_RETRY_US - 1);
    assert(H.phase == HOST_RESTORE_PENDING && attempts[R_GCFG] == writes && P.dirty);
    tick_after(1);
    assert(H.phase == HOST_IDLE && !P.dirty && changed() == 0 && attempts[R_GCFG] == writes + 1);
    assert(H.fifo_uncertain && H.gaps == 1 && !H.gap_end && reads[R_FIFO_DATA] == data_reads);

    choice = 0x103;
    P.tick = CHOICE_TICKS - 1;
    recording = 1;
    tick_after(TICK_US);
    expect_ready(2, GYRO_CFG_200, now_us);
    assert(!L.used && H.gaps == 1 && H.gap_end == now_us);
    tick_after(TICK_US);
    assert_first_batch(2);
    puts("policy stop/restart: pending transition abandoned; incomplete stock readback kept dirty, then new verified epoch");
}

static void policy_reverse(void)
{
    start_warm();
    recording = 1;
    tick_after(TICK_US);
    tick_after(TICK_US);
    assert_first_batch(2);

    unsigned ring_start = G.ring_head, first_stale = generated;
    recording = 0; /* e-VR remains active at its standard rate. */
    inject(0, FAIL_WRITE, R_SPR, attempts[R_SPR] + 1);
    tick_after(TICK_US);
    assert(injections[0].hits == 1 && !L.open && G.mode == M_STD);
    assert(H.phase == HOST_TRANSITION && H.desired_rate == GYRO_CFG_100 && H.fifo_uncertain);
    assert(H.verified.rate == GYRO_CFG_100 && G.odr_us == 5000 && physical_period() == 10000);
    assert(queued == 4 && G.ring_head == ring_start);
    for (unsigned id = first_stale; id < generated; id++) assert(observations[id].period == 5000);

    tick_after(TICK_US);
    assert(H.phase == HOST_TRANSITION && G.ring_head == ring_start && !ring_packet_id[ring_start]);
    tick_after(SETUP_RETRY_US - TICK_US);
    expect_ready(3, GYRO_CFG_100, now_us);
    assert(H.gaps == 2 && H.gap_end == now_us && !queued);
    unsigned first_new = generated;
    for (unsigned id = first_stale; id < first_new; id++) assert(!observations[id].reads);

    tick_after(TICK_US);
    assert(G.ring_head == ring_start + 2 && generated == first_new + 2 && L.used == 4 * RAW_BYTES);
    for (unsigned i = 0; i < 2; i++) {
        struct observation known = observations[first_new + i];
        assert(known.reads == 1 && known.period == 10000);
        assert(ring_packet_id[ring_start + i] == SEED + first_new + i);
        assert(known.captured == H.epoch_start + (i + 1) * 10000);
        assert(G.ring[ring_start + i].t_us == known.captured);
    }
    printf("policy 200->100 Hz: reset fault held four stale 200 Hz packets; e-VR resumed at %" PRIu64
           ", first captured=stamped=%" PRIu64 " us\n", H.gap_end, G.ring[ring_start].t_us);
}

static void policy_periodic_readback(void)
{
    start_warm();
    recording = 1;
    tick_after(TICK_US);
    tick_after(TICK_US);
    assert_first_batch(2);
    struct raw early[4];
    memcpy(early, raw_log, sizeof early);

    /* Bring the existing periodic check forward without changing the clock or FIFO. */
    D.check_tick = CHECK_TICKS - 1;
    inject(0, FAIL_READ, R_GCFG, reads[R_GCFG] + 1);
    inject(1, FAIL_WRITE, R_SPR, attempts[R_SPR] + 1);
    tick_after(TICK_US);
    assert(D.reconf == 1 && H.phase == HOST_TRANSITION && H.gaps == 2 && H.fifo_uncertain);
    assert(injections[0].hits == 1 && injections[1].hits == 1 && queued == 4);
    assert(L.used == 4 * RAW_BYTES && G.ring_head == 6);
    unsigned first_discarded = generated - queued;
    tick_after(SETUP_RETRY_US);
    assert(H.gaps == 2 && H.gap_end == now_us && !queued);
    expect_ready(3, GYRO_CFG_200, now_us);
    for (unsigned id = first_discarded; id < generated; id++) assert(!observations[id].reads);
    tick_after(TICK_US);
    assert(L.used == 8 * RAW_BYTES && memcmp(early, raw_log, sizeof early) == 0);
    assert(stamp(raw_log[4]) == H.epoch_start + 5000 && stamp(raw_log[4]) == G.ring[6].t_us);
    puts("policy periodic readback: unknown register state plus failed reflush suspends both sinks; prior samples unchanged");
}

static void policy_cold_faults(void)
{
    const uint8_t snapshot_reads[] = {R_WHOAMI, R_INTF0, R_PWR, R_GCFG, R_FIFO_CFG, R_FIFO_CFG1};
    for (unsigned i = 0; i < sizeof snapshot_reads; i++) {
        reset();
        struct context cold = {0};
        choice = 0;
        inject(0, FAIL_READ, snapshot_reads[i], 1);
        arm(&api, &cold);
        assert(injections[0].hits == 1 && !cold.armed && !model_imu_hook && !model_evr_hook);
        assert(!H.snapshot_valid && !P.dirty && !changed() && !flushes);
        for (unsigned j = 0; j < sizeof persistent; j++) assert(!attempts[persistent[j]]);
    }

    const struct injection setup_failures[] = {
        {FAIL_WRITE, R_GCFG, 1, 0}, {FAIL_WRITE, R_FIFO_CFG1, 1, 0},
        {FAIL_WRITE, R_FIFO_CFG, 1, 0}, {FAIL_WRITE, R_PWR, 1, 0},
        {FAIL_READ, R_GCFG, 2, 0}, {FAIL_READ, R_FIFO_CFG1, 2, 0},
        {FAIL_READ, R_FIFO_CFG, 2, 0}, {FAIL_READ, R_PWR, 2, 0},
        {FAIL_WRITE, R_SPR, 1, 0}, {FAIL_READ, R_FIFO_COUNT, 1, 0},
    };
    for (unsigned i = 0; i < sizeof setup_failures / sizeof *setup_failures; i++) {
        reset();
        struct context cold = {0};
        choice = 0;
        injections[0] = setup_failures[i];
        arm(&api, &cold);
        assert(injections[0].hits == 1 && !cold.armed && !model_imu_hook && !model_evr_hook);
        assert(H.phase == HOST_IDLE && H.verified_valid && H.fifo_uncertain && !H.sample_epoch);
        assert(!P.dirty && !changed() && G.setup_fails == 1 && !reads[R_FIFO_DATA]);
        stock_snapshot_intact();
        for (unsigned j = 0; j < sizeof persistent; j++) assert(attempts[persistent[j]] == 2);
    }

    const enum fault_kind rollback_failures[] = {FAIL_WRITE, FAIL_READ};
    for (unsigned i = 0; i < sizeof persistent; i++) {
        for (unsigned j = 0; j < sizeof rollback_failures / sizeof *rollback_failures; j++) {
            enum fault_kind kind = rollback_failures[j];
            reset();
            struct context cold = {0};
            choice = 0;
            inject(0, FAIL_WRITE, R_SPR, 1);
            inject(1, kind, persistent[i], kind == FAIL_READ ? 3 : 2);
            arm(&api, &cold);
            assert(injections[0].hits == 1 && injections[1].hits == 1);
            assert(!cold.armed && !model_imu_hook && !model_evr_hook && !H.sample_epoch);
            assert(P.dirty && H.phase == HOST_RESTORE_PENDING && H.fifo_uncertain);
            assert(changed() == (kind == FAIL_WRITE ? 1u << i : 0));
            assert(H.verified_valid == (kind != FAIL_READ));
            stock_snapshot_intact();
        }
    }
    puts("policy cold fault matrix: 6 pre-write reads, 10 setup steps, 8 rollback failures");
}

static void policy_cold_rearm(void)
{
    reset();
    struct context cold = {0};
    choice = 0;
    inject(0, FAIL_WRITE, R_FIFO_CFG1, 1);
    inject(1, FAIL_WRITE, R_GCFG, 2);
    arm(&api, &cold);
    assert(injections[0].hits == 1 && injections[1].hits == 1);
    assert(!cold.armed && !model_imu_hook && !model_evr_hook && P.dirty);
    assert(H.phase == HOST_RESTORE_PENDING && changed() == 1 && G.setup_fails == 2);
    stock_snapshot_intact();

    tick_after(2 * SETUP_RETRY_US);
    assert(P.dirty && changed() == 1 && attempts[R_GCFG] == 2);
    unsigned rate_reads = reads[R_GCFG];
    inject(1, FAIL_WRITE, R_GCFG, 3);
    arm(&api, &cold);
    assert(injections[1].hits == 1 && !cold.armed && P.dirty && changed() == 1);
    assert(reads[R_GCFG] == rate_reads + 1 && attempts[R_GCFG] == 3);
    stock_snapshot_intact();

    /* Rearm while e-VR is off: success requires actual stock, not a polluted snapshot. */
    choice = 3;
    arm(&api, &cold);
    assert(cold.armed && model_imu_hook && model_evr_hook && !P.dirty && !changed());
    assert(H.phase == HOST_IDLE && H.fifo_uncertain && !H.sample_epoch && attempts[R_GCFG] == 4);
    stock_snapshot_intact();
    puts("policy cold rearm: partial setup -> incomplete rollback; retry did not resnapshot; original stock restored");
}
#endif

int main(void)
{
#ifdef IMU_HOST_POLICY
    policy_rate("no fault", NO_FAULT, 0, 0);
    policy_rate("rate write fails", FAIL_WRITE, R_GCFG, 2);
    policy_rate("rate ACK without effect", IGNORE_WRITE, R_GCFG, 2);
    policy_rate("rate read fails", FAIL_READ, R_GCFG, 2);
    policy_rate("FIFO reset fails", FAIL_WRITE, R_SPR, 2);
    policy_rate("FIFO reset ACK retains stale data", IGNORE_WRITE, R_SPR, 2);
    policy_rate("FIFO boundary read fails", FAIL_READ, R_FIFO_COUNT, 0);
    policy_reverse();
    policy_stop_retry();
    policy_periodic_readback();
    policy_cold_faults();
    policy_cold_rearm();
#else
    rate_case("no fault", 0, 0, 4);
    rate_case("rate write fails", R_GCFG, 0, 2);
    rate_case("FIFO reset fails", R_SPR, 2, 4);
    setup_faults();
#endif
    return 0;
}
