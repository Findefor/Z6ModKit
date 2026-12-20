/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "nikon_ddc.h"

size_t ddc_size(void) { return sizeof(NikonDdc); }
void ddc_init(NikonDdc *s, const uint8_t *data, unsigned limit, unsigned error)
{
    nikon_ddc_init(s, data, limit, error);
}
unsigned ddc_read(NikonDdc *s, uint32_t a) { return nikon_ddc_read(s, a); }
void ddc_write(NikonDdc *s, uint32_t a, uint8_t v) { nikon_ddc_write(s, a, v); }
void ddc_counts(NikonDdc *s, unsigned *out)
{
    out[0] = s->commands;
    out[1] = s->responses;
    out[2] = s->acknowledgements;
    out[3] = s->reads;
}
