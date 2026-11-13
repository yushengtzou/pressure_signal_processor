// -----------------------------------------------------------------------------
// derivative
// Tier 1 · Roadmap step 5 · see docs/ip/derivative/spec.md
//
// STATUS: STUB. Ports and parameters below are a DRAFT starting point, not a
// decision. The engineer finalises them in spec.md before any RTL is written
// (CLAUDE.md §1). Outputs are tied off so the file lints and elaborates.
// -----------------------------------------------------------------------------
`default_nettype none

/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNUSEDPARAM */
module derivative #(
    parameter int DATA_W = 16,
    parameter int OUT_W  = 17           // TODO(engineer): x[n]-x[n-1] needs DATA_W+1 bits; saturate to DATA_W instead?
) (
    input  wire                     clk,
    input  wire                     rst,

    input  wire                     s_valid,
    output logic                    s_ready,
    input  wire signed [DATA_W-1:0] s_data,

    output logic                    m_valid,
    input  wire                     m_ready,
    output logic signed [OUT_W-1:0] m_data
);

    // TODO(engineer):
    //  - First difference, central difference, or smoothed (e.g. 5-point) differentiator? Noise gain?
    //  - First output after reset: suppress, or treat x[-1] = 0 / x[-1] = x[0]?
    //  - Multi-channel: one instance per channel, or per-channel state in a small RAM?

    assign s_ready = 1'b0;
    assign m_valid = 1'b0;
    assign m_data  = '0;

endmodule
/* verilator lint_on UNUSEDPARAM */
/* verilator lint_on UNUSEDSIGNAL */

`default_nettype wire
