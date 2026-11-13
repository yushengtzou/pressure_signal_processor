// -----------------------------------------------------------------------------
// uart_rx
// Tier 2 · Roadmap step 10 · see docs/ip/uart_rx/spec.md
//
// STATUS: STUB. Ports and parameters below are a DRAFT starting point, not a
// decision. The engineer finalises them in spec.md before any RTL is written
// (CLAUDE.md §1). Outputs are tied off so the file lints and elaborates.
// -----------------------------------------------------------------------------
`default_nettype none

/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNUSEDPARAM */
module uart_rx #(
    parameter int CLK_HZ     = 25_000_000,
    parameter int BAUD       = 115_200,
    parameter int OVERSAMPLE = 16       // TODO(engineer): 16x? 8x? majority vote over 3 samples?
) (
    input  wire       clk,
    input  wire       rst,

    input  wire       rx,               // asynchronous! synchroniser inside or outside?

    output logic      m_valid,
    output logic [7:0] m_data,
    output logic      frame_err
);

    assign m_valid   = 1'b0;
    assign m_data    = '0;
    assign frame_err = 1'b0;

endmodule
/* verilator lint_on UNUSEDPARAM */
/* verilator lint_on UNUSEDSIGNAL */

`default_nettype wire
