/*
 * randombytes() for bare-metal HORNET.
 *
 * The Kyber reference code gets its randomness from randombytes(). On Linux
 * that calls the getrandom() system call, but HORNET has no operating system,
 * so we provide our own implementation here.
 *
 * This version is a PSEUDO-random generator (xoshiro128**) with a fixed seed.
 *
 *   + deterministic: every run produces the same keys, which makes debugging
 *     and comparing simulation with FPGA runs easy
 *   - NOT cryptographically secure: anyone who knows the seed can predict every
 *     key. A real system must seed it from a true random source (TRNG), or
 *     replace it with one.
 */
#include <stddef.h>
#include <stdint.h>
#include "randombytes.h"

static uint32_t s[4] = {0x243f6a88u, 0x85a308d3u, 0x13198a2eu, 0x03707344u};

static inline uint32_t rotl(uint32_t x, int k)
{
    return (x << k) | (x >> (32 - k));
}

/* xoshiro128** by D. Blackman and S. Vigna (public domain) */
static uint32_t next(void)
{
    uint32_t result = rotl(s[1] * 5, 7) * 9;
    uint32_t t = s[1] << 9;

    s[2] ^= s[0];
    s[3] ^= s[1];
    s[1] ^= s[2];
    s[0] ^= s[3];
    s[2] ^= t;
    s[3] = rotl(s[3], 11);
    return result;
}

void randombytes_seed(const uint32_t seed[4])
{
    for (int i = 0; i < 4; i++)
        s[i] = seed[i];
}

void randombytes(uint8_t *out, size_t outlen)
{
    while (outlen > 0) {
        uint32_t r = next();
        for (int i = 0; i < 4 && outlen > 0; i++, outlen--) {
            *out++ = (uint8_t)r;
            r >>= 8;
        }
    }
}
