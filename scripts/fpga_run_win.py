"""Program a bitstream over JTAG and log the board's UART output, on Windows.

The Windows counterpart of scripts/fpga_run.sh for a bitstream made by
scripts/fpga_win_build.sh. Run it with Python on Windows (pip install
pyserial pyelftools): WSL does not see the board's USB serial port.

    py fpga_run_win.py <bitstream> [--board nexys4ddr|nexysvideo] [--port COMx]
                       [--elf prog.elf [--no-program]]
                       [--until "text|other text"] [--timeout s] [--log file]

The serial port is opened before programming, so nothing the program prints
right after configuration is lost. Stops at a line that contains one of the
--until texts (exit code 0), or after --timeout seconds (exit code 1).

With --elf the bitstream must contain the bootloader (fpga_win_build.sh with
BOOTLOADER=1): programming resets the board into the bootloader, which then
loads and starts the ELF (hornet_load.py, next to this script, does the
loading). With --no-program the board is not programmed: press CPU_RESET
instead. --until "" stops right after the program has been started, which
leaves the serial port to another tool such as trng_collect.py.
"""
import argparse
import glob
import os
import subprocess
import sys
import threading
import time

import serial
import serial.tools.list_ports


def find_vivado():
    if os.environ.get("VIVADO_WIN"):
        return os.environ["VIVADO_WIN"]
    found = glob.glob(r"C:\Xilinx\Vivado\*\bin\vivado.bat") + \
        glob.glob(r"C:\AMDDesignTools\*\Vivado\bin\vivado.bat")
    if not found:
        sys.exit("vivado.bat not found; set VIVADO_WIN")
    return sorted(found)[-1]


def find_program_tcl(bit):
    """fpga/common/program.tcl in a folder above the bitstream (the staging
    folder of fpga_win_build.sh) or in the repository of this script."""
    for d in (os.path.dirname(os.path.abspath(bit)), os.path.dirname(os.path.abspath(__file__))):
        while True:
            cand = os.path.join(d, "fpga", "common", "program.tcl")
            if os.path.isfile(cand):
                return cand
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    sys.exit("fpga/common/program.tcl not found above " + bit)


def find_port():
    """The USB-UART bridge of the Digilent boards is an FTDI chip (vendor id
    0x0403). The JTAG interface of the same chip is not a COM port, so the
    one listed is the UART."""
    ports = [p for p in serial.tools.list_ports.comports() if p.vid == 0x0403]
    if not ports:
        others = [p.device for p in serial.tools.list_ports.comports()]
        sys.exit(f"no FTDI serial port (ports: {others}); is the board on and connected? "
                 "Otherwise give --port")
    if len(ports) > 1:
        print("several FTDI ports:", [p.device for p in ports], "- using the last; else give --port")
    return sorted(ports, key=lambda p: p.device)[-1].device


def program(vivado, tcl, board, bit, result):
    cmd = [vivado, "-mode", "batch", "-nojournal", "-nolog",
           "-source", tcl, "-tclargs", board, os.path.abspath(bit)]
    print("programming", bit, flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True)
    result.append(r)
    if r.returncode != 0:
        print("".join(line + "\n" for line in r.stdout.splitlines() if "ERROR" in line), end="")
        print("programming failed", flush=True)
    else:
        print("programmed", flush=True)


def load_elf(ser, elf, wait, prog_result, prog_thread):
    """Calls the bootloader (it listens for about a second after reset) and
    sends the ELF. hornet_load.py lies next to this script."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import hornet_load
    entry, segs = hornet_load.segments(elf)
    print("waiting for the bootloader ...", flush=True)
    t0 = time.time()
    ser.timeout = 0.05
    while True:
        ser.write(b"HB")
        if ser.read(1) == b"R":
            break
        if prog_thread and not prog_thread.is_alive() and prog_result and prog_result[0].returncode != 0:
            sys.exit(1)
        if time.time() - t0 > wait:
            sys.exit("no answer from the bootloader (bitstream built with BOOTLOADER=1?)")
    ser.reset_input_buffer()
    ser.timeout = 2
    for cmd, addr in hornet_load.commands(entry, segs):
        ser.write(cmd)
        r = ser.read(1)
        if r != b"K":
            sys.exit("bootloader answered %r at 0x%08x" % (r, addr))
    ser.timeout = 0.2
    print("loaded %s (%d bytes), started at 0x%08x" % (elf, sum(len(d) for _, d in segs), entry), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("bit", help="bitstream (ignored with --no-program)")
    ap.add_argument("--board", default="nexys4ddr")
    ap.add_argument("--port")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--elf", help="load this program through the bootloader")
    ap.add_argument("--no-program", action="store_true", help="do not program the bitstream (press CPU_RESET)")
    ap.add_argument("--wait", type=float, default=180, help="seconds to wait for the bootloader")
    ap.add_argument("--until", default="shared secrets|health test failed",
                    help="stop after a line that contains one of these texts (separated by |)")
    ap.add_argument("--timeout", type=float, default=120)
    ap.add_argument("--log", default="board.log")
    args = ap.parse_args()

    if args.no_program and not args.elf:
        sys.exit("--no-program needs --elf")
    if not args.no_program and not os.path.isfile(args.bit):
        sys.exit("no such bitstream: " + args.bit)
    if args.elf and not os.path.isfile(args.elf):
        sys.exit("no such ELF: " + args.elf)
    port = args.port or find_port()
    print("UART on", port, flush=True)
    ser = serial.Serial(port, args.baud, timeout=0.2)
    ser.reset_input_buffer()

    result = []
    t = None
    if not args.no_program:
        t = threading.Thread(target=program, args=(find_vivado(), find_program_tcl(args.bit),
                                                   args.board, args.bit, result))
        t.start()
    elif args.elf:
        print("press CPU_RESET on the board", flush=True)
    if args.elf:
        load_elf(ser, args.elf, args.wait, result, t)

    until = [u for u in args.until.split("|") if u]
    buf = b""
    done = not until
    t0 = time.time()
    with open(args.log, "w", encoding="utf-8") as log:
        while not done and time.time() - t0 < args.timeout:
            if t and not t.is_alive() and result and result[0].returncode != 0:
                break
            buf += ser.read(256)
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                text = line.decode("utf-8", "replace").rstrip("\r")
                print(text, flush=True)
                log.write(text + "\n")
                if any(u in text for u in until):
                    done = True
    if t:
        t.join()
    ser.close()
    if result and result[0].returncode != 0:
        sys.exit(1)
    if not done:
        sys.exit(f"stopped after {args.timeout:.0f} s without a line containing {until}")


if __name__ == "__main__":
    main()
