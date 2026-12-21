// -----------------------------------------------------------------------------
// rms_engine — sliding-window RMS, N_CH channels time-multiplexed
// Tier 1 · Roadmap step 4 · docs/ip/rms_engine/spec.md, microarch.md
//
// One sample at a time: IDLE (accept) → READ (square, read oldest square)
// → UPDATE (sum − old + new, write new square) → SQRT (12 iterations) → OUT.
// Latency accept → m_valid = 15 cycles.
// -----------------------------------------------------------------------------
`default_nettype none

module rms_engine #(
    parameter int N_CH     = 3,
    parameter int IN_W     = 12,
    parameter int WIN_LOG2 = 5,
    parameter int OUT_W    = 12
) (
    input  wire              clk,
    input  wire              rst,

    input  wire              s_valid,
    output logic             s_ready,
    input  wire [IN_W-1:0]   s_data,      // UQ12.0
    input  wire [1:0]        s_ch,

    output logic             m_valid,
    input  wire              m_ready,
    output logic [OUT_W-1:0] m_data,      // UQ12.0, floor(sqrt(floor(sum / N)))
    output logic [1:0]       m_ch
);

    localparam int SQ_W  = 2 * IN_W;               // 24: 4095^2 < 2^24
    localparam int SUM_W = SQ_W + WIN_LOG2;        // 29
    localparam int N     = 1 << WIN_LOG2;          // 32
    localparam int AW    = 2 + WIN_LOG2;           // {ch, slot}
    localparam int REM_W = OUT_W + 2;              // 14: max partial remainder 16,379

    typedef enum logic [2:0] {IDLE, READ, UPDATE, SQRT, OUT} state_t;
    state_t state;

    logic [IN_W-1:0]      x_q;
    logic [1:0]           ch_q;
    logic [SQ_W-1:0]      sq_q;                    // new square
    logic [SQ_W-1:0]      rd_q;                    // oldest square read from the window RAM
    logic [SQ_W-1:0]      mem [0:(1<<AW)-1];       // window RAM, not reset
    logic [WIN_LOG2-1:0]  wr_ptr [N_CH];
    logic [WIN_LOG2:0]    count  [N_CH];           // samples written, saturates at N
    logic [SUM_W-1:0]     sum    [N_CH];

    logic [SQ_W-1:0]      rad;                     // radicand, shifted left 2 per iteration
    logic [REM_W-1:0]     rem;
    logic [OUT_W-1:0]     root;
    logic [3:0]           iter;

    logic [AW-1:0]        addr;
    assign addr = {ch_q, wr_ptr[ch_q]};

    // ---- sliding-sum update (UPDATE state) — subtract first, then add -------
    logic [SQ_W-1:0]  old_sq;
    logic [SUM_W-1:0] sum_minus, sum_new;
    assign old_sq    = (count[ch_q] == (WIN_LOG2+1)'(N)) ? rd_q : '0;   // unwritten slot = 0
    assign sum_minus = sum[ch_q] - SUM_W'(old_sq);                      // ≥ 0: old_sq is in sum
    assign sum_new   = sum_minus + SUM_W'(sq_q);

    // ---- one restoring square-root iteration (SQRT state) -------------------
    logic [REM_W+1:0] rem_sh, trial;                // 16 bit working width
    logic             take;
    assign rem_sh = {rem, rad[SQ_W-1 -: 2]};
    assign trial  = {2'b00, root, 2'b01};
    assign take   = (rem_sh >= trial);

    logic [REM_W+1:0] rem_next_w;
    logic [OUT_W-1:0] root_next;
    assign rem_next_w = take ? rem_sh - trial : rem_sh;
    assign root_next  = {root[OUT_W-2:0], take};

    assign s_ready = (state == IDLE) && !rst;
    assign m_valid = (state == OUT);

    always_ff @(posedge clk) begin
        if (rst) begin
            state <= IDLE;
            for (int c = 0; c < N_CH; c++) begin
                wr_ptr[c] <= '0;
                count[c]  <= '0;
                sum[c]    <= '0;
            end
        end else begin
            case (state)
                IDLE: if (s_valid) begin
                    x_q   <= s_data;
                    ch_q  <= s_ch;
                    state <= READ;
                end
                READ: begin
                    sq_q  <= x_q * x_q;               // 12×12 → 24, one MULT18X18D
                    rd_q  <= mem[addr];                // synchronous read
                    state <= UPDATE;
                end
                UPDATE: begin
                    mem[addr]     <= sq_q;             // same slot: oldest out, newest in
                    sum[ch_q]     <= sum_new;
                    wr_ptr[ch_q]  <= wr_ptr[ch_q] + 1'b1;
                    if (count[ch_q] != (WIN_LOG2+1)'(N))
                        count[ch_q] <= count[ch_q] + 1'b1;
                    rad   <= sum_new[SUM_W-1 -: SQ_W]; // sum >> WIN_LOG2
                    rem   <= '0;
                    root  <= '0;
                    iter  <= '0;
                    state <= SQRT;
                end
                SQRT: begin
                    rad  <= {rad[SQ_W-3:0], 2'b00};
                    rem  <= rem_next_w[REM_W-1:0];
                    root <= root_next;
                    iter <= iter + 1'b1;
                    if (iter == 4'(OUT_W - 1)) begin
                        m_data <= root_next;
                        m_ch   <= ch_q;
                        state  <= OUT;
                    end
                end
                OUT: if (m_ready) state <= IDLE;
                default: state <= IDLE;
            endcase
        end
    end

    // rem_next_w never exceeds REM_W bits (spec bound 16,379 < 2^14); top bits are always 0.
    /* verilator lint_off UNUSEDSIGNAL */
    wire unused = &{1'b0, rem_next_w[REM_W+1:REM_W]};
    /* verilator lint_on UNUSEDSIGNAL */

`ifndef SYNTHESIS
    always_ff @(posedge clk)
        if (!rst && state == SQRT) assert (rem_next_w[REM_W+1:REM_W] == 2'b00);
`endif

endmodule

`default_nettype wire
