/*
 * ML-KEM (Kyber) on HORNET: key generation, encapsulation, decapsulation and
 * a check that both sides derived the same shared secret.
 *
 * Returns 0 (PASS in simulation) when the shared secrets match.
 */
#include <stdio.h>
#include <string.h>
#include "hornet.h"
#include "kem.h"

/* static so the large buffers live in .bss instead of on the small stack */
static uint8_t pk[CRYPTO_PUBLICKEYBYTES];
static uint8_t sk[CRYPTO_SECRETKEYBYTES];
static uint8_t ct[CRYPTO_CIPHERTEXTBYTES];
static uint8_t ss_enc[CRYPTO_BYTES];   /* Bob's shared secret (encapsulation) */
static uint8_t ss_dec[CRYPTO_BYTES];   /* Alice's shared secret (decapsulation) */

static void print_hex(const char *label, const uint8_t *buf, size_t len)
{
    printf("%s", label);
    for (size_t i = 0; i < len; i++)
        printf("%02x", buf[i]);
    printf("\n");
}

int main(void)
{
    uint32_t t0, t1;

    printf("%s on HORNET, randomness: %s\n", CRYPTO_ALGNAME, RNG_NAME);

    /* Alice: generate a key pair */
    t0 = hornet_cycles();
    crypto_kem_keypair(pk, sk);
    t1 = hornet_cycles();
    printf("keypair: %lu cycles\n", (unsigned long)(t1 - t0));

    /* Bob: encapsulate a shared secret with Alice's public key */
    t0 = hornet_cycles();
    crypto_kem_enc(ct, ss_enc, pk);
    t1 = hornet_cycles();
    printf("encaps:  %lu cycles\n", (unsigned long)(t1 - t0));

    /* Alice: decapsulate the ciphertext with her secret key */
    t0 = hornet_cycles();
    crypto_kem_dec(ss_dec, ct, sk);
    t1 = hornet_cycles();
    printf("decaps:  %lu cycles\n", (unsigned long)(t1 - t0));

    print_hex("ss (enc): ", ss_enc, CRYPTO_BYTES);
    print_hex("ss (dec): ", ss_dec, CRYPTO_BYTES);

    if (memcmp(ss_enc, ss_dec, CRYPTO_BYTES) != 0) {
        printf("FAIL: shared secrets differ\n");
        return 1;
    }
    printf("OK: shared secrets match\n");
    return 0;
}
