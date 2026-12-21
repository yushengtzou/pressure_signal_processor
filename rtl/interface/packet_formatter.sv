// -----------------------------------------------------------------------------
// packet_formatter — one sample record → 15-byte packet (docs/protocol.md)
// Tier 2 · Roadmap step 10 · docs/ip/packet_formatter/spec.md
//
// Byte 0 0xA5 | 1 type/ch | 2 seq | 3-12 raw iir fir rms dpdt (LE) | 13 flags | 14 CRC-8
// CRC-8 poly 0x07, init 0, over bytes 1..13, updated as each byte is handed off.
// -----------------------------------------------------------------------------
`default_nettype none

module packet_formatter (
    input  wire               clk,
    input  wire               rst,

    input  wire               s_valid,
    output logic              s_ready,
    input  wire [1:0]         s_ch,
    input  wire [7:0]         s_seq,
    input  wire [11:0]        s_raw,
    input  wire [11:0]        s_iir,
    input  wire [11:0]        s_fir,
    input  wire [11:0]        s_rms,
    input  wire signed [12:0] s_dpdt,
    input  wire [7:0]         s_flags,

    output logic              m_valid,
    input  wire               m_ready,
    output logic [7:0]        m_data
);

    localparam logic [7:0] SYNC     = 8'hA5;
    localparam logic [3:0] TYPE_SMP = 4'h1;

    logic [1:0]  ch_q;
    logic [7:0]  seq_q, flags_q, crc_q;
    logic [11:0] raw_q, iir_q, fir_q, rms_q;
    logic [15:0] dpdt_q;                         // sign-extended
    logic [3:0]  idx;

    assign s_ready = !m_valid && !rst;

    always_comb begin
        case (idx)
            4'd0:    m_data = SYNC;
            4'd1:    m_data = {TYPE_SMP, 2'b00, ch_q};
            4'd2:    m_data = seq_q;
            4'd3:    m_data = raw_q[7:0];
            4'd4:    m_data = {4'h0, raw_q[11:8]};
            4'd5:    m_data = iir_q[7:0];
            4'd6:    m_data = {4'h0, iir_q[11:8]};
            4'd7:    m_data = fir_q[7:0];
            4'd8:    m_data = {4'h0, fir_q[11:8]};
            4'd9:    m_data = rms_q[7:0];
            4'd10:   m_data = {4'h0, rms_q[11:8]};
            4'd11:   m_data = dpdt_q[7:0];
            4'd12:   m_data = dpdt_q[15:8];
            4'd13:   m_data = flags_q;
            default: m_data = crc_q;
        endcase
    end

    // CRC-8 of the byte being handed off, bit-serial definition unrolled (spec §6)
    logic [7:0] crc_next;
    always_comb begin
        crc_next = crc_q ^ m_data;
        for (int i = 0; i < 8; i++)
            crc_next = crc_next[7] ? ({crc_next[6:0], 1'b0} ^ 8'h07) : {crc_next[6:0], 1'b0};
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            m_valid <= 1'b0;
            idx     <= '0;
        end else if (s_valid && s_ready) begin
            ch_q    <= s_ch;
            seq_q   <= s_seq;
            raw_q   <= s_raw;
            iir_q   <= s_iir;
            fir_q   <= s_fir;
            rms_q   <= s_rms;
            dpdt_q  <= {{3{s_dpdt[12]}}, s_dpdt};
            flags_q <= s_flags;
            crc_q   <= 8'h00;
            idx     <= '0;
            m_valid <= 1'b1;
        end else if (m_valid && m_ready) begin
            if (idx != 4'd0) crc_q <= crc_next;   // bytes 1..13 (14 = CRC itself, ignored)
            if (idx == 4'd14) m_valid <= 1'b0;
            else              idx     <= idx + 4'd1;
        end
    end

endmodule

`default_nettype wire
