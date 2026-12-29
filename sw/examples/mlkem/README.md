# ML-KEM (Kyber) on HORNET

The reference implementation of CRYSTALS-Kyber
([pq-crystals/kyber](https://github.com/pq-crystals/kyber), `ref/`) running
bare metal on HORNET: key generation, encapsulation and decapsulation, with
the cycle count of each step and a check that both sides get the same shared
secret. A known-answer test compares the results with the reference vectors.

ML-KEM (FIPS 203) is the standardised form of Kyber. The reference code here
is the Kyber version of the pq-crystals repository; its parameter sets are
those of ML-KEM-512, -768 and -1024.

## Files

| File | Purpose |
|---|---|
| `cbd.c` … `verify.h`, `fips202.*`, `api.h`, `LICENSE-kyber` | Kyber reference code, unchanged |
| `main.c` | demo: keypair, encaps, decaps, cycle counts, shared-secret check |
| `randombytes_prng.c` | `randombytes()` from a fixed-seed xoshiro128** generator: reproducible, **not secure** |
| `randombytes_trng.c` | `randombytes()` from the TRNG peripheral (`rtl/soc/axil_trng.v`), conditioned with SHAKE256 |
| `kat.c`, `kat_check.py` | known-answer test against the `test_vectors` program of the reference repository |

## Simulation

```bash
make sim                      # ML-KEM-512, PRNG
make sim KYBER_K=3            # ML-KEM-768 (KYBER_K=4: ML-KEM-1024)
make sim RNG=trng             # randomness from the TRNG
make sim RNG=trng SIM_ARGS=+trng_stuck   # stuck entropy source: must stop with FAIL 0x200
```

`make sim` passes when the shared secrets of both sides are equal.

## Randomness

The reference code takes all its randomness from `randombytes()`, which on
Linux reads the operating system. Bare metal has none, so it is chosen at
build time with `RNG`:

- `prng` (default): xoshiro128** with a fixed seed. Every run gives the same
  keys, which is useful for debugging and for comparing runs, but the keys
  are predictable: never for real use.
- `trng`: 512 raw bits of the hardware TRNG are hashed with SHAKE256 into a
  256-bit key; every call mixes in 64 fresh bits and replaces the key after
  use. If a health test of the TRNG fails, the program stops instead of
  making keys. See the TRNG section of [`docs/peripherals.md`](../../../docs/peripherals.md).

In simulation the TRNG's ring oscillators are replaced by a behavioural
model, so only the logic is tested there; the entropy of the source has to
be measured on the board.

## Known-answer test

```bash
make kat KYBER_K=2            # KYBER_DIR=<pq-crystals/kyber clone>, default ~/kyber
```

It builds and runs `test_vectors` of the reference repository on the host,
runs the same deterministic test (10 iterations, `KAT_ITERATIONS=`) on
HORNET and compares the SHA3-256 hashes of every key, ciphertext and shared
secret: `KAT OK: 10 iterations, 60 values identical to the reference`.

## Results (simulation, cycles)

| | keypair | encaps | decaps |
|---|---|---|---|
| ML-KEM-512, PRNG | 911 831 | 1 044 553 | 1 258 480 |
| ML-KEM-768, PRNG | 1 506 484 | 1 712 042 | 1 994 445 |
| ML-KEM-1024, PRNG | 2 366 172 | 2 607 381 | 2 965 104 |
| ML-KEM-512, TRNG | 990 920 | 1 069 160 | 1 258 653 |
| ML-KEM-768, TRNG | 1 585 551 | 1 737 696 | 1 994 593 |
| ML-KEM-1024, TRNG | 2 445 382 | 2 631 458 | 2 965 395 |

At 50 MHz ML-KEM-512 takes about 18 ms for keypair, 21 ms for encaps and
25 ms for decaps. With the TRNG, keypair is about 80 000 cycles slower:
the first call waits for 512 raw bits at one bit per 64 cycles. Decaps uses
no randomness. TRNG counts vary by a few cycles from run to run. Code size
about 25 KB; the stack is 32 KB (`STACK_SIZE`).

## On the board

From the repository root, with Vivado on the same Linux host:

```bash
make fpga-build FPGA_PROG=sw/examples/mlkem   # Nexys 4 DDR; BOARD=nexysvideo
make fpga-program FPGA_PROG=sw/examples/mlkem
```

The program uses the `RNG` and `KYBER_K` set in its Makefile; edit them or
build the images by hand for another choice. The UART runs at 115200 baud;
press CPU_RESET to run it again.

### Vivado on Windows, repository in WSL

```bash
# in WSL: build the program, copy the files to a Windows folder, run Vivado there (about 10 min)
scripts/fpga_win_build.sh sw/examples/mlkem /mnt/c/hornet-fpga RNG=trng KYBER_K=2
```

```bash
# on Windows (Python with pyserial: WSL does not see the board's USB serial port)
py C:\hornet-fpga\fpga_run_win.py C:\hornet-fpga\out\nexys4ddr-mlkem\hornet_nexys4ddr.bit
```

`fpga_run_win.py` opens the board's serial port, programs the bitstream over
JTAG and prints the output until the shared-secret line. Set `BOARD=nexysvideo`
for the Nexys Video, and `--board nexysvideo` when programming it.

Every program in the block RAMs needs its own bitstream (about 10 minutes).
With `BOOTLOADER=1` the bitstream also holds the UART bootloader; other
programs are then loaded in seconds:

```bash
# in WSL: one bitstream with the bootloader (and ML-KEM-512 as the program it starts by default)
BOOTLOADER=1 scripts/fpga_win_build.sh sw/examples/mlkem /mnt/c/hornet-fpga RNG=trng KYBER_K=2
# other programs, e.g. ML-KEM-768 and the known-answer test
make -C sw/examples/mlkem KYBER_K=3 RNG=trng OUT=build/k3 && cp sw/examples/mlkem/build/k3/mlkem.elf /mnt/c/hornet-fpga/mlkem768.elf
make -C sw/examples/mlkem MODE=kat KYBER_K=2 OUT=build/kat2 && cp sw/examples/mlkem/build/kat2/mlkem.elf /mnt/c/hornet-fpga/kat512.elf
```

```bash
# on Windows, in C:\hornet-fpga: program the board and load the ELF through the bootloader
py fpga_run_win.py out\nexys4ddr-mlkem-boot\hornet_nexys4ddr.bit --elf mlkem768.elf
py fpga_run_win.py x --no-program --elf kat512.elf --until "KAT done" --log kat512.log
```

With `--no-program` press CPU_RESET on the board when asked. `kat_check.py`
then compares `kat512.log` with the reference vectors as in simulation
(`python3 kat_check.py /mnt/c/hornet-fpga/kat512.log ~/kyber/tvecs512` in WSL).
The programs must fit below the bootloader (60 KB of IMEM); the bootloader
refuses anything above.
