// -----------------------------------------------------------------------------
// sensor_acquisition — MAX11125 manual-mode round robin, N_CH channels per tick
// Tier 1 · Roadmap step 8 · docs/ip/sensor_acquisition/spec.md
//
// Init: 0x0040 (reset all registers), then 2 × "select ch0" warm-up frames.
// Per sample_tick, frame k sends "select ch(k+1 mod N_CH)" and receives the
// result of the channel chosen in the previous frame (manual mode: result in
// the next frame). Each result is tagged with the CHAN_ID the ADC returns.
// -----------------------------------------------------------------------------
`default_nettype none

module sensor_acquisition #(
    parameter int N_CH  = 3,
    parameter int CH_W  = 2,
    parameter int ADC_W = 12
) (
    input  wire              clk,
    input  wire              rst,

    input  wire              sample_tick,

    output logic             spi_start,
    output logic [15:0]      spi_tx,
    input  wire  [15:0]      spi_rx,
    input  wire              spi_busy,
    input  wire              spi_done,

    output logic             m_valid,
    input  wire              m_ready,
    output logic [CH_W-1:0]  m_chan,
    output logic [ADC_W-1:0] m_data,      // UQ12.0, 0..3.3 V

    output logic             overrun,     // sticky
    output logic             chid_err     // sticky
);

    localparam logic [15:0] CMD_RESET  = 16'h0040;   // SCAN=0000, RESET=10
    localparam logic [15:0] CMD_MANUAL = 16'h0804;   // SCAN=0001, CHAN_ID=1; OR in CHSEL << 7

    typedef enum logic [2:0] {INIT_START, INIT_WAIT, IDLE, START, WAIT, OUT, NEXT} state_t;
    state_t state;

    logic [1:0] frame;

    // channel selected by this frame: init → ch0, run frame k → (k+1) mod N_CH
    logic [CH_W-1:0] sel_ch;
    always_comb begin
        if (state == INIT_START || state == INIT_WAIT) sel_ch = '0;
        else if (frame == 2'(N_CH - 1))               sel_ch = '0;
        else                                           sel_ch = CH_W'(frame + 2'd1);
    end

    always_comb begin
        if ((state == INIT_START || state == INIT_WAIT) && frame == 2'd0) spi_tx = CMD_RESET;
        else spi_tx = CMD_MANUAL | (16'(sel_ch) << 7);
    end

    assign spi_start = (state == INIT_START) || (state == START);
    assign m_valid   = (state == OUT);

    logic chid_ok;
    assign chid_ok = (spi_rx[15:12] < 4'(N_CH));

    always_ff @(posedge clk) begin
        if (rst) begin
            state    <= INIT_START;
            frame    <= '0;
            overrun  <= 1'b0;
            chid_err <= 1'b0;
        end else begin
            if (sample_tick && state != IDLE && state != INIT_START && state != INIT_WAIT)
                overrun <= 1'b1;                             // tick lost (spec R3)
            case (state)
                INIT_START: if (!spi_busy) state <= INIT_WAIT;
                INIT_WAIT: if (spi_done) begin
                    if (frame == 2'd2) begin
                        frame <= '0;
                        state <= IDLE;
                    end else begin
                        frame <= frame + 2'd1;
                        state <= INIT_START;
                    end
                end
                IDLE: if (sample_tick) begin
                    frame <= '0;
                    state <= START;
                end
                START: if (!spi_busy) state <= WAIT;
                WAIT: if (spi_done) begin
                    m_chan <= spi_rx[CH_W+11:12];
                    m_data <= spi_rx[ADC_W-1:0];
                    if (chid_ok) begin
                        state <= OUT;
                    end else begin
                        chid_err <= 1'b1;
                        state    <= NEXT;
                    end
                end
                OUT: if (m_ready) state <= NEXT;
                NEXT: begin
                    if (frame == 2'(N_CH - 1)) state <= IDLE;
                    else begin
                        frame <= frame + 2'd1;
                        state <= START;
                    end
                end
                default: state <= IDLE;
            endcase
        end
    end

endmodule

`default_nettype wire
