#!/usr/bin/env python3
"""Compare the ML-KEM known-answer test output of HORNET with the reference.

usage: kat_check.py <uart.log> <tvecs file>

<tvecs file> is the output of test/test_vectors<512|768|1024> of the Kyber
reference repository (its SHA-256 is listed in that repository's SHA256SUMS).
HORNET prints the SHA3-256 hash of every value; this script hashes the same
values from the reference file and compares them one by one.
"""
import hashlib
import sys

# order of the values in one iteration: reference label -> HORNET label
FIELDS = [
    ("Public Key", "pk"),
    ("Secret Key", "sk"),
    ("Ciphertext", "ct"),
    ("Shared Secret B", "ssb"),
    ("Shared Secret A", "ssa"),
    ("Pseudorandom shared Secret A", "ssr"),
]


def read_hornet(path):
    """Return (expected iteration count, list of iterations, each a dict label -> hash)."""
    expected = None
    iterations = []
    for line in open(path, encoding="ascii", errors="replace"):
        line = line.strip()
        if line.startswith("UART: "):
            line = line[len("UART: "):]
        parts = line.split()
        if len(parts) == 3 and parts[0] == "KAT" and parts[2].isdigit():
            expected = int(parts[2])
        elif len(parts) == 1 and parts[0].isdigit():
            iterations.append({})
        elif len(parts) == 2 and iterations and parts[0] in dict((h, r) for r, h in FIELDS):
            iterations[-1][parts[0]] = parts[1]
    return expected, iterations


def read_reference(path, count):
    """Return the first <count> iterations of the reference vectors, hashed."""
    iterations = []
    current = {}
    labels = dict(FIELDS)
    with open(path, encoding="ascii") as f:
        for line in f:
            name, _, value = line.rstrip("\n").rpartition(": ")
            if name not in labels:
                continue
            digest = hashlib.sha3_256(bytes.fromhex(value)).hexdigest()
            current[labels[name]] = digest
            if name == FIELDS[-1][0]:
                iterations.append(current)
                current = {}
                if len(iterations) == count:
                    break
    return iterations


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    expected, hornet = read_hornet(sys.argv[1])
    if not hornet:
        sys.exit("no KAT output in " + sys.argv[1])
    if expected != len(hornet):
        print(f"KAT FAIL: {len(hornet)} of {expected} iterations in the log (simulation cut short?)")
        sys.exit(1)
    reference = read_reference(sys.argv[2], len(hornet))

    errors = 0
    for i, (got, want) in enumerate(zip(hornet, reference)):
        for _, label in FIELDS:
            if got.get(label) != want.get(label):
                print(f"iteration {i}: {label} differs")
                errors += 1
    checked = len(hornet) * len(FIELDS)
    if errors:
        print(f"KAT FAIL: {errors} of {checked} values differ")
        sys.exit(1)
    print(f"KAT OK: {len(hornet)} iterations, {checked} values identical to the reference")


if __name__ == "__main__":
    main()
