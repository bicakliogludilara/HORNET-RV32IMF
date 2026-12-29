/*
 * randombytes() from the HORNET true random number generator.
 *
 * Raw TRNG bits are not used directly: a physical source can be slightly
 * biased or correlated. Instead
 *
 *   1. seeding: 512 raw bits from the TRNG are compressed with SHAKE256 into a
 *      256-bit key (conditioning: the output is uniform as long as the input
 *      holds at least 256 bits of entropy);
 *   2. every call: SHAKE256(key || 64 fresh TRNG bits) is squeezed; the first
 *      32 bytes become the new key and the rest is the output. Overwriting the
 *      key at once means a later memory leak does not reveal earlier outputs
 *      ("fast key erasure").
 *
 * If a health test of the TRNG fails, the program stops instead of producing
 * keys from a broken source (fail closed).
 */
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "trng.h"
#include "fips202.h"
#include "randombytes.h"

#define SEED_WORDS  16   /* 512 raw bits for the 256-bit key */
#define FRESH_WORDS 2    /* 64 raw bits mixed in at every call */

static uint8_t key[32];
static int seeded;

static void trng_collect(uint32_t *buf, int nwords)
{
    for (int i = 0; i < nwords; i++) {
        if (trng_read(&buf[i]) != 0) {
            printf("TRNG health test failed (status %lx), stopping\n",
                   (unsigned long)TRNG_STATUS);
            exit(0x200);    /* waits until the UART has sent the message */
        }
    }
}

static void wipe(void *p, size_t n)
{
    volatile uint8_t *v = p;
    while (n--)
        *v++ = 0;
}

void randombytes(uint8_t *out, size_t outlen)
{
    uint32_t raw[SEED_WORDS];
    keccak_state st;

    if (!seeded) {
        trng_enable();
        trng_collect(raw, SEED_WORDS);
        shake256(key, sizeof key, (const uint8_t *)raw, sizeof raw);
        seeded = 1;
    }

    trng_collect(raw, FRESH_WORDS);
    shake256_init(&st);
    shake256_absorb(&st, key, sizeof key);
    shake256_absorb(&st, (const uint8_t *)raw, FRESH_WORDS * sizeof raw[0]);
    shake256_finalize(&st);
    shake256_squeeze(key, sizeof key, &st);
    shake256_squeeze(out, outlen, &st);

    wipe(raw, sizeof raw);
    wipe(&st, sizeof st);
}
