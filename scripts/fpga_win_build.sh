#!/bin/bash
# Bitstream with Vivado on Windows, from the repository in WSL.
#
# `make fpga-build` expects Vivado on the same (Linux) host. When the
# repository and the RISC-V tools are in WSL and Vivado is installed on
# Windows, this script builds the program in WSL, copies what Vivado needs
# (rtl/, fpga/, the memory images, scripts/fpga_run_win.py) to a folder on a
# Windows drive and runs Vivado there through WSL's Windows interop.
#
#   scripts/fpga_win_build.sh <program dir> <windows folder> [make variables ...]
#
#   scripts/fpga_win_build.sh sw/examples/mlkem /mnt/c/hornet-fpga RNG=trng KYBER_K=2
#
# Result: <windows folder>/out/<board>-<program>/hornet_<board>.bit, with the
# Vivado log and reports beside it. Environment:
#   BOARD       nexys4ddr (default) or nexysvideo
#   ISA         rv32imf (default), rv32im or rv32i
#   VIVADO_WIN  vivado.bat (default: the newest C:\Xilinx\Vivado\<version>\bin\vivado.bat)
#   STAGE_ONLY  1: only copy the files, do not run Vivado
#   BOOTLOADER  1: add the UART bootloader (sw/bootloader) at the top of IMEM
#               and start there; then fpga_run_win.py --elf loads other
#               programs without a new bitstream. The out folder is then
#               <board>-<program>-boot.
# The program image is the initial content of the block RAMs.
set -e
[ $# -ge 2 ] || { sed -n '2,24p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
prog=$(realpath "$1")
dest=$(realpath -m "$2")
shift 2
board=${BOARD:-nexys4ddr}
isa=${ISA:-rv32imf}
root=$(cd "$(dirname "$0")/.." && pwd)

case "$dest" in
    /mnt/[a-z]/*) ;;
    *) echo "error: $dest is not on a Windows drive (/mnt/c/...); Vivado on Windows cannot read it" >&2; exit 1 ;;
esac
[ -f "$root/fpga/$board/board.tcl" ] || { echo "error: unknown board $board" >&2; exit 1; }

if [ -z "$VIVADO_WIN" ]; then
    VIVADO_WIN=$(ls -d /mnt/c/Xilinx/Vivado/*/bin/vivado.bat /mnt/c/AMDDesignTools/*/Vivado/bin/vivado.bat \
                 2>/dev/null | sort -V | tail -1)
fi
if [ -z "$STAGE_ONLY" ] && [ ! -f "$VIVADO_WIN" ]; then
    echo "error: vivado.bat not found; set VIVADO_WIN=/mnt/c/.../vivado.bat" >&2
    exit 1
fi

# program images
pout=build/win-fpga-$isa
make -s -C "$prog" ISA="$isa" OUT="$pout" "$@"
. "$prog/$pout/mem.cfg"
name=$PROG
boot_addr=0
if [ "$BOOTLOADER" = 1 ]; then
    name=$PROG-boot
    boot_addr=$((IMEM_SIZE - 0x1000))
fi
out=$dest/out/$board-$name

# files for Vivado
mkdir -p "$dest/img/$name" "$out"
rm -rf "$dest/rtl" "$dest/fpga"
cp -r "$root/rtl" "$root/fpga" "$dest/"
cp "$root/scripts/fpga_run_win.py" "$root/scripts/hornet_load.py" "$root/scripts/trng_collect.py" "$dest/"
cp "$prog/$pout/mem.cfg" "$dest/img/$name/"
if [ "$BOOTLOADER" = 1 ]; then
    # the bootloader is built for the same memory sizes; elf2hex refuses overlaps
    bdir=build/win-$isa-$IMEM_SIZE-$DMEM_SIZE
    make -s -C "$root/sw/bootloader" ISA="$isa" IMEM_SIZE="$IMEM_SIZE" DMEM_SIZE="$DMEM_SIZE" OUT="$bdir"
    boot=$root/sw/bootloader/$bdir/bootloader.elf
    python3 "$root/scripts/elf2hex.py" "$boot" "$prog/$pout/$PROG.elf" "$dest/img/$name/imem.hex" \
        --base 0 --size "$IMEM_SIZE" --pad
    python3 "$root/scripts/elf2hex.py" "$boot" "$prog/$pout/$PROG.elf" "$dest/img/$name/dmem.hex" \
        --base 0x10000000 --size "$DMEM_SIZE" --pad
else
    cp "$prog/$pout/imem.hex" "$prog/$pout/dmem.hex" "$dest/img/$name/"
fi
echo "staged in $dest ($name: IMEM $IMEM_SIZE, DMEM $DMEM_SIZE, CLK_DIV $PROG_CLK_DIV, $isa, boot at $(printf 0x%x $boot_addr))"
[ -z "$STAGE_ONLY" ] || exit 0

case "$isa" in
    rv32imf) rv_m=1 rv_f=1 ;;
    rv32im)  rv_m=1 rv_f=0 ;;
    rv32i)   rv_m=0 rv_f=0 ;;
    *) echo "error: unknown ISA $isa" >&2; exit 1 ;;
esac
w() { wslpath -w "$1"; }
echo "Vivado: $(w "$VIVADO_WIN"), output in $(w "$out") (takes about 10 minutes)"
# cmd.exe needs a Windows working directory
cd "$out"
cmd.exe /c "$(w "$VIVADO_WIN")" -mode batch -nojournal -log vivado.log \
    -source "$(w "$dest/fpga/common/build.tcl")" -tclargs "$board" "$(w "$out")" \
    "$(w "$dest/img/$name/imem.hex")" "$(w "$dest/img/$name/dmem.hex")" \
    "$IMEM_SIZE" "$DMEM_SIZE" "${PROG_CLK_DIV:-20}" "$boot_addr" "$rv_m" "$rv_f" < /dev/null > /dev/null || true
grep "^RESULT" vivado.log || { tail -20 vivado.log; exit 1; }
if grep -q "timing NOT met" vivado.log || [ ! -f "hornet_$board.bit" ]; then
    exit 1
fi
echo "bitstream: $(w "$out/hornet_$board.bit")"
