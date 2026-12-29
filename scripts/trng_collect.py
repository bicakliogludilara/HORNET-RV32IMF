#!/usr/bin/env python3
"""Collects raw TRNG bits from sw/examples/trng_dump and prepares them for the
NIST SP 800-90B entropy assessment.

  trng_collect.py --port COM5 --bits 1000000 --out board      (from the board)
  trng_collect.py --from-sim sim.log --out sim                (from a simulation log, +uart_hex)

Writes <out>.raw (the TRNG words as received, little-endian) and <out>.bits
(one sample per byte, 0 or 1, in the order the TRNG produced them: the input
format of the NIST tools), then prints simple statistics: the share of ones,
the longest run, the serial correlation, the health-test flags of each block.
With --nist <ea_non_iid> it also runs the NIST non-IID estimator:

  ea_non_iid -a <out>.bits 1

Its "H_original" is the min-entropy per sample. The health-test cutoffs of
rtl/soc/axil_trng.v assume 0.5 bit per sample: the measured value must not be
lower. On the board the program must be running (in the bitstream, or loaded
with scripts/hornet_load.py) and nothing else may use the serial port.
"""
import argparse
import os
import re
import struct
import subprocess
import sys
import time
import zlib

MAGIC = b"TRNG"


def parse_frames(data):
    """Splits the byte stream into blocks: (words, status). Text before a
    frame (the program's greeting) is skipped."""
    blocks = []
    pos = 0
    while True:
        i = data.find(MAGIC, pos)
        if i < 0 or len(data) - i < 12:
            break
        nbytes, status = struct.unpack_from("<II", data, i + 4)
        end = i + 12 + nbytes + 4
        if end > len(data):
            sys.exit("incomplete block at byte %d (%d of %d bytes)" % (i, len(data) - i - 12, nbytes))
        payload = data[i + 12:i + 12 + nbytes]
        (crc,) = struct.unpack_from("<I", data, i + 12 + nbytes)
        if zlib.crc32(payload) & 0xffffffff != crc:
            sys.exit("CRC error in block %d" % len(blocks))
        blocks.append((payload, status))
        pos = end
    return blocks


def read_board(port, baud, nbits, timeout):
    import serial
    blocks = []
    have = 0
    with serial.Serial(port, baud, timeout=timeout) as ser:
        ser.reset_input_buffer()
        while have < nbits:
            ser.write(b"r")
            head = b""
            t0 = time.time()
            # skip anything before the frame (greeting text)
            while not head.endswith(MAGIC):
                c = ser.read(1)
                if not c:
                    sys.exit("no answer from trng_dump on %s (is it running?)" % port)
                head = (head + c)[-4:]
                if time.time() - t0 > timeout:
                    sys.exit("no frame from trng_dump")
            rest = ser.read(8)
            nbytes, _ = struct.unpack("<II", rest)
            body = ser.read(nbytes + 4)
            if len(body) != nbytes + 4:
                sys.exit("block cut off after %d of %d bytes" % (len(body), nbytes + 4))
            blocks += parse_frames(MAGIC + rest + body)
            have += nbytes * 8
            print("block %d: %d bits, status %d" % (len(blocks), nbytes * 8, blocks[-1][1]), flush=True)
        ser.write(b"q")
    return blocks


def read_sim(path):
    data = bytearray()
    with open(path, errors="replace") as f:
        for line in f:
            m = re.match(r"UART byte ([0-9a-f]{2})\s*$", line)
            if m:
                data.append(int(m.group(1), 16))
    if not data:
        sys.exit("no 'UART byte' lines in %s (run the simulation with +uart_hex)" % path)
    return bytes(data)


def to_bits(blocks):
    """The TRNG shifts each new bit in at the bottom, so the oldest bit of a
    word is its MSB."""
    bits = bytearray()
    for payload, _ in blocks:
        for (w,) in struct.iter_unpack("<I", payload):
            bits += bytes((w >> (31 - i)) & 1 for i in range(32))
    return bytes(bits)


def stats(bits, blocks):
    n = len(bits)
    ones = sum(bits)
    run = best = 1
    for a, b in zip(bits, bits[1:]):
        run = run + 1 if a == b else 1
        best = max(best, run)
    # lag-1 serial correlation of the 0/1 sequence
    m = ones / n
    var = m * (1 - m)
    corr = (sum(a * b for a, b in zip(bits, bits[1:])) / (n - 1) - m * m) / var if var else float("nan")
    fails = [i for i, (_, s) in enumerate(blocks) if s]
    print("samples:          %d in %d blocks" % (n, len(blocks)))
    print("ones:             %.4f (ideal 0.5)" % m)
    print("longest run:      %d (random data: about %d)" % (best, n.bit_length()))
    print("serial corr.:     %+.4f (ideal 0)" % corr)
    print("health failures:  %s" % ("none" if not fails else
                                    ", ".join("block %d status %d" % (i, blocks[i][1]) for i in fails)))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--port", help="serial port of the board (COM5, /dev/ttyUSB1)")
    src.add_argument("--from-sim", metavar="LOG", help="simulation output with +uart_hex")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--bits", type=int, default=1048576, help="samples to collect (NIST needs 1000000)")
    ap.add_argument("--timeout", type=float, default=10)
    ap.add_argument("--out", required=True, help="output name without extension")
    ap.add_argument("--nist", metavar="EA_NON_IID", help="path of ea_non_iid: run it on the data")
    a = ap.parse_args()

    if a.port:
        blocks = read_board(a.port, a.baud, a.bits, a.timeout)
    else:
        blocks = parse_frames(read_sim(a.from_sim))
    if not blocks:
        sys.exit("no TRNG blocks found")

    bits = to_bits(blocks)
    with open(a.out + ".raw", "wb") as f:
        for payload, _ in blocks:
            f.write(payload)
    with open(a.out + ".bits", "wb") as f:
        f.write(bits)
    print("wrote %s.raw and %s.bits" % (a.out, a.out))
    stats(bits, blocks)
    if len(bits) < 1000000:
        print("note: the NIST tools need at least 1000000 samples")
    if a.nist:
        r = subprocess.run([a.nist, "-a", os.path.basename(a.out + ".bits"), "1"],
                           cwd=os.path.dirname(os.path.abspath(a.out + ".bits")),
                           capture_output=True, text=True)
        out = [l for l in r.stdout.splitlines() if "H_original" in l or "rror" in l]
        print("NIST non-IID:     " + (out[-1].strip() if out else r.stdout + r.stderr))


if __name__ == "__main__":
    main()
