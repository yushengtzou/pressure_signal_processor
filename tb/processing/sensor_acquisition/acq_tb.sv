// Test wrapper: sensor_acquisition + spi_master + MISO synchroniser, as wired in top_ulx3s.
`default_nettype none
module acq_tb (
    input  wire        clk, rst, sample_tick,
    output logic       m_valid,
    input  wire        m_ready,
    output logic [1:0] m_chan,
    output logic [11:0] m_data,
    output logic       overrun, chid_err,
    output logic       sclk, mosi, csn,
    input  wire        miso_pin
);
    logic miso_sync, spi_start, spi_busy, spi_done;
    logic [15:0] spi_tx, spi_rx;
    sync_2ff u_sync (.clk(clk), .rst(rst), .d(miso_pin), .q(miso_sync));
    spi_master #(.CLK_DIV(8)) u_spi (.clk, .rst, .start(spi_start), .tx_data(spi_tx), .rx_data(spi_rx),
        .busy(spi_busy), .done(spi_done), .sclk, .mosi, .miso(miso_sync), .csn);
    sensor_acquisition dut (.clk, .rst, .sample_tick, .spi_start, .spi_tx, .spi_rx, .spi_busy, .spi_done,
        .m_valid, .m_ready, .m_chan, .m_data, .overrun, .chid_err);
endmodule
`default_nettype wire
