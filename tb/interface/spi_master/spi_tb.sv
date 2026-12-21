// Test wrapper: spi_master + the 2-FF MISO synchroniser used in top_ulx3s.
`default_nettype none
module spi_tb #(parameter int CLK_DIV = 8) (
    input  wire        clk, rst, start,
    input  wire [15:0] tx_data,
    output logic [15:0] rx_data,
    output logic       busy, done, sclk, mosi, csn,
    input  wire        miso_pin
);
    logic miso_sync;
    sync_2ff u_sync (.clk(clk), .rst(rst), .d(miso_pin), .q(miso_sync));
    spi_master #(.CLK_DIV(CLK_DIV)) dut (.clk, .rst, .start, .tx_data, .rx_data, .busy, .done,
                                          .sclk, .mosi, .miso(miso_sync), .csn);
endmodule
`default_nettype wire
