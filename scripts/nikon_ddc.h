/* SPDX-License-Identifier: GPL-2.0-or-later
 * Offline fixture for the observed 8-byte master reads. This is not a
 * generic I2C controller. IRQ timing and status acknowledgement are model
 * choices. No writes to guest RAM, event flags or classification results. */
#ifndef Z6_NIKON_DDC_H
#define Z6_NIKON_DDC_H
#include <stdint.h>
#include <string.h>

typedef struct {
    uint8_t bytes[256], address, offset, status, data[8];
    unsigned limit, error, commands, responses, acknowledgements, reads;
} NikonDdc;

static inline void nikon_ddc_init(NikonDdc *s, const uint8_t *bytes,
                                  unsigned limit, unsigned error)
{
    memset(s, 0, sizeof(*s));
    memcpy(s->bytes, bytes, sizeof(s->bytes));
    s->limit = limit;
    s->error = error;
}

static inline unsigned nikon_ddc_read(NikonDdc *s, uint32_t a)
{
    if (a == 0x201605c0) {
        return s->status ? 4 : 0;
    }
    if (a == 0x20160414) {
        return s->status;
    }
    if (a >= 0x2017f880 && a <= 0x2017f89c && !(a & 3)) {
        s->reads++;
        return s->data[(a - 0x2017f880) / 4];
    }
    return 0;
}

static inline void nikon_ddc_write(NikonDdc *s, uint32_t a, uint8_t v)
{
    switch (a) {
    case 0x20160414:
        /* The guest echoes status before reading the latched byte lanes. */
        if (s->status & v) {
            s->status &= ~v;
            s->acknowledgements++;
        }
        break;
    case 0x2017f800:
        s->address = v;
        break;
    case 0x2017f804:
        s->offset = v;
        break;
    case 0x2017f810:
        if (v != 4 || s->status) {
            break;
        }
        s->commands++;
        if (s->address != 0x50 || (s->offset & 7) ||
            s->offset + 8u > s->limit) {
            break;
        }
        memcpy(s->data, s->bytes + s->offset, 8);
        s->status = s->error ? 1 : 2;
        s->responses++;
        break;
    }
}
#endif
