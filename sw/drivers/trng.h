#ifndef TRNG_H
#define TRNG_H

#include <stdint.h>
#include "hornet.h"

// True random number generator (rtl/soc/axil_trng.v)
#define TRNG_BASE   0x20050000u
#define TRNG_DATA   REG32(TRNG_BASE + 0x0)
#define TRNG_STATUS REG32(TRNG_BASE + 0x4)
#define TRNG_CTRL   REG32(TRNG_BASE + 0x8)

#define TRNG_STATUS_VALID    (1u << 0)
#define TRNG_STATUS_RCT_FAIL (1u << 1)
#define TRNG_STATUS_APT_FAIL (1u << 2)
#define TRNG_STATUS_FAIL     (TRNG_STATUS_RCT_FAIL | TRNG_STATUS_APT_FAIL)

static inline void trng_enable(void)  { TRNG_CTRL = 1; }
static inline void trng_disable(void) { TRNG_CTRL = 0; }
static inline void trng_clear_fail(void) { TRNG_STATUS = TRNG_STATUS_FAIL; }

// Waits for the next 32 raw bits. Returns 0, or -1 (and *word = 0) when a
// health test has failed: the source must not be used then.
static inline int trng_read(uint32_t *word)
{
    uint32_t status;

    do {
        status = TRNG_STATUS;
        if (status & TRNG_STATUS_FAIL) {
            *word = 0;
            return -1;
        }
    } while (!(status & TRNG_STATUS_VALID));
    *word = TRNG_DATA;
    return 0;
}

#endif
