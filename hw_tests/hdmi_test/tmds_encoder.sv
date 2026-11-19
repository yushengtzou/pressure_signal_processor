// -----------------------------------------------------------------------------
// tmds_encoder — DVI 1.0 TMDS 8b/10b encoder (one channel), 1-cycle latency.
//   Stage A: transition-minimise 8 -> 9 bits (XOR or XNOR chain, q_m[8] = which)
//   Stage B: DC-balance using running disparity `cnt`, optionally invert, 9 -> 10
//   Blanking (de=0): send one of four control tokens selected by {c1,c0}, cnt=0.
// -----------------------------------------------------------------------------
`default_nettype none

module tmds_encoder (
    input  wire        clk,
    input  wire        rst,
    input  wire  [7:0] d,
    input  wire        c0,
    input  wire        c1,
    input  wire        de,
    output logic [9:0] q_out
);
    function automatic logic [3:0] ones8(input logic [7:0] v);
        logic [3:0] n;
        n = '0;
        for (int i = 0; i < 8; i++) n = n + 4'(v[i]);
        ones8 = n;
    endfunction

    logic [3:0] n1d, n1q;
    logic [8:0] q_m;
    logic       use_xnor, acc;
    logic signed [4:0] diff;      // n1q - n0q, range -8..+8, even
    logic signed [4:0] cnt;       // running disparity

    always_comb begin
        n1d = ones8(d);
        use_xnor = (n1d > 4'd4) || (n1d == 4'd4 && d[0] == 1'b0);
        // q_m[i] = q_m[i-1] XOR d[i] (XNOR if use_xnor): a prefix chain, written with a temp
        acc = d[0];
        q_m = {~use_xnor, 8'h00};
        q_m[0] = acc;
        for (int i = 1; i < 8; i++) begin
            acc    = use_xnor ? ~(acc ^ d[i]) : (acc ^ d[i]);
            q_m[i] = acc;
        end
        n1q  = ones8(q_m[7:0]);
        diff = $signed({1'b0, n1q} <<< 1) - 5'sd8;                    // n1q - (8 - n1q)
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            cnt   <= '0;
            q_out <= 10'b1101010100;
        end else if (!de) begin
            cnt <= '0;
            unique case ({c1, c0})
                2'b00: q_out <= 10'b1101010100;
                2'b01: q_out <= 10'b0010101011;
                2'b10: q_out <= 10'b0101010100;
                2'b11: q_out <= 10'b1010101011;
            endcase
        end else if (cnt == 0 || diff == 0) begin
            q_out <= {~q_m[8], q_m[8], q_m[8] ? q_m[7:0] : ~q_m[7:0]};
            cnt   <= q_m[8] ? cnt + diff : cnt - diff;
        end else if ((cnt > 0 && diff > 0) || (cnt < 0 && diff < 0)) begin
            q_out <= {1'b1, q_m[8], ~q_m[7:0]};
            cnt   <= cnt + (q_m[8] ? 5'sd2 : 5'sd0) - diff;
        end else begin
            q_out <= {1'b0, q_m[8], q_m[7:0]};
            cnt   <= cnt - (q_m[8] ? 5'sd0 : 5'sd2) + diff;
        end
    end
endmodule

`default_nettype wire
