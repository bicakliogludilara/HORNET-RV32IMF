# ML-KEM (Kyber reference implementation) on HORNET.
#
#   make sim                         ML-KEM-512 demo in simulation
#   make sim KYBER_K=3               ML-KEM-768 (KYBER_K=4: ML-KEM-1024)
#   make kat KYBER_K=2               known-answer test against the reference vectors
#   make sim RNG=trng                randomness from the hardware TRNG (default: prng,
#                                    a fixed-seed generator that is NOT secure)

KYBER_K ?= 2
MODE    ?= demo
KAT_ITERATIONS ?= 10
RNG     ?= prng

KYBER_SRCS = cbd.c fips202.c indcpa.c kem.c ntt.c poly.c polyvec.c reduce.c \
             symmetric-shake.c verify.c

ifeq ($(MODE),kat)
SRCS    = $(KYBER_SRCS) kat.c
CFLAGS += -DKAT_ITERATIONS=$(KAT_ITERATIONS)
OUT    ?= build/kat-k$(KYBER_K)
SIM_ARGS ?= +timeout=2000000000
else
SRCS    = $(KYBER_SRCS) main.c randombytes_$(RNG).c
CFLAGS += -DRNG_NAME=\"$(RNG)\"
OUT    ?= build/$(RNG)-k$(KYBER_K)
endif

CFLAGS  += -DKYBER_K=$(KYBER_K)

# the reference code keeps its polynomial matrices on the stack
STACK_SIZE ?= 0x8000

include ../../common.mk

# Known-answer test: run on the simulator, then compare with the reference
# vectors of the Kyber repository (KYBER_DIR), built and run on the host.
KYBER_DIR ?= $(HOME)/kyber
KAT_BITS   = $(word $(KYBER_K),x 512 768 1024)
KAT_VECS   = $(KYBER_DIR)/tvecs$(KAT_BITS)

$(KAT_VECS):
	$(MAKE) -C $(KYBER_DIR)/ref test/test_vectors$(KAT_BITS)
	$(KYBER_DIR)/ref/test/test_vectors$(KAT_BITS) > $@

kat: $(KAT_VECS)
	$(MAKE) sim MODE=kat
	python3 kat_check.py build/kat-k$(KYBER_K)/mlkem.uart.log $(KAT_VECS)

.PHONY: kat
