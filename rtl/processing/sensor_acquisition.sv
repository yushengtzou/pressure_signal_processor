// -----------------------------------------------------------------------------
// sensor_acquisition
// Tier 1 · Roadmap step 8 · see docs/ip/sensor_acquisition/spec.md
//
// STATUS: STUB. Ports and parameters below are a DRAFT starting point, not a
// decision. The engineer finalises them in spec.md before any RTL is written
// (CLAUDE.md §1). Outputs are tied off so the file lints and elaborates.
// -----------------------------------------------------------------------------
`default_nettype none

/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNUSEDPARAM */
module sensor_acquisition #(
    parameter int N_CH   = 3,
    parameter int CH_W   = 2,
    parameter int ADC_W  = 12
) (
    input  wire              clk,
    input  wire              rst,

    input  wire              sample_tick,   // 1-cycle pulse at the per-frame sample rate (e.g. 1 kHz)

    // To/from spi_master
    output logic             spi_start,
    output logic [15:0]      spi_tx,
    input  wire  [15:0]      spi_rx,
    input  wire              spi_busy,
    input  wire              spi_done,

    // Sample stream out
    output logic             m_valid,
    input  wire              m_ready,
    output logic [CH_W-1:0]  m_chan,
    output logic [ADC_W-1:0] m_data,
    output logic             overrun       // sample_tick arrived before the previous frame finished
);

    // TODO(engineer):
    //  - MAX11125 init sequence (reset, ADC mode control, unipolar/bipolar config) — from datasheet.
    //  - Manual mode (one channel per command) or scan mode? Channel id taken from the CHAN_ID bits in the result?
    //  - ADC raw code -> signed DSP input: offset removal / scaling here or downstream?

    assign spi_start = 1'b0;
    assign spi_tx    = '0;
    assign m_valid   = 1'b0;
    assign m_chan    = '0;
    assign m_data    = '0;
    assign overrun   = 1'b0;

endmodule
/* verilator lint_on UNUSEDPARAM */
/* verilator lint_on UNUSEDSIGNAL */

`default_nettype wire
