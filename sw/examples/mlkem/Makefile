# ML-KEM (Kyber reference implementation) on HORNET.
#
#   make sim                 ML-KEM-512 in simulation
#   make sim KYBER_K=3       ML-KEM-768 (KYBER_K=4: ML-KEM-1024)

KYBER_K ?= 2
CFLAGS  += -DKYBER_K=$(KYBER_K)

# the reference code keeps its polynomial matrices on the stack
STACK_SIZE ?= 0x8000

# rebuild when KYBER_K changes
OUT ?= build/k$(KYBER_K)

include ../../common.mk
