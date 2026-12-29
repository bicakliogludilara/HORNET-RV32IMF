// Raw TRNG output for entropy measurement.
//
// Sends blocks of raw TRNG bits over the UART, for scripts/trng_collect.py,
// which writes them to a file for the NIST SP 800-90B entropy assessment.
// The bits are not conditioned and the health tests do not stop the dump:
// the point is to measure the source itself, failures included.
//
// Commands (one byte from the host):
//   'r'  capture DUMP_WORDS words back to back, then send
//        "TRNG" nbytes status data[nbytes] crc32      (words little-endian)
//        status: STATUS register after the capture (bit 1 RCT_FAIL, bit 2
//        APT_FAIL); the failure flags are cleared after each block
//   'q'  exit
// Built with DUMP_AUTO=<n> (simulation) it sends n blocks without commands
// and exits.
// The words of one block are consecutive TRNG output (the CPU reads each word
// long before the next is complete); between blocks bits are lost while the
// block is sent.
#include <stdint.h>
#include <stdio.h>
#include "hornet.h"
#include "uart.h"
#include "trng.h"

#ifndef DUMP_WORDS
#define DUMP_WORDS 4096      // 16 KB, 131072 bits per block
#endif

static uint32_t buf[DUMP_WORDS];
static uint32_t crc;

static void send(uint8_t b)
{
    uart_transmit_byte(&uart0, b);
    crc ^= b;
    for (int i = 0; i < 8; i++)
        crc = (crc >> 1) ^ (0xedb88320u & -(crc & 1u));
}

static void send_word(uint32_t w)
{
    for (int i = 0; i < 4; i++)
        send((uint8_t)(w >> (8 * i)));
}

static void dump_block(void)
{
    // capture first, so the UART does not slow down the reads
    for (int i = 0; i < DUMP_WORDS; i++) {
        while (!(TRNG_STATUS & TRNG_STATUS_VALID))
            ;
        buf[i] = TRNG_DATA;
    }
    uint32_t status = TRNG_STATUS & TRNG_STATUS_FAIL;

    send('T'); send('R'); send('N'); send('G');
    send_word(DUMP_WORDS * 4);
    send_word(status);
    crc = 0xffffffffu;
    for (int i = 0; i < DUMP_WORDS; i++)
        send_word(buf[i]);
    send_word(crc ^ 0xffffffffu);
    trng_clear_fail();
}

int main(void)
{
#ifdef DUMP_BAUD
    uart_wait_tx_idle(&uart0);
    uart_set_baud(&uart0, DUMP_BAUD);
#endif
    trng_enable();
    printf("trng_dump ready: %d words per block\n", DUMP_WORDS);
#ifdef DUMP_AUTO
    for (int n = 0; n < DUMP_AUTO; n++)
        dump_block();
#else
    for (;;) {
        uint8_t c = uart_receive_byte(&uart0);
        if (c == 'r')
            dump_block();
        else if (c == 'q')
            break;
    }
#endif
    uart_wait_tx_idle(&uart0);
    trng_disable();
    return 0;
}
