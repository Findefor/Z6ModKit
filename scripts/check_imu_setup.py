"""Compile the pinned Z30 setup and idle path against an in-memory bus."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


SOURCE_SHA256 = '9b07f5f241bf57f0f2f930a0145cbf2f7767b63d71bc9673edd03e593eceafff'

BUS = r"""
static struct { uint32_t cfg, pwr_stock, gcfg_stock, fcfg_stock, fcfg1_stock; } P;
static struct { uint32_t gcfg, odr_us, setup_fails, busy_imu; uint64_t t_last, setup_at; } G;
static struct { int open; } L;
static const uint8_t persistent[] = {R_GCFG, R_FIFO_CFG1, R_FIFO_CFG, R_PWR};
static const uint8_t stock[] = {0x06, 0x01, 0x00, 0x03};
static unsigned attempts[256], calls, flushes, fifo_items, fail_reg, fail_occurrence;
static uint8_t registers[256];
static uint64_t clock_now;
static int recording;

static int imu_write(uint8_t reg, uint8_t value)
{
    calls++;
    attempts[reg]++;
    if (reg == fail_reg && attempts[reg] == fail_occurrence) return 0;
    if (reg == R_SPR) {
        assert(value == 2);
        fifo_items = 0;
        flushes++;
    } else {
        registers[reg] = value;
    }
    return 1;
}

static uint64_t time_us(void) { return clock_now; }
static int state_alloc(void) { return 1; }
static void frames_ring(void) {}
static void log_poll(uint64_t now) { (void)now; L.open = recording; }
static void barrier(void) {}
static void gz_keep(void) {}
static void period_ctl(void) {}
static void log_period(void) {}
"""

CONTROLS = r"""
static void start(void)
{
    memset(&G, 0, sizeof G);
    memset(attempts, 0, sizeof attempts);
    P.cfg = 2;
    P.gcfg_stock = stock[0];
    P.fcfg1_stock = stock[1];
    P.fcfg_stock = stock[2];
    P.pwr_stock = stock[3];
    for (unsigned i = 0; i < sizeof persistent; i++) registers[persistent[i]] = stock[i];
    calls = flushes = fail_reg = fail_occurrence = 0;
    fifo_items = 3;
    clock_now = 1;
    recording = 1;
}

static unsigned dirty_mask(void)
{
    unsigned mask = 0;
    for (unsigned i = 0; i < sizeof persistent; i++)
        if (registers[persistent[i]] != stock[i]) mask |= 1u << i;
    return mask;
}

static void stop(void)
{
    recording = 0;
    clock_now++;
    imu_tick(1);
}

int main(void)
{
    start();
    imu_tick(1);
    assert(P.cfg == 0 && dirty_mask() == 15 && calls == 7 && flushes == 2);
    stop();
    assert(P.cfg == 2 && dirty_mask() == 0 && calls == 11 && fifo_items == 0);
    puts("PASS successful setup then stop: four registers restored, FIFO remains flushed");

    const uint8_t setup_ops[] = {R_GCFG, R_FIFO_CFG1, R_FIFO_CFG, R_PWR, R_SPR};
    for (unsigned i = 0; i < sizeof setup_ops; i++) {
        start();
        fail_reg = setup_ops[i];
        fail_occurrence = 1;
        imu_tick(1);
        assert(P.cfg == 2 && G.setup_fails == 1 && calls == 5);
        assert(dirty_mask() == (i < 4 ? (15u ^ (1u << i)) : 15u));
        assert(flushes == (i < 4 ? 1u : 0u));
        stop();
        clock_now = G.setup_at;
        imu_tick(1);
        assert(P.cfg == 2 && calls == 5);
        assert(dirty_mask() == (i < 4 ? (15u ^ (1u << i)) : 15u));
        printf("PASS failed setup at 0x%02x then stop: dirty=0x%x, flushes=%u, restore attempts=0\n",
               fail_reg, dirty_mask(), flushes);
    }

    for (unsigned i = 0; i < sizeof setup_ops; i++) {
        start();
        fail_reg = setup_ops[i];
        fail_occurrence = 1;
        imu_tick(1);
        clock_now = G.setup_at;
        imu_tick(1);
        assert(P.cfg == 0 && dirty_mask() == 15 && calls == 12);
        stop();
        assert(P.cfg == 2 && dirty_mask() == 0 && calls == 16);
    }
    puts("PASS successful setup retry then stop after each of five initial write failures");

    const uint8_t followup[] = {R_GCFG, R_SPR};
    for (unsigned i = 0; i < sizeof followup; i++) {
        start();
        fail_reg = followup[i];
        fail_occurrence = 2;
        imu_tick(1);
        assert(P.cfg == 0 && G.setup_fails == 0 && calls == 7 && dirty_mask() == 15);
        assert(flushes == (i == 0 ? 2u : 1u));
        stop();
        assert(P.cfg == 2 && dirty_mask() == 0 && calls == 11);
    }
    puts("PASS both follow-up writes can fail without a setup error being counted");

    for (unsigned i = 0; i < sizeof persistent; i++) {
        start();
        imu_tick(1);
        fail_reg = persistent[i];
        fail_occurrence = attempts[fail_reg] + 1;
        stop();
        assert(P.cfg == 1 && G.setup_fails == 1 && calls == 11 && dirty_mask() == 1u << i);
        clock_now = G.setup_at - 1;
        imu_tick(1);
        assert(calls == 11 && dirty_mask() == 1u << i);
        clock_now = G.setup_at;
        imu_tick(1);
        assert(P.cfg == 2 && dirty_mask() == 0 && calls == 15 && fifo_items == 0);
    }
    puts("PASS each of four restoration write failures leaves one dirty register until retry");
}
"""


def source_section(source, start, end):
    first = source.index(start)
    return source[first:source.index(end, first)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='local pinned imu_embedding.c')
    args = parser.parse_args()
    data = args.source.read_bytes()
    if sha256(data).hexdigest() != SOURCE_SHA256:
        parser.error('source SHA-256 differs from the reviewed pin')

    source = data.decode('utf-8')
    constants = source_section(source, 'enum { R_FIFO_CFG', '#define GYRO_CFG_100')
    setup = source_section(source, '#define SETUP_RETRY_US', '/* The stock IMU task sleeps')
    tick = source_section(source, 'static void imu_tick(uint32_t stock_result)\n{', '/* First run')
    logging_setup = source_section(source, '    if (P.cfg != 0) {', '    uint32_t rq = G.req_cfg;')
    log_tick = (
        'static void log_tick(uint32_t stock_result, uint64_t now) {\n'
        '    (void)stock_result;\n' + logging_setup + 'out: return;\n}\n'
    )
    includes = '#include <assert.h>\n#include <stdint.h>\n#include <stdio.h>\n#include <string.h>\n'
    with TemporaryDirectory(prefix='z6modkit-imu-setup-') as temp:
        path = Path(temp)
        host = path / 'probe.c'
        binary = path / 'probe'
        host.write_text(includes + constants + BUS + setup + log_tick + tick + CONTROLS)
        for optimization in ('-O0', '-O2'):
            print(f'Host C11 {optimization}', flush=True)
            subprocess.run(
                ['cc', '-std=c11', optimization, '-Wall', '-Wextra', '-Werror',
                 str(host), '-o', str(binary)],
                check=True,
            )
            subprocess.run([str(binary)], check=True)


if __name__ == '__main__':
    main()
