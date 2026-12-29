# Raw TRNG output and entropy measurement

`main.c` sends blocks of raw bits of the TRNG (`rtl/soc/axil_trng.v`) over
the UART; `scripts/trng_collect.py` receives them, writes them in the input
format of the NIST SP 800-90B entropy assessment tools and prints simple
statistics. The bits are neither conditioned nor stopped by the health
tests: the point is to measure the source itself.

The health-test cutoffs of the TRNG assume a min-entropy of 0.5 bit per
sample. This measurement checks that assumption on the board; with another
measured value, `RCT_CUTOFF` and `APT_CUTOFF` of `axil_trng.v` should be
recomputed (SP 800-90B, sections 4.4.1 and 4.4.2).

## NIST tool (once, in WSL or Linux)

```bash
sudo apt-get install -y libbz2-dev libdivsufsort-dev libjsoncpp-dev libssl-dev libmpfr-dev libgmp-dev
git clone https://github.com/usnistgov/SP800-90B_EntropyAssessment.git ~/SP800-90B_EntropyAssessment
make -C ~/SP800-90B_EntropyAssessment/cpp non_iid iid
```

## Simulation

```bash
make sim-check NIST=~/SP800-90B_EntropyAssessment/cpp/ea_non_iid
```

1 Mbit through the SoC testbench (UART at 5 Mbaud, about a minute and a
half). The source is the testbench's behavioural model there, so this checks
the path, not the board. `SIM_EXTRA=+trng_stuck` gives a stuck source: every
block then reports a health failure (status 6).

## On the board

With a bitstream that contains the bootloader (the program in the bitstream
does not matter, see `sw/examples/mlkem/README.md`):

```bash
# in WSL: build the program and put it next to the staged files
make && cp build/trng_dump.elf /mnt/c/hornet-fpga/
```

```bash
# on Windows, in C:\hornet-fpga; --until "" leaves the port free after loading
py fpga_run_win.py out\nexys4ddr-mlkem-boot\hornet_nexys4ddr.bit --elf trng_dump.elf --until ""
py trng_collect.py --port COM5 --bits 1048576 --out board
```

`fpga_run_win.py` prints the COM port it found; give the same one to
`trng_collect.py`.

`trng_collect.py` asks for 8 blocks of 131072 bits (16 KB, about 1.5 s
each at 115200 baud) and writes `board.raw` (the words as received) and
`board.bits` (one sample per byte, the NIST input format). Then, in WSL:

```bash
~/SP800-90B_EntropyAssessment/cpp/ea_non_iid -a board.bits 1
```

`H_original` is the estimated min-entropy per sample. With `--nist <path of
ea_non_iid>` (Linux) `trng_collect.py` runs it itself.

The words of one block are consecutive output of the TRNG; between blocks,
while a block is sent, bits are lost. For the restart test of SP 800-90B
(1000 runs from power-up) this program is not enough.

## Results (simulation, behavioural model)

| Data | Ones | Health tests | NIST non-IID H_original |
|---|---|---|---|
| 1 048 576 bits, model | 0.5009 | no failure | 0.848 |
| 131 072 bits, `+trng_stuck` | 1.0000 | RCT and APT failed | |

For comparison, the same estimator gives 0.909 for 1 Mbit from the
operating system's generator: on binary data its most pessimistic test
(compression) stays well below 1 even for ideal data.
