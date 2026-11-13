// -----------------------------------------------------------------------------
// rms_engine
// Tier 1 · Roadmap step 4 · see docs/ip/rms_engine/spec.md
//
// STATUS: STUB. Ports and parameters below are a DRAFT starting point, not a
// decision. The engineer finalises them in spec.md before any RTL is written
// (CLAUDE.md §1). Outputs are tied off so the file lints and elaborates.
// -----------------------------------------------------------------------------
`default_nettype none

/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNUSEDPARAM */
module rms_engine #(
    parameter int DATA_W   = 16,
    parameter int WINDOW   = 64,        // samples per window; power of two makes the divide a shift
    parameter int OUT_W    = 16
) (
    input  wire                     clk,
    input  wire                     rst,

    input  wire                     s_valid,
    output logic                    s_ready,
    input  wire signed [DATA_W-1:0] s_data,

    output logic                    m_valid,
    input  wire                     m_ready,
    output logic [OUT_W-1:0]        m_data   // RMS (or mean-square?) — unsigned
);

    // TODO(engineer):
    //  - Sliding window (needs WINDOW-deep history: RAM) vs block/tumbling window vs exponential (IIR) RMS?
    //  - Accumulator width for sum of squares: 2*DATA_W + log2(WINDOW).
    //  - Square root: none (output mean-square), iterative non-restoring sqrt, or LUT?

    assign s_ready = 1'b0;
    assign m_valid = 1'b0;
    assign m_data  = '0;

endmodule
/* verilator lint_on UNUSEDPARAM */
/* verilator lint_on UNUSEDSIGNAL */

`default_nettype wire
