// -----------------------------------------------------------------------------
// por — power-on reset: holds rst high for 2**CNT_W cycles after configuration.
// ECP5 registers initialise to 0 after configuration, which this relies on.
// -----------------------------------------------------------------------------
`default_nettype none

module por #(
    parameter int CNT_W = 8 // CouNTer Width（計數器寬度）
) (
    input  wire  clk,
    output logic rst
);

    // Power-on value via initializer is intentional: there is no reset to use here.
    /* verilator lint_off PROCASSINIT */
    logic [CNT_W:0] cnt = '0;
    /* verilator lint_on PROCASSINIT */

    always_ff @(posedge clk) begin
        if (!cnt[CNT_W]) cnt <= cnt + 1'b1;
    end

    assign rst = ~cnt[CNT_W];

endmodule

`default_nettype wire
