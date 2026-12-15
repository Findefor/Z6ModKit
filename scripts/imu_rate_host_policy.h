/* Host-only transition policy for the pinned Z30 replay. Never built for a camera. */
enum host_phase { HOST_IDLE, HOST_TRANSITION, HOST_READY, HOST_RESTORE_PENDING };

struct host_settings { uint8_t power, rate, fifo, fifo1; };

static struct {
    enum host_phase phase;
    uint32_t desired_rate;
    struct host_settings verified;
    int verified_valid, fifo_uncertain, snapshot_valid;
    unsigned sample_epoch, gaps;
    uint64_t epoch_start, gap_start, gap_end;
} H;

static struct host_settings host_custom(uint32_t rate)
{
    return (struct host_settings){P.pwr_stock | 0x0c, rate, 0x40, 0x02};
}

static int host_verified(struct host_settings expected, uint32_t power, uint32_t rate,
                         uint32_t fifo, uint32_t fifo1)
{
    H.verified_valid = (power | rate | fifo | fifo1) <= 0xff;
    if (!H.verified_valid) return 0;
    H.verified = (struct host_settings){power, rate, fifo, fifo1};
    return expected.power == power && expected.rate == rate &&
           expected.fifo == fifo && expected.fifo1 == fifo1;
}

static int host_apply(struct host_settings settings)
{
    /* Attempt all four writes so a partial restore does not leave recoverable changes. */
    int ok = imu_write(R_FIFO_CFG1, settings.fifo1);
    ok &= imu_write(R_FIFO_CFG, settings.fifo);
    ok &= imu_write(R_GCFG, settings.rate);
    ok &= imu_write(R_PWR, settings.power);
    uint32_t pwr = imu_reg(R_PWR), rate = imu_reg(R_GCFG);
    uint32_t fifo = imu_reg(R_FIFO_CFG), fifo1 = imu_reg(R_FIFO_CFG1);
    return host_verified(settings, pwr, rate, fifo, fifo1) && ok;
}

static void host_suspend(enum host_phase phase, uint64_t now)
{
    if (H.phase == HOST_READY) {
        H.gaps++;
        H.gap_start = now;
        H.gap_end = 0;
    }
    H.phase = phase;
    H.fifo_uncertain = 1;
    P.cfg = 2;
    G.t_last = 0;
}

static int host_clear_fifo(void)
{
    /* Empty count after the reset is independent of its bus ACK in this model. */
    uint8_t count[2];
    return imu_write(R_SPR, 0x02) && imu_read(R_FIFO_COUNT, count, sizeof count) &&
           count[0] == 0 && count[1] == 0;
}

static int imu_setup(uint32_t cfg, uint32_t rate)
{
    assert(H.snapshot_valid);
    uint64_t now = time_us();
    if (cfg == 2) {
        host_suspend(HOST_RESTORE_PENDING, now);
        H.desired_rate = 0;
        struct host_settings stock = {P.pwr_stock, P.gcfg_stock, P.fcfg_stock, P.fcfg1_stock};
        if (host_apply(stock)) {
            H.phase = HOST_IDLE;
            P.dirty = 0;
            G.req_cfg = 0;
            G.setup_at = 0;
            return 1;
        }
    } else {
        assert(rate == GYRO_CFG_100 || rate == GYRO_CFG_200);
        host_suspend(HOST_TRANSITION, now);
        H.desired_rate = rate;
        P.dirty = 1;
        if (host_apply(host_custom(rate)) && host_clear_fifo()) {
            H.phase = HOST_READY;
            H.fifo_uncertain = 0;
            H.sample_epoch++;
            H.epoch_start = now;
            if (H.gaps) H.gap_end = now;
            P.cfg = 0;
            G.gcfg = rate;
            G.odr_us = rate == GYRO_CFG_100 ? 10000u : 5000u;
            G.req_cfg = 0;
            G.setup_at = 0;
            return 1;
        }
    }
    G.setup_fails++;
    G.setup_at = now + SETUP_RETRY_US;
    return 0;
}
