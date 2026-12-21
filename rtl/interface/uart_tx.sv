// -----------------------------------------------------------------------------
// uart_tx
// Tier 1 · Roadmap step 1 · see docs/ip/uart_tx/spec.md
//
// STATUS: RTL complete, pending verification
// decision. The engineer finalises them in spec.md before any RTL is written
// (CLAUDE.md §1). Outputs are tied off so the file lints and elaborates.
// -----------------------------------------------------------------------------
`default_nettype none

module uart_tx #(
    parameter int CLK_HZ = 25_000_000,
    parameter int BAUD   = 115_200      // TODO(engineer): 115200 vs 921600 vs 3M — what does the data rate need?
) (
    input  wire       clk,
    input  wire       rst,

    // Byte stream in (valid/ready)
    input  wire       s_valid,
    output logic      s_ready,
    input  wire [7:0] s_data,

    // Serial out (idle high), to FT231X RXD
    output logic      tx
);
    logic bit_done;
    logic last_bit;
    typedef enum logic {IDLE, BUSY} state_t;
    state_t state, next_state;

    localparam int CLKS_PER_BIT = CLK_HZ / BAUD;   // 217
    localparam int FRAME_BITS = 10;   // 1 start + 8 data + 1 stop
    logic [$clog2(CLKS_PER_BIT)-1:0] baud_cnt;
    logic [$clog2(FRAME_BITS)-1:0]   bit_cnt;
    // 比較用的常數宣告成和計數器同寬，避免和 32-bit int 比較（Verilator WIDTHEXPAND）
    localparam logic [$clog2(CLKS_PER_BIT)-1:0] BAUD_LAST = ($clog2(CLKS_PER_BIT))'(CLKS_PER_BIT - 1);   // 216
    localparam logic [$clog2(FRAME_BITS)-1:0]   BIT_LAST  = ($clog2(FRAME_BITS))'(FRAME_BITS - 1);     // 9

    // 2 狀態 FSM + 10-bit shift register，見 microarch.md
    always_ff @(posedge clk) begin
        if (rst) state <= IDLE;
        else     state <= next_state;
    end

    //  - Baud tick generator
    logic load;
    assign load     = s_valid && s_ready;              // 交接發生
    assign bit_done = (state == BUSY) && (baud_cnt == BAUD_LAST);

    always_ff @(posedge clk) begin
        if (rst)                 baud_cnt <= '0;
        else if (load)           baud_cnt <= '0;       // 交接時歸零
        else if (state == BUSY) begin
            if (bit_done)        baud_cnt <= '0;       // 一個 bit 數完，歸零
            else                 baud_cnt <= baud_cnt + 1'b1;
        end
    end

    //  - Bit count generator
    assign last_bit = (bit_cnt == BIT_LAST);

    always_ff @(posedge clk) begin
        if (rst)            bit_cnt <= '0;
        else if (load)      bit_cnt <= '0;           // 交接時歸零
        else if (bit_done)   bit_cnt <= bit_cnt + 1'b1;   // 每送完一個 bit 加 1
    end

    // next_state
    always_comb begin
        next_state = state;              // 預設保持不變
        case (state)
            IDLE: if (s_valid && s_ready) next_state = BUSY;
            BUSY: if (bit_done && last_bit) next_state = IDLE;
        endcase
    end

    // shift register, tx
    logic [9:0] shreg;

    always_ff @(posedge clk) begin
        if (rst)           shreg <= '1;   
        else if (load)     shreg <= {1'b1, s_data, 1'b0};
        else if (bit_done) shreg <= {1'b1, shreg[9:1]};
    end

    always_ff @(posedge clk) begin
        if (rst) tx <= 1'b1;
        else     tx <= shreg[0];
    end

    assign s_ready = (state == IDLE) && !rst;

endmodule

`default_nettype wire
