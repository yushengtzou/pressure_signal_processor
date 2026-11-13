// -----------------------------------------------------------------------------
// contact_detector
// Tier 1 · Roadmap step 6 · see docs/ip/contact_detector/spec.md
//
// STATUS: STUB. Ports and parameters below are a DRAFT starting point, not a
// decision. The engineer finalises them in spec.md before any RTL is written
// (CLAUDE.md §1). Outputs are tied off so the file lints and elaborates.
// -----------------------------------------------------------------------------
`default_nettype none

/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNUSEDPARAM */
module contact_detector #(
    parameter int N_CH   = 3,
    parameter int CH_W   = 2,
    parameter int DATA_W = 16
) (
    input  wire                     clk,
    input  wire                     rst,

    // Runtime configuration (later: written over uart_rx)
    input  wire        [DATA_W-1:0] cfg_on_threshold,
    input  wire        [DATA_W-1:0] cfg_off_threshold,  // hysteresis: off < on
    input  wire signed [DATA_W-1:0] cfg_rise_threshold, // dP/dt threshold for PRESSURE_RISE

    // Time-multiplexed per-channel features in
    input  wire                     s_valid,
    input  wire        [CH_W-1:0]   s_chan,
    input  wire        [DATA_W-1:0] s_pressure,          // filtered pressure
    input  wire signed [DATA_W-1:0] s_dpdt,              // from derivative

    // Event stream out
    output logic                    m_valid,
    input  wire                     m_ready,
    output logic       [CH_W-1:0]   m_chan,
    output logic       [1:0]        m_event,             // TODO(engineer): encoding of CONTACT_ON / CONTACT_OFF / PRESSURE_RISE
    output logic       [N_CH-1:0]   contact_state
);

    // TODO(engineer):
    //  - Per-channel FSM: states? (NO_CONTACT / CONTACT / ...) debounce counter (min dwell time)?
    //  - What happens to an event if m_ready is low — drop, or back-pressure upstream?

    assign m_valid       = 1'b0;
    assign m_chan        = '0;
    assign m_event       = '0;
    assign contact_state = '0;

endmodule
/* verilator lint_on UNUSEDPARAM */
/* verilator lint_on UNUSEDSIGNAL */

`default_nettype wire
