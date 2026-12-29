# cocotb test for rtl/divider
#   make                  run on Icarus (default)
#   make SIM=verilator    run on Verilator
#   make SEED=7           different random seed (default 1)
#   make NUM_RANDOM=2000  more random divisions per mode (default 500)
#   make DUMPS=<dir>      where the golden model's CSV dumps are (default <repo>/build/dumps)

REPO := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))/../..)

SIM ?= icarus
TOPLEVEL_LANG = verilog
VERILOG_SOURCES = $(REPO)/rtl/divider/divider.v

TOPLEVEL = divider
COCOTB_TOPLEVEL = divider
MODULE = test_divider
COCOTB_TEST_MODULES = test_divider

SEED ?= 1
NUM_RANDOM ?= 500
DUMPS ?= $(REPO)/build/dumps
export SEED NUM_RANDOM DUMPS

include $(shell cocotb-config --makefiles)/Makefile.sim
