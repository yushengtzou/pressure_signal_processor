// -----------------------------------------------------------------------------
// spi_master
// Tier 2 · Roadmap step 7 · see docs/ip/spi_master/spec.md
//
// STATUS: STUB. Ports and parameters below are a DRAFT starting point, not a
// decision. The engineer finalises them in spec.md before any RTL is written
// (CLAUDE.md §1). Outputs are tied off so the file lints and elaborates.
// -----------------------------------------------------------------------------
`default_nettype none

/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNUSEDPARAM */
module spi_master #(
    parameter int CLK_DIV = 4,          // sclk = clk / CLK_DIV  (MAX11125: check max SCLK in datasheet)
    parameter int WIDTH   = 16,         // MAX11125 uses 16-bit frames
    parameter bit CPOL    = 1'b0,       // TODO(engineer): which mode does MAX11125 require? (datasheet timing diagram)
    parameter bit CPHA    = 1'b0
) (
    input  wire              clk,
    input  wire              rst,

    // Transaction interface
    input  wire              start,
    input  wire [WIDTH-1:0]  tx_data,
    output logic [WIDTH-1:0] rx_data,
    output logic             busy,
    output logic             done,      // 1-cycle pulse

    // SPI pins
    output logic             sclk,
    output logic             mosi,
    input  wire              miso,
    output logic             csn
);

    // TODO(engineer): CS setup/hold timing, where MISO is sampled relative to sclk edges,
    //                 and whether start can be back-to-back (CS stays low between frames?).

    assign rx_data = '0;
    assign busy    = 1'b0;
    assign done    = 1'b0;
    assign sclk    = CPOL;
    assign mosi    = 1'b0;
    assign csn     = 1'b1;

endmodule
/* verilator lint_on UNUSEDPARAM */
/* verilator lint_on UNUSEDSIGNAL */

`default_nettype wire
