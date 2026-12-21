// -----------------------------------------------------------------------------
// biquad_iir
// Tier 1 · see docs/ip/biquad_iir/spec.md (v1.2) and microarch.md (v1.2)
//
// 2nd-order Butterworth low-pass, fc = 30 Hz @ fs = 1 kHz per channel, 3 channels
// time-multiplexed. Direct Form II Transposed, one shared signed 18x18 multiplier
// (5 products per sample) and one shared 44-bit adder (7 operations per sample).
//
// Fixed-point contract (spec.md §6), X = s_data - 2048:
//   U  = (B0*X)*256 + D1          Y   = R(U,16)            R(v,k) = floor((v + 2^(k-1)) / 2^k)
//   N1 = (B1*X)*256 - A1*Y + D2   N2  = (B2*X)*256 - A2*Y
//   raw = R(Y,8) + 2048           out = clamp(raw, 0, 4095)    (D1,D2) <- (N1,N2)
//
// Schedule (microarch.md §3). C0 = input handshake edge; Ck = k-th edge after it.
//   C1  M  <- B0*X
//   C2  P  <- M<<8          T  <- M<<8 + D1          (T holds U)
//   C3  Y  <- (T + 32768) >>> 16
//   C4  M  <- A1*H          T  <- Q + D2             (Q = 1024*X*256 = X<<18)
//   C5  M  <- A1*L          T  <- T - M<<8           (M = A1*H)
//   C6  M  <- A2*H          N1 <- T - M              (M = A1*L)
//   C7  M  <- A2*L          T  <- P - M<<8           (M = A2*H; B2 = B0 so P is reused)
//   C8                      T  <- T - M              (M = A2*L; T holds N2)
//   C9                      Z  <- (Y + 128) >>> 8
//   C10 commit D1[ch] <- N1, D2[ch] <- T; output register <- sat(Z); m_valid = 1
//   C11 earliest output handshake -> IDLE;  C12 earliest next input handshake
// Y (21 bit) is split into H = Y >>> 8 (signed 13) and L = Y[7:0] (unsigned 8) so that
// both multiplier operands fit 18 bit signed: A*Y = (A*H)<<8 + A*L.
// -----------------------------------------------------------------------------
`default_nettype none

module biquad_iir (
    input  wire         clk,
    input  wire         rst,        // synchronous, active high

    input  wire         s_valid,
    output logic        s_ready,
    input  wire  [11:0] s_data,     // UQ12.0 ADC code
    input  wire  [1:0]  s_ch,       // 0..2; 3 is illegal (system guarantees it never occurs)

    output logic        m_valid,
    input  wire         m_ready,
    output logic [11:0] m_data,     // UQ12.0, saturated to 0..4095
    output logic [1:0]  m_ch
);

    // ---- Coefficients, signed Q2.16 (spec.md §3, corrected table) ---------------------
    // B1 = 1024 is not stored: 1024*X*256 = X<<18, so it needs no multiplier.
    localparam logic signed [17:0] B0 =  18'sd513;      // = B2
    localparam logic signed [17:0] A1 = -18'sd113687;
    localparam logic signed [17:0] A2 =  18'sd50201;

    localparam logic [43:0] ROUND_U = 44'd32768;        // 2^15: half LSB of R(U,16)
    localparam logic [43:0] ROUND_Y = 44'd128;          // 2^7 : half LSB of R(Y,8)

    // ---- Control: IDLE -> RUN (step 1..10) -> OUT ----------------------------------------
    typedef enum logic [1:0] { IDLE, RUN, OUT } state_t;
    state_t     state;
    logic [3:0] step;           // in RUN: the edge at the end of this cycle is C<step>

    always_ff @(posedge clk) begin
        if (rst) begin
            state <= IDLE;
            step  <= '0;
        end else begin
            case (state)
                IDLE: if (s_valid && s_ready) begin
                          state <= RUN;
                          step  <= 4'd1;
                      end
                RUN:  if (step == 4'd10) state <= OUT;
                      else               step  <= step + 4'd1;
                OUT:  if (m_ready)       state <= IDLE;
                default:                 state <= IDLE;
            endcase
        end
    end

    assign s_ready = (state == IDLE) && !rst;
    assign m_valid = (state == OUT);

    // ---- Input latch (C0) ---------------------------------------------------------------
    logic signed [11:0] x_q;     // Q12.0, centred: s_data - 2048, exact range -2048..2047
    logic        [1:0]  ch_q;
    /* verilator lint_off UNUSEDSIGNAL */  // x_wide[12] is always a copy of x_wide[11] (range -2048..2047)
    logic signed [12:0] x_wide;  // 13-bit signed subtraction, then narrowed losslessly
    /* verilator lint_on UNUSEDSIGNAL */

    assign x_wide = $signed({1'b0, s_data}) - 13'sd2048;

    always_ff @(posedge clk) begin
        if (s_valid && s_ready) begin
            x_q  <= x_wide[11:0];
            ch_q <= s_ch;
        end
    end

    // ---- Per-channel state, signed Q13.24 (37 bit) --------------------------------------
    logic signed [36:0] d1_q [3];
    logic signed [36:0] d2_q [3];
    logic signed [36:0] d1_sel, d2_sel;   // state of the channel being processed

    always_comb begin
        case (ch_q)
            2'd0:    begin d1_sel = d1_q[0]; d2_sel = d2_q[0]; end
            2'd1:    begin d1_sel = d1_q[1]; d2_sel = d2_q[1]; end
            default: begin d1_sel = d1_q[2]; d2_sel = d2_q[2]; end
        endcase
    end

    // ---- Datapath registers (not reset: only read after being written in RUN) ---------
    logic signed [35:0] m_q;     // product register; Q2.16*Q12.0 = F16, A*H = F16, A*L = F24
    logic        [43:0] p_q;     // signed Q20.24: (B0*X)*256, reused for N2 since B2 = B0
    logic        [43:0] t_q;     // signed Q20.24: running sum U, then N1 partial, then N2
    logic signed [36:0] n1_q;    // Q13.24: next D1, held until the commit at C10
    logic signed [20:0] y_q;     // Q13.8 : feedback value Y = R(U,16)
    logic signed [13:0] z_q;     // Q14.0 : R(Y,8), still centred, before offset and clamp

    // H / L split of Y for the 18x18 multiplier (microarch.md §4.2)
    logic signed [17:0] y_hi;    // sign-extended Y[20:8]
    logic signed [17:0] y_lo;    // zero-extended Y[7:0], always >= 0
    assign y_hi = {{5{y_q[20]}}, y_q[20:8]};
    assign y_lo = {10'b0, y_q[7:0]};

    // ---- Shared multiplier -------------------------------------------------------------
    logic signed [17:0] mul_a, mul_b;
    logic signed [35:0] mul_p;
    logic               mul_en;

    always_comb begin
        mul_en = 1'b1;
        case (step)
            4'd1:    begin mul_a = B0; mul_b = {{6{x_q[11]}}, x_q}; end
            4'd4:    begin mul_a = A1; mul_b = y_hi; end
            4'd5:    begin mul_a = A1; mul_b = y_lo; end
            4'd6:    begin mul_a = A2; mul_b = y_hi; end
            4'd7:    begin mul_a = A2; mul_b = y_lo; end
            default: begin mul_a = B0; mul_b = '0; mul_en = 1'b0; end
        endcase
    end

    assign mul_p = mul_a * mul_b;

    always_ff @(posedge clk) begin
        if (state == RUN && mul_en) m_q <= mul_p;
    end

    // ---- Shared 44-bit adder: alu = opa + opb, or opa - opb when alu_sub ----------------
    // Two's complement, so one unsigned adder serves signed values: opa + ~opb + 1.
    logic [43:0] opa, opb, alu;
    logic        alu_sub;

    logic [43:0] m_ext, m_sh8, q_ext, d1_ext, d2_ext, y_ext;
    assign m_ext  = {{8{m_q[35]}}, m_q};             // M      (sign-extended)
    assign m_sh8  = {m_q, 8'b0};                     // M << 8 (36 + 8 = 44 bit, sign kept)
    assign q_ext  = {{14{x_q[11]}}, x_q, 18'b0};     // Q = X << 18
    assign d1_ext = {{7{d1_sel[36]}}, d1_sel};
    assign d2_ext = {{7{d2_sel[36]}}, d2_sel};
    assign y_ext  = {{23{y_q[20]}}, y_q};

    always_comb begin
        alu_sub = 1'b0;
        opa     = t_q;
        opb     = '0;
        case (step)
            4'd2: begin opa = d1_ext; opb = m_sh8;   end           // U  = M<<8 + D1
            4'd3: begin opa = t_q;    opb = ROUND_U; end           // U + 2^15
            4'd4: begin opa = q_ext;  opb = d2_ext;  end           // Q + D2
            4'd5: begin opa = t_q;    opb = m_sh8;   alu_sub = 1'b1; end   // - (A1*H)<<8
            4'd6: begin opa = t_q;    opb = m_ext;   alu_sub = 1'b1; end   // - A1*L
            4'd7: begin opa = p_q;    opb = m_sh8;   alu_sub = 1'b1; end   // P - (A2*H)<<8
            4'd8: begin opa = t_q;    opb = m_ext;   alu_sub = 1'b1; end   // - A2*L
            4'd9: begin opa = y_ext;  opb = ROUND_Y; end           // Y + 2^7
            default: ;
        endcase
    end

    assign alu = opa + (opb ^ {44{alu_sub}}) + {43'b0, alu_sub};

    always_ff @(posedge clk) begin
        if (state == RUN) begin
            case (step)
                4'd2: begin p_q <= m_sh8; t_q <= alu; end
                4'd3: y_q  <= alu[36:16];     // >>> 16; bits 43:37 are sign copies (proof: microarch §4)
                4'd4: t_q  <= alu;
                4'd5: t_q  <= alu;
                4'd6: n1_q <= alu[36:0];      // Q13.24; bits 43:37 are sign copies
                4'd7: t_q  <= alu;
                4'd8: t_q  <= alu;
                4'd9: z_q  <= alu[21:8];      // >>> 8; Y + 128 fits 22 bit
                default: ;
            endcase
        end
    end

    // ---- Commit (C10): state write-back and output register -----------------------------
    logic commit;
    assign commit = (state == RUN) && (step == 4'd10);

    always_ff @(posedge clk) begin
        if (rst) begin
            for (int i = 0; i < 3; i++) begin
                d1_q[i] <= '0;
                d2_q[i] <= '0;
            end
        end else if (commit) begin
            for (int i = 0; i < 3; i++) begin
                if (ch_q == 2'(i)) begin
                    d1_q[i] <= n1_q;
                    d2_q[i] <= t_q[36:0];
                end
            end
        end
    end

    // Output: Z < -2048 -> 0, Z > 2047 -> 4095, else Z + 2048 = Z[11:0] with bit 11 flipped.
    logic [11:0] out_code;
    always_comb begin
        if (z_q < -14'sd2048)     out_code = 12'd0;
        else if (z_q > 14'sd2047) out_code = 12'd4095;
        else                      out_code = {~z_q[11], z_q[10:0]};
    end

    always_ff @(posedge clk) begin
        if (commit) begin
            m_data <= out_code;
            m_ch   <= ch_q;
        end
    end

`ifndef SYNTHESIS
    // Simulation-only assertion flag for spec.md §4: s_ch = 3 must never be presented.
    // Read by the testbench (V1); the hardware gives s_ch = 3 no defined behaviour.
    /* verilator lint_off UNUSEDSIGNAL */  // read only through VPI by cocotb
    logic sim_illegal_ch /* verilator public_flat_rd */;
    /* verilator lint_on UNUSEDSIGNAL */
    always_ff @(posedge clk) begin
        if (rst)                                   sim_illegal_ch <= 1'b0;
        else if (s_valid && s_ch == 2'd3)            sim_illegal_ch <= 1'b1;
    end
`endif

endmodule

`default_nettype wire
