// -----------------------------------------------------------------------------
// sync_2ff — two-flop synchroniser for slow asynchronous single-bit inputs
// (buttons, UART RX). Infrastructure; not for multi-bit buses or pulses.
// -----------------------------------------------------------------------------
`default_nettype none

module sync_2ff #(
    parameter bit RESET_VAL = 1'b0
) (
    input  wire  clk,
    input  wire  rst,
    input  wire  d,
    output logic q
);

    logic meta;

    always_ff @(posedge clk) begin
        if (rst) begin
            meta <= RESET_VAL;
            q    <= RESET_VAL;
        end else begin
            meta <= d;
            q    <= meta;
        end
    end

endmodule

`default_nettype wire
