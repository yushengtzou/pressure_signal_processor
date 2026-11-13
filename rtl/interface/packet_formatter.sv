// -----------------------------------------------------------------------------
// packet_formatter
// Tier 2 · Roadmap step 10 · see docs/ip/packet_formatter/spec.md
//
// STATUS: STUB. Ports and parameters below are a DRAFT starting point, not a
// decision. The engineer finalises them in spec.md before any RTL is written
// (CLAUDE.md §1). Outputs are tied off so the file lints and elaborates.
// -----------------------------------------------------------------------------
`default_nettype none

/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNUSEDPARAM */
module packet_formatter #(
    parameter int CH_W   = 2,
    parameter int DATA_W = 16
) (
    input  wire              clk,
    input  wire              rst,

    // Processed sample / event stream in
    input  wire              s_valid,
    output logic             s_ready,
    input  wire [CH_W-1:0]   s_chan,
    input  wire [DATA_W-1:0] s_data,

    // Byte stream out -> uart_tx (via sync_fifo?)
    output logic             m_valid,
    input  wire              m_ready,
    output logic [7:0]       m_data
);

    // TODO(engineer): packet format lives in docs/protocol.md (sync byte, type, channel,
    //                 payload, checksum/CRC, timestamp?). The host decoder must match it.

    assign s_ready = 1'b0;
    assign m_valid = 1'b0;
    assign m_data  = '0;

endmodule
/* verilator lint_on UNUSEDPARAM */
/* verilator lint_on UNUSEDSIGNAL */

`default_nettype wire
