// -----------------------------------------------------------------------------
// biquad_iir
// Tier 1 · Roadmap step 3 · see docs/ip/biquad_iir/spec.md
//
// STATUS: STUB. Ports and parameters below are a DRAFT starting point, not a
// decision. The engineer finalises them in spec.md before any RTL is written
// (CLAUDE.md §1). Outputs are tied off so the file lints and elaborates.
// -----------------------------------------------------------------------------
`default_nettype none

/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNUSEDPARAM */
module biquad_iir #(
    parameter int DATA_W    = 16,
    parameter int COEF_W    = 18,
    parameter int COEF_FRAC = 16,       // coefficients in Q(COEF_W-COEF_FRAC).COEF_FRAC — |a1| can be ~2, so >= 2 integer bits
    // Default coefficients are placeholders; generate real ones with models/psp_models/coeffs.py
    parameter logic signed [COEF_W-1:0] B0 = '0,
    parameter logic signed [COEF_W-1:0] B1 = '0,
    parameter logic signed [COEF_W-1:0] B2 = '0,
    parameter logic signed [COEF_W-1:0] A1 = '0,
    parameter logic signed [COEF_W-1:0] A2 = '0
) (
    input  wire                      clk,
    input  wire                      rst,

    input  wire                      s_valid,
    output logic                     s_ready,
    input  wire signed [DATA_W-1:0]  s_data,

    output logic                     m_valid,
    input  wire                      m_ready,
    output logic signed [DATA_W-1:0] m_data
);

    // y[n] = b0 x[n] + b1 x[n-1] + b2 x[n-2] - a1 y[n-1] - a2 y[n-2]
    // TODO(engineer):
    assign s_ready = !(m_valid && !m_ready);
    //  - Direct Form I vs Direct Form II Transposed (state word width, overflow behaviour)
    //  - Feedback loop latency: can the y[n-1] path be pipelined at all? (sample rate << clk helps)
    //  - 5 multipliers in parallel, or 1 shared multiplier over 5 cycles?
    //  - Where to round/saturate, and limit-cycle behaviour with zero input.

    assign s_ready = 1'b0;
    assign m_valid = 1'b0;
    assign m_data  = '0;

endmodule
/* verilator lint_on UNUSEDPARAM */
/* verilator lint_on UNUSEDSIGNAL */

`default_nettype wire
