"""Program a bitstream over JTAG and log the board's UART output, on Windows.

The Windows counterpart of scripts/fpga_run.sh for a bitstream made by
scripts/fpga_win_build.sh (program in the block RAMs, no bootloader). Run it
with Python on Windows (pip install pyserial): WSL does not see the board's
USB serial port.

    py fpga_run_win.py <bitstream> [--board nexys4ddr|nexysvideo] [--port COMx]
                       [--until "text|other text"] [--timeout s] [--log file]

The serial port is opened before programming, so nothing the program prints
right after configuration is lost. Stops at a line that contains one of the
--until texts (exit code 0), or after --timeout seconds (exit code 1).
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


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("bit")
    ap.add_argument("--board", default="nexys4ddr")
    ap.add_argument("--port")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--until", default="shared secrets|health test failed",
                    help="stop after a line that contains one of these texts (separated by |)")
    ap.add_argument("--timeout", type=float, default=120)
    ap.add_argument("--log", default="board.log")
    args = ap.parse_args()

    if not os.path.isfile(args.bit):
        sys.exit("no such bitstream: " + args.bit)
    vivado = find_vivado()
    tcl = find_program_tcl(args.bit)
    port = args.port or find_port()
    print("UART on", port, flush=True)
    ser = serial.Serial(port, args.baud, timeout=0.2)
    ser.reset_input_buffer()

    result = []
    t = threading.Thread(target=program, args=(vivado, tcl, args.board, args.bit, result))
    t.start()

    until = [u for u in args.until.split("|") if u]
    buf = b""
    done = False
    t0 = time.time()
    with open(args.log, "w", encoding="utf-8") as log:
        while not done and time.time() - t0 < args.timeout:
            if not t.is_alive() and result and result[0].returncode != 0:
                break
            buf += ser.read(256)
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                text = line.decode("utf-8", "replace").rstrip("\r")
                print(text, flush=True)
                log.write(text + "\n")
                if any(u in text for u in until):
                    done = True
    t.join()
    ser.close()
    if result and result[0].returncode != 0:
        sys.exit(1)
    if not done:
        sys.exit(f"stopped after {args.timeout:.0f} s without a line containing {until}")


if __name__ == "__main__":
    main()
