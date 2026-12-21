# FPGA Robotics Sensor Processing Accelerator — top-level Makefile
# All per-IP information comes from ips.toml (via scripts/ipm.py).

PYTHON  ?= python3
IP      ?= fir_filter
PARAMS  ?=
TAG     ?=
FREQ    ?= 25
WAVES   ?= 0
PYTEST_ARGS ?= -s

# OSS CAD Suite (yosys / nextpnr-ecp5 / ecppack). Appended at the END of PATH so brew's
# verilator / openFPGALoader and your Python env keep precedence. Override with OSS_CAD=...
OSS_CAD ?= $(HOME)/opt/oss-cad-suite
ifneq ($(wildcard $(OSS_CAD)/bin/yosys),)
# PATH is for scripts/synth.py; make's own recipes use the absolute tool paths below
export PATH := $(PATH):$(OSS_CAD)/bin
TOOLBIN := $(OSS_CAD)/bin/
endif
YOSYS   ?= $(TOOLBIN)yosys
NEXTPNR ?= $(TOOLBIN)nextpnr-ecp5
ECPPACK ?= $(TOOLBIN)ecppack

TOP_IP  := top_ulx3s
LPF     := constraints/ulx3s.lpf
BUILD   := build
CHIP    := $(BUILD)/chip

ipm      = $(PYTHON) scripts/ipm.py
SRCS     = $(shell $(ipm) sources $(1))
TOPMOD   = $(shell $(ipm) top $(1))
TBDIR    = $(shell $(ipm) tbdir $(1))
ALL_IPS  = $(shell $(PYTHON) -c "import tomllib;print(' '.join(tomllib.load(open('ips.toml','rb'))))")

.PHONY: help ips lint lint-all sim test models synth synth-only fir-sweep report bit pnr prog flash clean demo hw-test

help:
	@echo "make ips                         list IPs, tier, status (ips.toml)"
	@echo "make lint IP=<ip>                verilator --lint-only -Wall"
	@echo "make lint-all                    lint every IP"
	@echo "make sim  IP=<ip> [WAVES=1]      cocotb tests for one IP"
	@echo "make test                        all testbenches + golden-model unit tests"
	@echo "make models                      golden-model unit tests only"
	@echo "make synth IP=<ip> PARAMS=\"A=1 B=2\" TAG=x FREQ=25   OOC synth+P&R -> reports/"
	@echo "make synth-only IP=<ip> ...      Yosys only (no nextpnr)"
	@echo "make fir-sweep                   FIR PARALLEL = 1/4/8/32 PPA sweep"
	@echo "make report IP=<ip>              PDF report -> reports/<ip>/ (fir_filter, biquad_iir)"
	@echo "make demo PORT=/dev/cu.usbserial-XXXX   live plot + keyboard control of the board"
	@echo "make hw-test PORT=/dev/cu.usbserial-XXXX on-board bit-exact check (scripts/hw_test.py)"
	@echo "make bit                         full chip bitstream ($(TOP_IP))"
	@echo "make prog                        load bitstream to ULX3S SRAM"
	@echo "make flash                       write bitstream to ULX3S SPI flash"

ips:
	@$(ipm) list

# ---------------------------------------------------------------- lint / sim
lint:
	verilator --lint-only -Wall --top-module $(call TOPMOD,$(IP)) $(call SRCS,$(IP))

lint-all:
	@set -e; for ip in $(ALL_IPS); do echo "== $$ip"; $(MAKE) -s lint IP=$$ip; done

sim:
	WAVES=$(WAVES) $(PYTHON) -m pytest -v $(PYTEST_ARGS) $(call TBDIR,$(IP))

test:
	WAVES=$(WAVES) $(PYTHON) -m pytest -v $(PYTEST_ARGS) tb models

models:
	$(PYTHON) -m pytest -v models

# ---------------------------------------------------------------- PPA
synth:
	$(PYTHON) scripts/synth.py --ip $(IP) $(foreach p,$(PARAMS),--param $(p)) $(if $(TAG),--tag $(TAG)) --freq $(FREQ)

synth-only:
	$(PYTHON) scripts/synth.py --ip $(IP) $(foreach p,$(PARAMS),--param $(p)) $(if $(TAG),--tag $(TAG)) --no-pnr

fir-sweep:
	@for p in 1 4 8 32; do $(MAKE) -s synth IP=fir_filter PARAMS="PARALLEL=$$p" TAG=par$$p; done

# ---------------------------------------------------------------- reports (scripts/report/<ip>.py)
# Plotting/PDF libraries live in their own venv so they cannot clash with the simulation environment.
# If scripts/report/<ip>_rtl.py exists, its RTL experiments run first with the simulation Python.
REPORT_VENV := $(BUILD)/report-venv
REPORT_PY   := $(REPORT_VENV)/bin/python

$(REPORT_PY): scripts/report/requirements.txt
	@if command -v uv >/dev/null 2>&1; then \
		uv venv -q --allow-existing $(REPORT_VENV) && uv pip install -q -p $(REPORT_PY) -r $<; \
	else \
		python3 -m venv $(REPORT_VENV) && $(REPORT_PY) -m pip install -q -r $<; \
	fi
	@touch $@

report: $(REPORT_PY)
	@test -f scripts/report/$(IP).py || { echo "no report generator scripts/report/$(IP).py"; exit 1; }
	@if [ -f scripts/report/$(IP)_rtl.py ]; then $(PYTHON) scripts/report/$(IP)_rtl.py; fi
	$(REPORT_PY) scripts/report/$(IP).py

# ---------------------------------------------------------------- board demo / test
DEMO_VENV := $(BUILD)/demo-venv
DEMO_PY   := $(DEMO_VENV)/bin/python
PORT      ?= $(firstword $(wildcard /dev/cu.usbserial-*))

$(DEMO_PY): scripts/demo_requirements.txt
	@if command -v uv >/dev/null 2>&1; then \
		uv venv -q --allow-existing $(DEMO_VENV) && uv pip install -q -p $(DEMO_PY) -r $<; \
	else \
		python3 -m venv $(DEMO_VENV) && $(DEMO_PY) -m pip install -q -r $<; \
	fi
	@touch $@

demo: $(DEMO_PY)
	$(DEMO_PY) scripts/demo.py --port $(PORT)

hw-test: $(DEMO_PY)
	$(DEMO_PY) scripts/hw_test.py --port $(PORT)

# ---------------------------------------------------------------- full chip
$(CHIP):
	mkdir -p $@

$(CHIP)/top.json: $(call SRCS,$(TOP_IP)) | $(CHIP)
	$(YOSYS) -l $(CHIP)/yosys.log -p "read_verilog -sv $(call SRCS,$(TOP_IP)); synth_ecp5 -top $(TOP_IP) -json $@"

$(CHIP)/top.config: $(CHIP)/top.json $(LPF)
	$(NEXTPNR) --12k --package CABGA381 --json $< --lpf $(LPF) --textcfg $@ \
	    --report reports/timing/top_report.json --log $(CHIP)/nextpnr.log

$(CHIP)/top.bit: $(CHIP)/top.config
	$(ECPPACK) --compress $< $@


pnr: $(CHIP)/top.config
bit: $(CHIP)/top.bit

prog: $(CHIP)/top.bit
	openFPGALoader -b ulx3s $<

flash: $(CHIP)/top.bit
	openFPGALoader -b ulx3s -f $<

clean:
	rm -rf $(BUILD) sim_build results.xml .pytest_cache
