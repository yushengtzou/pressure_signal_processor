// -----------------------------------------------------------------------------
// sync_fifo
// Tier 1 · Roadmap step 2 · see docs/ip/sync_fifo/spec.md
//
// STATUS: STUB. Ports and parameters below are a DRAFT starting point, not a
// decision. The engineer finalises them in spec.md before any RTL is written
// (CLAUDE.md §1). Outputs are tied off so the file lints and elaborates.
// -----------------------------------------------------------------------------
`default_nettype none

module sync_fifo #(
    parameter int WIDTH = 8,
    parameter int DEPTH = 8            
) (
    input  wire              clk,
    input  wire              rst,

    input  wire              s_valid,   // push
    output logic             s_ready,   // !full
    input  wire [WIDTH-1:0]  s_data,

    output logic             m_valid,   // !empty
    input  wire              m_ready,   // pop
    output logic [WIDTH-1:0] m_data
);

    //  - Storage: register array or inferred RAM (LUTRAM / DP16KD)? Read latency 0 (FWFT) or 1?
    localparam int ADDR_W = $clog2(DEPTH);   // DEPTH = 8 → 3
    logic [WIDTH-1:0] mem [DEPTH];   // 8 格，每格 8 bit
    logic [ADDR_W:0] rd_ptr;   // [3:0]，一個 4 bit 的數
    logic [ADDR_W:0] wr_ptr;   // 寫指標：4 bit（3 bit 位址 + 1 bit 圈數）
    logic push;
    logic pop;
    logic full;
    logic empty;

    //  - Pointer scheme: extra wrap bit, or a counter?
    //  - Simultaneous push & pop when full / when empty — defined behaviour?
    always_ff @(posedge clk) begin
        if (push) mem[wr_ptr[ADDR_W-1:0]] <= s_data;
    end

    // ---- 控制訊號（Datapath 第 1、2、4 項）----
    assign push  = s_valid && s_ready;
    assign pop   = m_valid && m_ready;
    assign empty = (wr_ptr == rd_ptr);
    assign full  = (wr_ptr[ADDR_W] != rd_ptr[ADDR_W]) && (wr_ptr[ADDR_W-1:0] == rd_ptr[ADDR_W-1:0]);

    // ---- 寫指標 ----
    always_ff @(posedge clk) begin
        if (rst)       wr_ptr <= '0;
        else if (push) wr_ptr <= wr_ptr + 1'b1;
    end
    // ---- 讀指標 ----
    always_ff @(posedge clk) begin
        if (rst)       rd_ptr <= '0;
        else if (pop) rd_ptr <= rd_ptr + 1'b1;
    end

    // ---- 輸出（Datapath 第 3、4 項）----
    assign s_ready = !full && !rst;
    assign m_valid = !empty;
    assign m_data  = mem[rd_ptr[ADDR_W-1:0]];

endmodule

`default_nettype wire
