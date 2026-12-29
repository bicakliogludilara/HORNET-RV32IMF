/*
 * Known-answer test of ML-KEM on HORNET.
 *
 * Runs the same deterministic sequence as test/test_vectors.c of the Kyber
 * reference repository (randombytes() squeezes a fixed SHAKE128 stream), so
 * the keys, ciphertexts and shared secrets must be bit-identical to the
 * official vectors (checked by the SHA256SUMS file of that repository).
 *
 * Printing every vector in hex over the UART would take hours in simulation,
 * so each value is printed as its SHA3-256 hash instead. kat_check.py hashes
 * the same values from the reference vectors and compares them.
 */
#include <stdio.h>
#include <string.h>
#include "kem.h"
#include "randombytes.h"
#include "fips202.h"

#ifndef KAT_ITERATIONS
#define KAT_ITERATIONS 10
#endif

/* Initial state after absorbing the empty string; pos = rate makes the first
   squeeze permute first (same as test/test_vectors.c). */
static keccak_state rngstate = {
    {0x1F, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
     (1ULL << 63), 0, 0, 0, 0},
    SHAKE128_RATE};

void randombytes(uint8_t *x, size_t xlen)
{
    shake128_squeeze(x, xlen, &rngstate);
}

static uint8_t pk[CRYPTO_PUBLICKEYBYTES];
static uint8_t sk[CRYPTO_SECRETKEYBYTES];
static uint8_t ct[CRYPTO_CIPHERTEXTBYTES];
static uint8_t key_a[CRYPTO_BYTES];
static uint8_t key_b[CRYPTO_BYTES];

static void print_hash(const char *label, const uint8_t *buf, size_t len)
{
    uint8_t h[32];

    sha3_256(h, buf, len);
    printf("%s", label);
    for (int i = 0; i < 32; i++)
        printf("%02x", h[i]);
    printf("\n");
}

int main(void)
{
    printf("KAT %s %d\n", CRYPTO_ALGNAME, KAT_ITERATIONS);

    for (int i = 0; i < KAT_ITERATIONS; i++) {
        crypto_kem_keypair(pk, sk);
        crypto_kem_enc(ct, key_b, pk);
        crypto_kem_dec(key_a, ct, sk);

        printf("%d\n", i);
        print_hash("pk ", pk, sizeof pk);
        print_hash("sk ", sk, sizeof sk);
        print_hash("ct ", ct, sizeof ct);
        print_hash("ssb ", key_b, sizeof key_b);
        print_hash("ssa ", key_a, sizeof key_a);
        if (memcmp(key_a, key_b, CRYPTO_BYTES) != 0) {
            printf("FAIL: shared secrets differ in iteration %d\n", i);
            return 1;
        }

        /* decapsulation of a random (invalid) ciphertext: implicit rejection */
        randombytes(ct, CRYPTO_CIPHERTEXTBYTES);
        crypto_kem_dec(key_a, ct, sk);
        print_hash("ssr ", key_a, sizeof key_a);
    }
    printf("KAT done\n");
    return 0;
}
