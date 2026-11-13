// -----------------------------------------------------------------------------
// top_ulx3s — ULX3S ECP5-12F full-chip top
//
// Phase 2 (now): burst generator -> sync_fifo -> uart_tx. 每 1 ms 送出 7 bytes，
// 驗證 sync_fifo spec R1–R3（突發吸收、下一次突發前清空）。
// 最終 pipeline（docs/architecture.md）:
//
//   MAX11125 ─SPI─> sensor_acquisition ─> biquad/fir ─> rms / derivative
//            ─> contact_detector ─> packet_formatter ─> sync_fifo ─> uart_tx ─> FT231X
// -----------------------------------------------------------------------------
`default_nettype none

module top_ulx3s (
    input  wire        clk_25mhz,

    input  wire  [6:0] btn,         // btn[0] = PWR (active LOW), btn[6:1] active HIGH
    output logic [7:0] led,

    // FT231X USB-UART (names are from the FTDI's point of view, as in the ULX3S LPF)
    output logic       ftdi_rxd,    // FPGA TX -> PC
    input  wire        ftdi_txd,    // PC -> FPGA RX

    // On-board MAX11125 ADC (SPI)
    output logic       adc_csn,
    output logic       adc_sclk,
    output logic       adc_mosi,
    input  wire        adc_miso,

    output logic       wifi_gpio0   // keep HIGH so the ESP32 does not hold the FPGA in reset/reprogram
);

    localparam int CLK_HZ  = 25_000_000;
    localparam int DIV_W   = $clog2(CLK_HZ);
    localparam logic [DIV_W-1:0] DIV_MAX = DIV_W'(CLK_HZ / 8 - 1);   // 8 LED steps per second

    logic clk;
    logic rst;

    assign clk = clk_25mhz;          // TODO: ecppll here if the pipeline needs a faster clock (Tier 3)

    por u_por (.clk(clk), .rst(rst));

    // ---- Heartbeat: proves clock + bitstream + LED pins are correct -----------
    logic [DIV_W-1:0]          div;
    logic [7:0]                pattern;

    always_ff @(posedge clk) begin
        if (rst) begin
            div     <= '0;
            pattern <= 8'b0000_0001;
        end else if (div == DIV_MAX) begin
            div     <= '0;
            pattern <= {pattern[6:0], pattern[7]};
        end else begin
            div     <= div + 1'b1;
        end
    end

    // ---- 突發產生器：每 1 ms 送 BURST bytes（sync_fifo spec R1）------------
    localparam int TICK_N  = CLK_HZ / 1000;                          // 25,000
    localparam int TICK_W  = $clog2(TICK_N);
    localparam logic [TICK_W-1:0] TICK_LAST = TICK_W'(TICK_N - 1);

    localparam int BURST   = 11;                                     // 實驗：7 / 11 / 12   ← 改 1
    localparam int BURST_W = $clog2(BURST + 1);                      // 數到 BURST 需要的位元數

    logic [TICK_W-1:0]  tick_cnt;
    logic               tick;
    logic [BURST_W-1:0] burst_left;                                  // 原本 [2:0]          ← 改 2
    logic [7:0]         gen_byte;
    logic               gen_valid, gen_ready;
    logic               overrun;         // 上一次突發還沒送完，下一次就來了

    assign tick      = (tick_cnt == TICK_LAST);
    assign gen_valid = (burst_left != 0);

    always_ff @(posedge clk) begin
        if (rst || tick) tick_cnt <= '0;
        else             tick_cnt <= tick_cnt + 1'b1;
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            burst_left <= '0;
            gen_byte   <= '0;
            overrun    <= 1'b0;
        end else begin
            if (tick) begin
                burst_left <= BURST_W'(BURST);                       // 原本 3'd7           ← 改 3
                if (burst_left != 0) overrun <= 1'b1;
            end else if (gen_valid && gen_ready) begin
                burst_left <= burst_left - 1'b1;
            end
            if (gen_valid && gen_ready) gen_byte <= gen_byte + 1'b1;
        end
    end

    // ---- sync_fifo → uart_tx ----------------------------------------------------
    logic [7:0] fifo_data;
    logic       fifo_valid, fifo_ready;

    sync_fifo #(
        .WIDTH (8),
        .DEPTH (8)
    ) u_fifo (
        .clk     (clk),
        .rst     (rst),
        .s_valid (gen_valid),
        .s_ready (gen_ready),
        .s_data  (gen_byte),
        .m_valid (fifo_valid),
        .m_ready (fifo_ready),
        .m_data  (fifo_data)
    );

    uart_tx #(
        .CLK_HZ (CLK_HZ),
        .BAUD   (115_200)
    ) u_uart_tx (
        .clk     (clk),
        .rst     (rst),
        .s_valid (fifo_valid),
        .s_ready (fifo_ready),
        .s_data  (fifo_data),
        .tx      (ftdi_rxd)
    );

    // ---- LED：led[7:1] 心跳，led[0] = overrun（亮代表 spec R3 不成立）--------
    assign led = {pattern[7:1], overrun};

    // ---- Safe tie-offs until the real IP is integrated ------------------------
    assign adc_csn    = 1'b1;        // ADC deselected
    assign adc_sclk   = 1'b0;
    assign adc_mosi   = 1'b0;
    assign wifi_gpio0 = 1'b1;

    /* verilator lint_off UNUSEDSIGNAL */
    wire unused = &{1'b0, btn, ftdi_txd, adc_miso, pattern[0]};
    /* verilator lint_on UNUSEDSIGNAL */

endmodule

`default_nettype wire