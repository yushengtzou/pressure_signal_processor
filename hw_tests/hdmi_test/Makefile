# HDMI (GPDI) display bring-up test for ULX3S.  make MODE=800|640 [prog]
MODE    ?= 800
OSS_CAD ?= $(HOME)/opt/oss-cad-suite
BIN     := $(OSS_CAD)/bin
B       := build/$(MODE)
SRCS    := hdmi_pll.sv video_timing.sv tmds_encoder.sv hdmi_test_top.sv

all: $(B)/hdmi_test.bit

$(B):
	mkdir -p $@

$(B)/hdmi_test.json: $(SRCS) | $(B)
	$(BIN)/yosys -q -l $(B)/yosys.log -p "read_verilog -sv $(SRCS); chparam -set MODE $(MODE) hdmi_test_top; synth_ecp5 -top hdmi_test_top -json $@"

$(B)/hdmi_test.config: $(B)/hdmi_test.json hdmi_test.lpf
	$(BIN)/nextpnr-ecp5 --12k --package CABGA381 --json $< --lpf hdmi_test.lpf --textcfg $@ --log $(B)/nextpnr.log --quiet

$(B)/hdmi_test.bit: $(B)/hdmi_test.config
	$(BIN)/ecppack --compress $< $@

prog: $(B)/hdmi_test.bit
	openFPGALoader -b ulx3s $<

lint:  # warnings from cells_bb.v (vendor blackboxes) are filtered out
	verilator --lint-only -Wall -Wno-fatal -Wno-DECLFILENAME -Wno-PINCONNECTEMPTY -Wno-PINMISSING --top-module hdmi_test_top \
	    $(BIN)/../share/yosys/ecp5/cells_bb.v $(SRCS) 2>&1 | grep -E "^%(Warning|Error).*(hdmi_|video_|tmds_)" || echo "lint clean"

clean:
	rm -rf build

.PHONY: all prog lint clean
