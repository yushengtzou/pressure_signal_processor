// -----------------------------------------------------------------------------
// fir_filter
// Tier 1 · Roadmap step 3 · see docs/ip/fir_filter/spec.md
//
// STATUS: STUB. Ports and parameters below are a DRAFT starting point, not a
// decision. The engineer finalises them in spec.md before any RTL is written
// (CLAUDE.md §1). Outputs are tied off so the file lints and elaborates.
// -----------------------------------------------------------------------------
`default_nettype none

module fir_filter #(
    parameter int    N_TAPS    = 53,
    /* verilator lint_off UNUSEDPARAM */  // 目前只實作 PARALLEL = 1（循序 MAC）；4/8/N_TAPS 尚未實作
    parameter int    PARALLEL  = 1,     // multipliers: 1 = sequential MAC, 4/8 = folded, N_TAPS = fully parallel
    /* verilator lint_on UNUSEDPARAM */
    parameter int    DATA_W    = 13,    // input  Q?.?  TODO(engineer)
    parameter int    COEF_W    = 18,    // coeff  Q1.17? (MULT18X18D is 18x18 signed)
    parameter int    ACC_W     = 31,    // TODO(engineer): derive: DATA_W + COEF_W + ceil(log2(N_TAPS)) — is 40 enough / too much?
    parameter int    OUT_W     = 12,
    parameter COEF_FILE = "fir_coef.hex",   // synth 時相對於 rtl/dsp（Yosys 執行目錄）；sim 由測試傳入絕對路徑
    parameter int N_CH = 3
) (
    input  wire                     clk,
    input  wire                     rst,

    input  wire                     s_valid,
    output logic                    s_ready,   // low while the folded MAC is busy (PARALLEL < N_TAPS)
    input  wire [DATA_W-2:0]        s_data,
    input  wire [$clog2(N_CH)-1:0]  s_ch,

    output logic                    m_valid,
    input  wire                     m_ready,
    output logic [OUT_W-1:0]        m_data,
    output logic [$clog2(N_CH)-1:0] m_ch
);

    // ---- 衍生參數 -------------------------------------------------------
    localparam int CH_W     = 2;          // 通道編號寬度
    localparam int SLOT_N   = 64;          // 每通道格數：≥ N_TAPS 的最小 2 的次方
    localparam int SLOT_W   = 6;          // 格子位址寬度
    localparam int ADDR_W   = 8;          // 延遲線總位址寬度 = 通道 + 格子
    localparam int K_W      = 6;          // tap 計數器寬度
    localparam int FRAC     = 17;          // Q1.17 的小數位數
    localparam int OUT_MAX  = 4095;          // 飽和上限
    localparam logic signed [ACC_W-1:0] OUT_MAX_ACC = ACC_W'(OUT_MAX);   // 同上，和 rounded 同寬同號，供比較用

    // ---- FSM ------------------------------------------------------------
    typedef enum logic [2:0] { IDLE, WRITE, MAC, DRAIN, OUT } state_t;   // 五個狀態的名字
    state_t state, state_n;

    logic [K_W-1:0] k;
    logic           last_s3;    // stage 3 的 last 旗標：最後一個乘積已經加進累加器

    always_ff @(posedge clk) begin
        if (rst) state <= IDLE;
        else     state <= state_n;
    end

    always_ff @(posedge clk) begin
        if (rst)                 k <= '0;
        else if (state == IDLE)   k <= '0;
        else if (state == MAC)   k <= k + 1'b1;
    end

    always_comb begin
        state_n = state;            // 預設：留在原狀態
        case (state)
            IDLE:  if (s_valid && s_ready)  state_n = WRITE;
            WRITE:           state_n = MAC;
            MAC:   if (k == 52)  state_n = DRAIN;
            DRAIN: if (last_s3)  state_n = OUT;
            OUT:   if (m_valid && m_ready)  state_n = IDLE;
            default:         state_n = IDLE;
        endcase
    end

    assign s_ready = (state == IDLE) && !rst;
    assign m_valid = (state == OUT);

    // ---- WRITE 路徑 -----------------------------------------------------
    logic [DATA_W-2:0] data_q;               // 交接時鎖存的樣本
    logic [CH_W-1:0]   ch_q;                 // 交接時鎖存的通道
    logic [SLOT_W-1:0] wr_ptr   [N_CH];      // 每通道寫指標：指向最新樣本
    logic [K_W-1:0]    fill_cnt [N_CH];      // 每通道已寫入筆數

    // 交接那一拍鎖存
    always_ff @(posedge clk) begin
        if ( s_valid && s_ready) begin        // 交接成立的條件（和 FSM 的 IDLE 轉移一樣）
            data_q <= s_data;
            ch_q   <= s_ch;
        end
    end

    // WRITE 時更新指標和筆數
    always_ff @(posedge clk) begin
        if (rst) begin
            for (int c = 0; c < N_CH; c++) begin
                wr_ptr[c]   <= '0;
                fill_cnt[c] <= '0;
            end
        end else if (state == WRITE) begin
            wr_ptr[ch_q] <= wr_ptr[ch_q] + 1'b1;                         // 加 1
            if (fill_cnt[ch_q] != K_W'(N_TAPS))
                fill_cnt[ch_q] <= fill_cnt[ch_q] + 1'b1;                   // 加 1，到 N_TAPS 停住
        end
    end

    // ---- 延遲線（block RAM）---------------------------------------------
    logic signed [DATA_W-1:0] dline [N_CH * SLOT_N];   // 3 × 64 = 192 格，每格 13 bit
    logic [ADDR_W-1:0] wr_addr, rd_addr;
    logic signed [DATA_W-1:0] d_s1;             // stage 1：讀出的樣本

    // 寫入位址：舊指標 + 1
    assign wr_addr = {ch_q, wr_ptr[ch_q] + 1'b1};

    // stage 0：讀位址 = 最新 − k（6 bit 相減自動繞回）
    assign rd_addr = {ch_q, wr_ptr[ch_q] - k};

    // block RAM：寫入 + 同步讀出，陣列本身不 reset
    always_ff @(posedge clk) begin
        if (state == WRITE)
            dline[wr_addr] <= {1'b0, data_q};   // 補符號位成 13 bit
        d_s1 <= dline[rd_addr];
    end

    // ---- 係數 ROM ---------------------------------------------------------
    logic signed [COEF_W-1:0] coef_rom [N_TAPS];
    logic signed [COEF_W-1:0] h_s1;              // stage 1：讀出的係數

    initial $readmemh(COEF_FILE, coef_rom);

    always_ff @(posedge clk)
        h_s1 <= coef_rom[k];                   // 用哪個訊號當位址？

    // ---- stage 0：控制旗標 ------------------------------------------------
    logic valid_s0, first_s0, last_s0;

    assign valid_s0 = (state == MAC);                         // 哪個狀態在送出 tap？
    assign first_s0 = valid_s0 && (k == 0);                 // 第一個 tap
    assign last_s0  = valid_s0 && (k == K_W'(N_TAPS - 1));    // 最後一個 tap

    // ---- stage 1：旗標跟著資料走 -------------------------------------------
    logic valid_s1, first_s1, last_s1, mask_s1;

    always_ff @(posedge clk) begin
        if (rst) begin
            valid_s1 <= 1'b0;
            first_s1 <= 1'b0;
            last_s1  <= 1'b0;
        end else begin
            valid_s1 <= valid_s0;
            first_s1 <= first_s0;
            last_s1  <= last_s0;
        end
        mask_s1  <= (k >= fill_cnt[ch_q]);       // 這格還沒寫過 → 遮罩
    end

    // ---- stage 2：乘法 ----------------------------------------------------
    logic signed [DATA_W+COEF_W-1:0] mult;        // 組合乘法：兩邊都是 signed
    logic signed [DATA_W+COEF_W-1:0] prod_s2;     // 13 + 18 = 31 bit
    logic valid_s2, first_s2, last_s2;

    assign mult = d_s1 * h_s1;                    // 在 always_ff 外面

    always_ff @(posedge clk) begin
        if (rst) begin
            valid_s2 <= 1'b0;
            first_s2 <= 1'b0;
            last_s2  <= 1'b0;
        end else begin
            valid_s2 <= valid_s1;
            first_s2 <= first_s1;
            last_s2  <= last_s1;
        end
        prod_s2 <= mask_s1 ? '0 : mult;           // 只剩這一行
    end

    // ---- stage 3：累加 ----------------------------------------------------
    logic signed [ACC_W-1:0] acc;

    always_ff @(posedge clk) begin
        if (rst) last_s3 <= 1'b0;
        else     last_s3 <= valid_s2 && last_s2;

        if (valid_s2) begin
            if (first_s2) acc <= prod_s2;              // 第一個 tap：載入
            else     acc <= acc + prod_s2;                  // 其餘：累加
        end
    end

    // ---- stage 4：捨入、飽和、輸出暫存器 ----------------------------------
    logic signed [ACC_W-1:0] rounded;

    // 捨入：加 2^(FRAC-1) 後算術右移 FRAC 位
    assign rounded = (acc + ACC_W'(1 << (FRAC - 1))) >>> FRAC;

    always_ff @(posedge clk) begin
        if (last_s3) begin                       // 哪個旗標代表 acc 已經加完？
            if (rounded < 0)                 m_data <= '0;
            else if (rounded > OUT_MAX_ACC)      m_data <= OUT_W'(OUT_MAX);
            else                             m_data <= rounded[OUT_W-1:0];
            m_ch <= ch_q;                     // 這筆屬於哪個通道？
        end
    end

    // TODO(engineer): microarchitecture (docs/ip/fir_filter/microarch.md)
    //  - Delay line: shift register or circular buffer in RAM?
    //  - Schedule for PARALLEL = P: N_TAPS/P cycles per output; how are partial sums combined?
    //  - Pipeline registers: after multiply? after each adder-tree level?
    //  - Output: rounding mode (truncate / round-half-up / convergent) and saturation.
    //  - Symmetric coefficients (linear phase) -> pre-adder halves the multipliers. Use it?
    //  - Expected DSP usage at PARALLEL = 32 vs the 28 MULT18X18D available.

endmodule

`default_nettype wire
