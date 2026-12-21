// -----------------------------------------------------------------------------
// top_ulx3s — ULX3S ECP5-12F full chip (docs/architecture.md D1–D8)
//
//   MAX11125 ─SPI─ spi_master ─ sensor_acquisition ─┐  sample_tick 1 kHz
//                                                    v
//   dsp_sequencer ⇄ biquad_iir / fir_filter / rms_engine / derivative / contact_detector
//        └─ record ─> packet_formatter ─> sync_fifo(16) ─> uart_tx (1 Mbaud) ─> FT231X ─> PC
//   PC ─> FT231X ─> sync_2ff ─> uart_rx ─> cmd_decoder ─> cfg_* / pipe_rst
//
// LEDs: [2:0] contact ch2..0, [3] overrun, [4] CHAN_ID error, [5] test-pattern source,
//       [6] sequencer channel error, [7] 1 Hz heartbeat.
// -----------------------------------------------------------------------------
`default_nettype none

module top_ulx3s #(
    parameter FIR_COEF = "rtl/dsp/fir_coef.hex"   // relative to the Yosys working dir (repo root)
) (
    input  wire        clk_25mhz,

    input  wire  [6:0] btn,
    output logic [7:0] led,

    output logic       ftdi_rxd,    // FPGA TX -> PC
    input  wire        ftdi_txd,    // PC -> FPGA RX

    output logic       adc_csn,
    output logic       adc_sclk,
    output logic       adc_mosi,
    input  wire        adc_miso,

    // J2 GN14/GP14/GN15 = MAX11125 AIN0/1/2. The FPGA must not load these analog nodes:
    // declared as inputs with PULLMODE=NONE in the LPF (an unused pin would default to a pull-down).
    input  wire  [2:0] adc_ain_pin,

    output logic       wifi_gpio0
);

    localparam int CLK_HZ = 25_000_000;
    localparam int BAUD   = 1_000_000;

    logic clk, rst;
    assign clk = clk_25mhz;
    por u_por (.clk(clk), .rst(rst));

    // ---- board inputs: synchronised here only (conventions) -----------------
    logic rx_sync, miso_sync;
    sync_2ff #(.RESET_VAL(1'b1)) u_sync_rx   (.clk(clk), .rst(rst), .d(ftdi_txd), .q(rx_sync));
    sync_2ff #(.RESET_VAL(1'b0)) u_sync_miso (.clk(clk), .rst(rst), .d(adc_miso), .q(miso_sync));

    // ---- PC → FPGA configuration ---------------------------------------------
    logic        rx_valid, rx_ferr;
    logic [7:0]  rx_data;
    logic        cfg_src, pipe_rst_req;
    logic [11:0] cfg_on_th, cfg_off_th, cfg_rise_th;
    logic [3:0]  cfg_debounce;
    logic [7:0]  cmd_count;

    uart_rx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) u_uart_rx (
        .clk(clk), .rst(rst), .rx(rx_sync),
        .m_valid(rx_valid), .m_data(rx_data), .frame_err(rx_ferr)
    );

    cmd_decoder u_cmd (
        .clk(clk), .rst(rst),
        .s_valid(rx_valid), .s_data(rx_data), .s_frame_err(rx_ferr),
        .cfg_src(cfg_src), .cfg_on_th(cfg_on_th), .cfg_off_th(cfg_off_th),
        .cfg_rise_th(cfg_rise_th), .cfg_debounce(cfg_debounce),
        .pipe_rst_req(pipe_rst_req), .cmd_count(cmd_count)
    );

    // pipeline reset: POR or CTRL.PIPE_RST (registered, one cycle)
    logic pipe_rst;
    always_ff @(posedge clk) pipe_rst <= rst | pipe_rst_req;

    // ---- 1 kHz sample tick --------------------------------------------------------
    localparam int TICK_N = CLK_HZ / 1000;
    logic [$clog2(TICK_N)-1:0] tick_cnt;
    logic                      sample_tick;
    assign sample_tick = (tick_cnt == ($clog2(TICK_N))'(TICK_N - 1));
    always_ff @(posedge clk) begin
        if (pipe_rst || sample_tick) tick_cnt <= '0;
        else                         tick_cnt <= tick_cnt + 1'b1;
    end

    // ---- ADC acquisition ------------------------------------------------------------
    logic        spi_start, spi_busy, spi_done;
    logic [15:0] spi_tx, spi_rx;

    spi_master #(.CLK_DIV(8)) u_spi (
        .clk(clk), .rst(pipe_rst),
        .start(spi_start), .tx_data(spi_tx), .rx_data(spi_rx),
        .busy(spi_busy), .done(spi_done),
        .sclk(adc_sclk), .mosi(adc_mosi), .miso(miso_sync), .csn(adc_csn)
    );

    logic        acq_valid, acq_ready, overrun, chid_err;
    logic [1:0]  acq_ch;
    logic [11:0] acq_data;

    sensor_acquisition u_acq (
        .clk(clk), .rst(pipe_rst), .sample_tick(sample_tick),
        .spi_start(spi_start), .spi_tx(spi_tx), .spi_rx(spi_rx),
        .spi_busy(spi_busy), .spi_done(spi_done),
        .m_valid(acq_valid), .m_ready(acq_ready), .m_chan(acq_ch), .m_data(acq_data),
        .overrun(overrun), .chid_err(chid_err)
    );

    // ---- DSP IPs ---------------------------------------------------------------------
    logic        iir_sv, iir_sr, iir_mv, iir_mr;   logic [11:0] iir_sd, iir_md;  logic [1:0] iir_sc, iir_mc;
    logic        fir_sv, fir_sr, fir_mv, fir_mr;   logic [11:0] fir_sd, fir_md;  logic [1:0] fir_sc, fir_mc;
    logic        rms_sv, rms_sr, rms_mv, rms_mr;   logic [11:0] rms_sd, rms_md;  logic [1:0] rms_sc, rms_mc;
    logic        der_sv, der_sr, der_mv, der_mr;   logic [11:0] der_sd;          logic [1:0] der_sc, der_mc;
    logic signed [12:0] der_md;
    logic        cd_sv, cd_sr, cd_mv, cd_mr, cd_contact;
    logic [1:0]  cd_sc, cd_mc;
    logic [11:0] cd_p;
    logic signed [12:0] cd_d;
    logic [2:0]  cd_ev;
    logic [2:0]  contact_state;

    biquad_iir u_iir (
        .clk(clk), .rst(pipe_rst),
        .s_valid(iir_sv), .s_ready(iir_sr), .s_data(iir_sd), .s_ch(iir_sc),
        .m_valid(iir_mv), .m_ready(iir_mr), .m_data(iir_md), .m_ch(iir_mc)
    );

    fir_filter #(.COEF_FILE(FIR_COEF)) u_fir (
        .clk(clk), .rst(pipe_rst),
        .s_valid(fir_sv), .s_ready(fir_sr), .s_data(fir_sd), .s_ch(fir_sc),
        .m_valid(fir_mv), .m_ready(fir_mr), .m_data(fir_md), .m_ch(fir_mc)
    );

    rms_engine u_rms (
        .clk(clk), .rst(pipe_rst),
        .s_valid(rms_sv), .s_ready(rms_sr), .s_data(rms_sd), .s_ch(rms_sc),
        .m_valid(rms_mv), .m_ready(rms_mr), .m_data(rms_md), .m_ch(rms_mc)
    );

    derivative u_der (
        .clk(clk), .rst(pipe_rst),
        .s_valid(der_sv), .s_ready(der_sr), .s_data(der_sd), .s_ch(der_sc),
        .m_valid(der_mv), .m_ready(der_mr), .m_data(der_md), .m_ch(der_mc)
    );

    contact_detector u_cd (
        .clk(clk), .rst(pipe_rst),
        .cfg_on_th(cfg_on_th), .cfg_off_th(cfg_off_th),
        .cfg_rise_th(cfg_rise_th), .cfg_debounce(cfg_debounce),
        .s_valid(cd_sv), .s_ready(cd_sr), .s_ch(cd_sc), .s_pressure(cd_p), .s_dpdt(cd_d),
        .m_valid(cd_mv), .m_ready(cd_mr), .m_ch(cd_mc), .m_event(cd_ev), .m_contact(cd_contact),
        .contact_state(contact_state)
    );

    // ---- sequencer --------------------------------------------------------------------
    logic        r_valid, r_ready, err_ch;
    logic [1:0]  r_ch;
    logic [7:0]  r_seq, r_flags;
    logic [11:0] r_raw, r_iir, r_fir, r_rms;
    logic signed [12:0] r_dpdt;

    dsp_sequencer u_seq (
        .clk(clk), .rst(pipe_rst),
        .s_valid(acq_valid), .s_ready(acq_ready), .s_ch(acq_ch), .s_data(acq_data),
        .cfg_src(cfg_src), .st_overrun(overrun), .st_chid_err(chid_err),
        .iir_s_valid(iir_sv), .iir_s_ready(iir_sr), .iir_s_data(iir_sd), .iir_s_ch(iir_sc),
        .iir_m_valid(iir_mv), .iir_m_ready(iir_mr), .iir_m_data(iir_md), .iir_m_ch(iir_mc),
        .fir_s_valid(fir_sv), .fir_s_ready(fir_sr), .fir_s_data(fir_sd), .fir_s_ch(fir_sc),
        .fir_m_valid(fir_mv), .fir_m_ready(fir_mr), .fir_m_data(fir_md), .fir_m_ch(fir_mc),
        .rms_s_valid(rms_sv), .rms_s_ready(rms_sr), .rms_s_data(rms_sd), .rms_s_ch(rms_sc),
        .rms_m_valid(rms_mv), .rms_m_ready(rms_mr), .rms_m_data(rms_md), .rms_m_ch(rms_mc),
        .der_s_valid(der_sv), .der_s_ready(der_sr), .der_s_data(der_sd), .der_s_ch(der_sc),
        .der_m_valid(der_mv), .der_m_ready(der_mr), .der_m_data(der_md), .der_m_ch(der_mc),
        .cd_s_valid(cd_sv), .cd_s_ready(cd_sr), .cd_s_ch(cd_sc),
        .cd_s_pressure(cd_p), .cd_s_dpdt(cd_d),
        .cd_m_valid(cd_mv), .cd_m_ready(cd_mr), .cd_m_ch(cd_mc),
        .cd_m_event(cd_ev), .cd_m_contact(cd_contact),
        .r_valid(r_valid), .r_ready(r_ready), .r_ch(r_ch), .r_seq(r_seq),
        .r_raw(r_raw), .r_iir(r_iir), .r_fir(r_fir), .r_rms(r_rms),
        .r_dpdt(r_dpdt), .r_flags(r_flags),
        .err_ch(err_ch)
    );

    // ---- packets → FIFO → UART ------------------------------------------------------
    logic       pk_valid, pk_ready, fifo_valid, fifo_ready;
    logic [7:0] pk_data, fifo_data;

    packet_formatter u_pkt (
        .clk(clk), .rst(pipe_rst),
        .s_valid(r_valid), .s_ready(r_ready), .s_ch(r_ch), .s_seq(r_seq),
        .s_raw(r_raw), .s_iir(r_iir), .s_fir(r_fir), .s_rms(r_rms),
        .s_dpdt(r_dpdt), .s_flags(r_flags),
        .m_valid(pk_valid), .m_ready(pk_ready), .m_data(pk_data)
    );

    // FIFO and UART are reset by POR only, so a pipeline reset never cuts a byte in half.
    sync_fifo #(.WIDTH(8), .DEPTH(16)) u_fifo (
        .clk(clk), .rst(rst),
        .s_valid(pk_valid), .s_ready(pk_ready), .s_data(pk_data),
        .m_valid(fifo_valid), .m_ready(fifo_ready), .m_data(fifo_data)
    );

    uart_tx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) u_uart_tx (
        .clk(clk), .rst(rst),
        .s_valid(fifo_valid), .s_ready(fifo_ready), .s_data(fifo_data),
        .tx(ftdi_rxd)
    );

    // ---- LEDs -----------------------------------------------------------------------------
    localparam int HB_N = CLK_HZ / 2;          // toggle every 0.5 s
    logic [$clog2(HB_N)-1:0] hb_cnt;
    logic                    hb;
    always_ff @(posedge clk) begin
        if (rst) begin
            hb_cnt <= '0;
            hb     <= 1'b0;
        end else if (hb_cnt == ($clog2(HB_N))'(HB_N - 1)) begin
            hb_cnt <= '0;
            hb     <= !hb;
        end else begin
            hb_cnt <= hb_cnt + 1'b1;
        end
    end

    assign led = {hb, err_ch, cfg_src, chid_err, overrun, contact_state};

    assign wifi_gpio0 = 1'b1;

    /* verilator lint_off UNUSEDSIGNAL */
    wire unused = &{1'b0, btn, cmd_count, adc_ain_pin};
    /* verilator lint_on UNUSEDSIGNAL */

endmodule

`default_nettype wire
