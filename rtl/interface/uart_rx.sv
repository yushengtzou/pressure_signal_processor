// -----------------------------------------------------------------------------
// uart_rx — 8N1 receiver, bit timing from clk, 3-point majority per bit
// Tier 2 · Roadmap step 10 · docs/ip/uart_rx/spec.md
//
// rx must already be synchronised (sync_2ff in top, docs/conventions.md).
// cnt runs 0..CPB-1 inside a bit; samples at MID-1, MID, MID+1; the bit is
// decided at MID+1 (votes ≥ 2). START confirms the start bit at MID.
// -----------------------------------------------------------------------------
`default_nettype none

module uart_rx #(
    parameter int CLK_HZ = 25_000_000,
    parameter int BAUD   = 1_000_000
) (
    input  wire        clk,
    input  wire        rst,

    input  wire        rx,

    output logic       m_valid,     // one-cycle pulse
    output logic [7:0] m_data,
    output logic       frame_err    // one-cycle pulse
);

    localparam int CPB = CLK_HZ / BAUD;      // 25
    localparam int MID = CPB / 2;            // 12
    localparam int CW  = $clog2(CPB);

    typedef enum logic [2:0] {IDLE, START, BITS, STOP, WAIT_HI} state_t;
    state_t state;

    logic [CW-1:0] cnt;
    logic [1:0]    votes;
    logic [2:0]    bitn;
    logic [7:0]    shift_q;

    logic at_lo, at_mid, at_hi, at_end;
    assign at_lo  = (cnt == CW'(MID - 1));
    assign at_mid = (cnt == CW'(MID));
    assign at_hi  = (cnt == CW'(MID + 1));
    assign at_end = (cnt == CW'(CPB - 1));

    logic [1:0] votes_now;                    // votes including this clock's sample
    assign votes_now = votes + {1'b0, rx};

    logic bit_val;                            // majority, valid at MID+1
    assign bit_val = (votes_now >= 2'd2);

    always_ff @(posedge clk) begin
        if (rst) begin
            state     <= IDLE;
            m_valid   <= 1'b0;
            frame_err <= 1'b0;
            cnt       <= '0;
        end else begin
            m_valid   <= 1'b0;
            frame_err <= 1'b0;
            case (state)
                IDLE: if (!rx) begin
                    cnt   <= '0;
                    state <= START;
                end
                START: begin
                    cnt <= cnt + 1'b1;
                    if (at_mid && rx) state <= IDLE;  // not low at mid-bit: glitch
                    if (at_hi) begin                  // start bit confirmed; cnt keeps counting
                        votes <= '0;
                        bitn  <= '0;
                        state <= BITS;
                    end
                end
                BITS: begin
                    cnt <= at_end ? '0 : cnt + 1'b1;
                    if (at_lo || at_mid) votes <= votes_now;
                    if (at_hi) begin
                        shift_q <= {bit_val, shift_q[7:1]};   // LSB first
                        votes   <= '0;
                        if (bitn == 3'd7) state <= STOP;
                        bitn <= bitn + 1'b1;
                    end
                end
                STOP: begin
                    cnt <= at_end ? '0 : cnt + 1'b1;
                    if (at_lo || at_mid) votes <= votes_now;
                    if (at_hi) begin
                        votes <= '0;
                        if (bit_val) begin
                            m_data  <= shift_q;
                            m_valid <= 1'b1;
                            state   <= IDLE;
                        end else begin
                            frame_err <= 1'b1;
                            state     <= WAIT_HI;
                        end
                    end
                end
                WAIT_HI: if (rx) state <= IDLE;
                default: state <= IDLE;
            endcase
        end
    end

endmodule

`default_nettype wire
