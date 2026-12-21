// -----------------------------------------------------------------------------
// dsp_sequencer — drives one sample at a time through every DSP IP and emits a record
// Tier 2 (system glue) · docs/ip/dsp_sequencer/spec.md, architecture.md D4/D5
//
// IDLE → IIR → FIR → RMS(fir) → DER(iir) → CD(iir, dpdt) → REC → IDLE
// Each step: *_S drives <ip>_s_valid until accepted, *_W drives <ip>_m_ready until
// the result arrives. The DSP IPs are instantiated outside (in top / the testbench).
// -----------------------------------------------------------------------------
`default_nettype none

module dsp_sequencer #(
    parameter int N_CH = 3
) (
    input  wire               clk,
    input  wire               rst,

    // samples from sensor_acquisition
    input  wire               s_valid,
    output logic              s_ready,
    input  wire [1:0]         s_ch,
    input  wire [11:0]        s_data,

    input  wire               cfg_src,        // 1 = test pattern instead of ADC
    input  wire               st_overrun,
    input  wire               st_chid_err,

    // biquad_iir
    output logic              iir_s_valid,
    input  wire               iir_s_ready,
    output logic [11:0]       iir_s_data,
    output logic [1:0]        iir_s_ch,
    input  wire               iir_m_valid,
    output logic              iir_m_ready,
    input  wire [11:0]        iir_m_data,
    input  wire [1:0]         iir_m_ch,
    // fir_filter
    output logic              fir_s_valid,
    input  wire               fir_s_ready,
    output logic [11:0]       fir_s_data,
    output logic [1:0]        fir_s_ch,
    input  wire               fir_m_valid,
    output logic              fir_m_ready,
    input  wire [11:0]        fir_m_data,
    input  wire [1:0]         fir_m_ch,
    // rms_engine
    output logic              rms_s_valid,
    input  wire               rms_s_ready,
    output logic [11:0]       rms_s_data,
    output logic [1:0]        rms_s_ch,
    input  wire               rms_m_valid,
    output logic              rms_m_ready,
    input  wire [11:0]        rms_m_data,
    input  wire [1:0]         rms_m_ch,
    // derivative
    output logic              der_s_valid,
    input  wire               der_s_ready,
    output logic [11:0]       der_s_data,
    output logic [1:0]        der_s_ch,
    input  wire               der_m_valid,
    output logic              der_m_ready,
    input  wire signed [12:0] der_m_data,
    input  wire [1:0]         der_m_ch,
    // contact_detector
    output logic              cd_s_valid,
    input  wire               cd_s_ready,
    output logic [1:0]        cd_s_ch,
    output logic [11:0]       cd_s_pressure,
    output logic signed [12:0] cd_s_dpdt,
    input  wire               cd_m_valid,
    output logic              cd_m_ready,
    input  wire [1:0]         cd_m_ch,
    input  wire [2:0]         cd_m_event,
    input  wire               cd_m_contact,

    // record to packet_formatter
    output logic              r_valid,
    input  wire               r_ready,
    output logic [1:0]        r_ch,
    output logic [7:0]        r_seq,
    output logic [11:0]       r_raw,
    output logic [11:0]       r_iir,
    output logic [11:0]       r_fir,
    output logic [11:0]       r_rms,
    output logic signed [12:0] r_dpdt,
    output logic [7:0]        r_flags,

    output logic              err_ch          // sticky: an IP returned the wrong channel
);

    typedef enum logic [3:0] {
        IDLE, IIR_S, IIR_W, FIR_S, FIR_W, RMS_S, RMS_W, DER_S, DER_W, CD_S, CD_W, REC
    } state_t;
    state_t state;

    logic [1:0]         ch_q;
    logic [11:0]        raw_q, y_q, f_q, r_q;
    logic signed [12:0] d_q;
    logic [2:0]         ev_q;
    logic               contact_q, src_q;
    logic [15:0]        n [N_CH];             // per-channel sample count
    logic [15:0]        lfsr;

    // ---- test pattern (spec §6) ---------------------------------------------
    logic [9:0]  n_cur;                       // pattern uses n[9:0] only
    logic [11:0] pattern;
    logic [11:0] p2;                          // 968..3031, always fits 12 bits
    assign n_cur = n[s_ch][9:0];
    always_comb begin
        p2 = 12'd0;
        case (s_ch)
            2'd0:    pattern = n_cur[7] ? 12'd3500 : 12'd500;
            2'd1:    pattern = n_cur[9] ? 12'd4088 - {n_cur[8:0], 3'b000} : {n_cur[8:0], 3'b000};
            default: begin
                p2      = (n_cur[8] ? 12'd3000 : 12'd1000) + {6'd0, lfsr[5:0]} - 12'd32;
                pattern = p2;
            end
        endcase
    end

    // ---- handshakes -----------------------------------------------------------
    assign s_ready     = (state == IDLE) && !rst;
    assign iir_s_valid = (state == IIR_S);
    assign iir_m_ready = (state == IIR_W);
    assign fir_s_valid = (state == FIR_S);
    assign fir_m_ready = (state == FIR_W);
    assign rms_s_valid = (state == RMS_S);
    assign rms_m_ready = (state == RMS_W);
    assign der_s_valid = (state == DER_S);
    assign der_m_ready = (state == DER_W);
    assign cd_s_valid  = (state == CD_S);
    assign cd_m_ready  = (state == CD_W);
    assign r_valid     = (state == REC);

    assign iir_s_data = raw_q;   assign iir_s_ch = ch_q;
    assign fir_s_data = raw_q;   assign fir_s_ch = ch_q;
    assign rms_s_data = f_q;     assign rms_s_ch = ch_q;
    assign der_s_data = y_q;     assign der_s_ch = ch_q;
    assign cd_s_ch       = ch_q;
    assign cd_s_pressure = y_q;
    assign cd_s_dpdt     = d_q;

    assign r_ch    = ch_q;
    assign r_seq   = n[ch_q][7:0];
    assign r_raw   = raw_q;
    assign r_iir   = y_q;
    assign r_fir   = f_q;
    assign r_rms   = r_q;
    assign r_dpdt  = d_q;
    assign r_flags = {1'b0, st_chid_err, st_overrun, src_q, ev_q, contact_q};

    always_ff @(posedge clk) begin
        if (rst) begin
            state  <= IDLE;
            err_ch <= 1'b0;
            lfsr   <= 16'hACE1;
            for (int c = 0; c < N_CH; c++) n[c] <= '0;
        end else begin
            case (state)
                IDLE: if (s_valid) begin
                    ch_q  <= s_ch;
                    src_q <= cfg_src;
                    raw_q <= cfg_src ? pattern : s_data;
                    if (cfg_src && s_ch == 2'd2)            // x^16 + x^14 + x^13 + x^11 + 1
                        lfsr <= {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};
                    state <= IIR_S;
                end
                IIR_S: if (iir_s_ready) state <= IIR_W;
                IIR_W: if (iir_m_valid) begin
                    y_q <= iir_m_data;
                    if (iir_m_ch != ch_q) err_ch <= 1'b1;
                    state <= FIR_S;
                end
                FIR_S: if (fir_s_ready) state <= FIR_W;
                FIR_W: if (fir_m_valid) begin
                    f_q <= fir_m_data;
                    if (fir_m_ch != ch_q) err_ch <= 1'b1;
                    state <= RMS_S;
                end
                RMS_S: if (rms_s_ready) state <= RMS_W;
                RMS_W: if (rms_m_valid) begin
                    r_q <= rms_m_data;
                    if (rms_m_ch != ch_q) err_ch <= 1'b1;
                    state <= DER_S;
                end
                DER_S: if (der_s_ready) state <= DER_W;
                DER_W: if (der_m_valid) begin
                    d_q <= der_m_data;
                    if (der_m_ch != ch_q) err_ch <= 1'b1;
                    state <= CD_S;
                end
                CD_S: if (cd_s_ready) state <= CD_W;
                CD_W: if (cd_m_valid) begin
                    ev_q      <= cd_m_event;
                    contact_q <= cd_m_contact;
                    if (cd_m_ch != ch_q) err_ch <= 1'b1;
                    state <= REC;
                end
                REC: if (r_ready) begin
                    n[ch_q] <= n[ch_q] + 16'd1;
                    state   <= IDLE;
                end
                default: state <= IDLE;
            endcase
        end
    end

endmodule

`default_nettype wire
