// TRNG peripheral: registers, enable, word delivery, health-test flags, bad offsets.
// In simulation the entropy source is a behavioural model ($urandom), so this
// checks the logic, not the quality of the randomness.
#include <stdio.h>
#include "hornet.h"
#include "trng.h"
#include "irq.h"
#include "timer.h"

static int errors;

static void check(int ok, const char *what)
{
    if (!ok) {
        printf("FAIL: %s\n", what);
        errors++;
    }
}

static volatile uint32_t last_mcause;

// a load from an offset without a register answers SLVERR: access fault
void direct_trap_handler(void)
{
    last_mcause = read_csr(mcause);
    write_csr(mepc, read_csr(mepc) + 4);
}

int main(void)
{
    uint32_t w[8];

    // after reset: disabled, nothing valid, no failure
    check(TRNG_CTRL == 0, "CTRL resets to 0");
    check(TRNG_STATUS == 0, "STATUS resets to 0");
    delay_cycles(5000);
    check(!(TRNG_STATUS & TRNG_STATUS_VALID), "no data while disabled");

    trng_enable();
    check(TRNG_CTRL == 1, "CTRL.EN reads back");
    for (int i = 0; i < 8; i++)
        check(trng_read(&w[i]) == 0, "trng_read without health failure");

    int distinct = 1;
    for (int i = 0; i < 8; i++)
        for (int j = i + 1; j < 8; j++)
            if (w[i] == w[j])
                distinct = 0;
    check(distinct, "eight different words");

    // ones in 256 bits: expected 128, a working source stays well within 96..160
    int ones = 0;
    for (int i = 0; i < 8; i++)
        ones += __builtin_popcount(w[i]);
    printf("ones in 256 bits: %d\n", ones);
    check(ones > 96 && ones < 160, "bit balance");

    // reading DATA takes the word
    uint32_t t = TRNG_DATA;
    (void)t;
    check(!(TRNG_STATUS & TRNG_STATUS_VALID), "DATA read clears VALID");

    trng_disable();
    check((TRNG_STATUS & TRNG_STATUS_FAIL) == 0, "no health failure");

    // bad offset: load access fault (mcause 5)
    SET_MTVEC_DIRECT_MODE();
    last_mcause = 0;
    t = REG32(TRNG_BASE + 0xC);
    check(last_mcause == 5, "SLVERR on a bad offset");

    printf("%s\n", errors ? "trng test FAILED" : "trng test ok");
    return errors ? 1 : 0;
}
