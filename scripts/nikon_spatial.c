/* Private host-only adapter appended to the pinned precision10 translation unit.
 * SPATIAL_COLOR is generated locally from its existing point color transform.
 */
#define SET_FIELD(field, value) \
    set_field(regs, MIPU_##field##_REG, MIPU_##field##_SHIFT, MIPU_##field##_BITS, value)

static void set_field(uint32_t *regs, unsigned address, unsigned shift, unsigned bits, int value)
{
    const uint32_t mask = (UINT64_C(1) << bits) - 1;
    regs[address / 4] = (regs[address / 4] & ~(mask << shift)) | (((uint32_t)value & mask) << shift);
}

/* Independent unity-CFA, linear tone and BT.709-like diagnostic control. */
void spatial_neutral_regs(uint32_t *regs)
{
    memset(regs, 0, MIPU_MODEL_REGS);
    SET_FIELD(RAW_ADDR0, 0x1000000);
    SET_FIELD(RAW_FMT, 2);
    SET_FIELD(RAW_PITCH, RAW_PITCH);
    SET_FIELD(FRAME_W, 2022);
    SET_FIELD(FRAME_H, RAW_ROWS);
    SET_FIELD(CROP_X0, 4);
    SET_FIELD(CROP_Y0, 4);
    SET_FIELD(CROP_W, IN_W);
    SET_FIELD(CROP_H, IN_H);
    SET_FIELD(OUT_PITCH, 3024);
    SET_FIELD(RGGB_GAIN_R, 256);
    SET_FIELD(RGGB_GAIN_GR, 256);
    SET_FIELD(RGGB_GAIN_GB, 256);
    SET_FIELD(RGGB_GAIN_B, 256);
    SET_FIELD(CMAT_0, 1024);
    SET_FIELD(CMAT_4, 1024);
    SET_FIELD(CMAT_8, 1024);
    SET_FIELD(RGB2YCC_MAT_0, 109);
    SET_FIELD(RGB2YCC_MAT_1, 366);
    SET_FIELD(RGB2YCC_MAT_2, 37);
    SET_FIELD(RGB2YCC_MAT_3, -59);
    SET_FIELD(RGB2YCC_MAT_4, -197);
    SET_FIELD(RGB2YCC_MAT_5, 256);
    SET_FIELD(RGB2YCC_MAT_6, 256);
    SET_FIELD(RGB2YCC_MAT_7, -233);
    SET_FIELD(RGB2YCC_MAT_8, -23);
    SET_FIELD(Y2X_GAIN_TABLE_WEIGHT_A, 256);

    const unsigned tone[] = { MIPU_TONE_LUT_R_REG, MIPU_TONE_LUT_G_REG, MIPU_TONE_LUT_B_REG };
    uint32_t knots[MIPU_TONE_N];
    tone_knots(knots);
    for (unsigned c = 0; c < 3; c++) {
        for (unsigned i = 0; i < MIPU_TONE_N; i++) {
            set_field(regs, tone[c] + (i / 2) * 4, (i % 2) * 16, 16, 2 * knots[i] - (i == MIPU_TONE_N - 1));
        }
    }
    for (unsigned i = 0; i < MIPU_Y2X_GAIN_N; i++) {
        const unsigned off = (i / 2) * 4, shift = (i % 2) * 16;
        set_field(regs, MIPU_Y2Y_GAIN_TABLE_A_REG + off, shift, 16, 4096);
        set_field(regs, MIPU_Y2C_GAIN_TABLE_A_REG + off, shift, 16, 4096);
    }
}

#undef SET_FIELD

void spatial_cfa(const uint32_t *regs, int32_t *adjust)
{
    MipuJob job;
    mipu_job_from_regs(&job, regs);
    for (unsigned c = 0; c < 4; c++) {
        adjust[c] = job.rggb_gain[c];
        adjust[c + 4] = job.rggb_in_offset[c];
        adjust[c + 8] = job.rggb_out_offset[c];
    }
}

int spatial_render(const uint32_t *regs, size_t count, const float *rgb, uint16_t *ycc10, uint8_t *ycc8)
{
    MipuJob job;
    mipu_job_from_regs(&job, regs);
    if (job.tone_src == MIPU_SRC_UNSET || job.matrix_src == MIPU_SRC_UNSET) {
        return EINVAL;
    }
    return spatial_color(&job, count, rgb, ycc10, ycc8);
}
