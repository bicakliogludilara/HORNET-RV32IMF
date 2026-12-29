# Raw TRNG bits for entropy measurement (scripts/trng_collect.py is the host side).
#   make                      program for the board (UART at 115200 baud)
#   make sim-check            simulation: 8 blocks through the testbench, then
#                             the same checks as for the board's data
DUMP_WORDS ?= 4096
CFLAGS += -DDUMP_WORDS=$(DUMP_WORDS) $(if $(DUMP_BAUD),-DDUMP_BAUD=$(DUMP_BAUD)) \
          $(if $(DUMP_AUTO),-DDUMP_AUTO=$(DUMP_AUTO))
OUT ?= build$(if $(DUMP_AUTO),/sim$(DUMP_AUTO))
include ../../common.mk

# In simulation the program sends SIM_BLOCKS blocks without commands (8 blocks
# = 1 Mbit, the minimum of the NIST tool) with the UART at 5 Mbaud (10 cycles
# per bit), so that it takes minutes, not hours. The entropy source is the
# testbench model there: this checks the path, not the randomness of the
# board. SIM_EXTRA=+trng_stuck gives a stuck source; NIST=<path of ea_non_iid>
# also runs the NIST estimator.
SIM_BLOCKS ?= 8
SIM_OUT     = build/sim$(SIM_BLOCKS)
sim-check:
	@mkdir -p $(SIM_OUT)
	$(MAKE) sim DUMP_BAUD=5000000 DUMP_AUTO=$(SIM_BLOCKS) \
	    SIM_ARGS="+uart_hex +timeout=2000000000 $(SIM_EXTRA)" > $(SIM_OUT)/sim.log || true
	python3 $(HORNET_ROOT)/scripts/trng_collect.py --from-sim $(SIM_OUT)/sim.log --out $(SIM_OUT)/sim-trng \
	    $(if $(NIST),--nist $(NIST))
