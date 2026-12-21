// Test wrapper: dsp_sequencer + the five real DSP IPs, wired exactly as in top_ulx3s.
`default_nettype none
module seq_tb #(parameter FIR_COEF = "fir_coef.hex") (
    input  wire        clk, rst,
    input  wire        s_valid,
    output logic       s_ready,
    input  wire [1:0]  s_ch,
    input  wire [11:0] s_data,
    input  wire        cfg_src, st_overrun, st_chid_err,
    input  wire [11:0] cfg_on_th, cfg_off_th, cfg_rise_th,
    input  wire [3:0]  cfg_debounce,
    output logic       r_valid,
    input  wire        r_ready,
    output logic [1:0] r_ch,
    output logic [7:0] r_seq, r_flags,
    output logic [11:0] r_raw, r_iir, r_fir, r_rms,
    output logic signed [12:0] r_dpdt,
    output logic       err_ch
);
    logic iir_sv, iir_sr, iir_mv, iir_mr; logic [11:0] iir_sd, iir_md; logic [1:0] iir_sc, iir_mc;
    logic fir_sv, fir_sr, fir_mv, fir_mr; logic [11:0] fir_sd, fir_md; logic [1:0] fir_sc, fir_mc;
    logic rms_sv, rms_sr, rms_mv, rms_mr; logic [11:0] rms_sd, rms_md; logic [1:0] rms_sc, rms_mc;
    logic der_sv, der_sr, der_mv, der_mr; logic [11:0] der_sd; logic [1:0] der_sc, der_mc;
    logic signed [12:0] der_md, cd_d;
    logic cd_sv, cd_sr, cd_mv, cd_mr, cd_contact; logic [1:0] cd_sc, cd_mc; logic [11:0] cd_p;
    logic [2:0] cd_ev, contact_state;

    biquad_iir u_iir (.clk, .rst, .s_valid(iir_sv), .s_ready(iir_sr), .s_data(iir_sd), .s_ch(iir_sc),
        .m_valid(iir_mv), .m_ready(iir_mr), .m_data(iir_md), .m_ch(iir_mc));
    fir_filter #(.COEF_FILE(FIR_COEF)) u_fir (.clk, .rst, .s_valid(fir_sv), .s_ready(fir_sr), .s_data(fir_sd),
        .s_ch(fir_sc), .m_valid(fir_mv), .m_ready(fir_mr), .m_data(fir_md), .m_ch(fir_mc));
    rms_engine u_rms (.clk, .rst, .s_valid(rms_sv), .s_ready(rms_sr), .s_data(rms_sd), .s_ch(rms_sc),
        .m_valid(rms_mv), .m_ready(rms_mr), .m_data(rms_md), .m_ch(rms_mc));
    derivative u_der (.clk, .rst, .s_valid(der_sv), .s_ready(der_sr), .s_data(der_sd), .s_ch(der_sc),
        .m_valid(der_mv), .m_ready(der_mr), .m_data(der_md), .m_ch(der_mc));
    contact_detector u_cd (.clk, .rst, .cfg_on_th, .cfg_off_th, .cfg_rise_th, .cfg_debounce,
        .s_valid(cd_sv), .s_ready(cd_sr), .s_ch(cd_sc), .s_pressure(cd_p), .s_dpdt(cd_d),
        .m_valid(cd_mv), .m_ready(cd_mr), .m_ch(cd_mc), .m_event(cd_ev), .m_contact(cd_contact),
        .contact_state(contact_state));

    dsp_sequencer dut (.clk, .rst, .s_valid, .s_ready, .s_ch, .s_data, .cfg_src, .st_overrun, .st_chid_err,
        .iir_s_valid(iir_sv), .iir_s_ready(iir_sr), .iir_s_data(iir_sd), .iir_s_ch(iir_sc),
        .iir_m_valid(iir_mv), .iir_m_ready(iir_mr), .iir_m_data(iir_md), .iir_m_ch(iir_mc),
        .fir_s_valid(fir_sv), .fir_s_ready(fir_sr), .fir_s_data(fir_sd), .fir_s_ch(fir_sc),
        .fir_m_valid(fir_mv), .fir_m_ready(fir_mr), .fir_m_data(fir_md), .fir_m_ch(fir_mc),
        .rms_s_valid(rms_sv), .rms_s_ready(rms_sr), .rms_s_data(rms_sd), .rms_s_ch(rms_sc),
        .rms_m_valid(rms_mv), .rms_m_ready(rms_mr), .rms_m_data(rms_md), .rms_m_ch(rms_mc),
        .der_s_valid(der_sv), .der_s_ready(der_sr), .der_s_data(der_sd), .der_s_ch(der_sc),
        .der_m_valid(der_mv), .der_m_ready(der_mr), .der_m_data(der_md), .der_m_ch(der_mc),
        .cd_s_valid(cd_sv), .cd_s_ready(cd_sr), .cd_s_ch(cd_sc), .cd_s_pressure(cd_p), .cd_s_dpdt(cd_d),
        .cd_m_valid(cd_mv), .cd_m_ready(cd_mr), .cd_m_ch(cd_mc), .cd_m_event(cd_ev), .cd_m_contact(cd_contact),
        .r_valid, .r_ready, .r_ch, .r_seq, .r_raw, .r_iir, .r_fir, .r_rms, .r_dpdt, .r_flags, .err_ch);

    /* verilator lint_off UNUSEDSIGNAL */
    wire unused = &{1'b0, contact_state};
    /* verilator lint_on UNUSEDSIGNAL */
endmodule
`default_nettype wire
