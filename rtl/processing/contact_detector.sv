// -----------------------------------------------------------------------------
// contact_detector — per-channel hysteresis + debounce contact FSM, dP/dt rise
// Tier 1 · Roadmap step 6 · docs/ip/contact_detector/spec.md §6
//
// One in, one out: every accepted sample produces one output (event mask may be 0).
// m_event = {RISE, OFF, ON}.
// -----------------------------------------------------------------------------
`default_nettype none

module contact_detector #(
    parameter int N_CH = 3,
    parameter int P_W  = 12,
    parameter int D_W  = 13
) (
    input  wire                   clk,
    input  wire                   rst,

    input  wire [P_W-1:0]         cfg_on_th,
    input  wire [P_W-1:0]         cfg_off_th,
    input  wire [P_W-1:0]         cfg_rise_th,
    input  wire [3:0]             cfg_debounce,

    input  wire                   s_valid,
    output logic                  s_ready,
    input  wire [1:0]             s_ch,
    input  wire [P_W-1:0]         s_pressure,   // UQ12.0
    input  wire signed [D_W-1:0]  s_dpdt,       // Q13.0

    output logic                  m_valid,
    input  wire                   m_ready,
    output logic [1:0]            m_ch,
    output logic [2:0]            m_event,      // {RISE, OFF, ON}
    output logic                  m_contact,
    output logic [N_CH-1:0]       contact_state
);

    logic [N_CH-1:0] pressed;
    logic [3:0]      cnt   [N_CH];
    logic [N_CH-1:0] armed;

    assign contact_state = pressed;
    assign s_ready       = !m_valid && !rst;

    // ---- next-state logic for the addressed channel -------------------------
    logic [3:0] deb;
    assign deb = (cfg_debounce == 4'd0) ? 4'd1 : cfg_debounce;

    logic                  cur_pressed, cond, switch_st;
    logic [3:0]            cnt_inc, cnt_next;
    logic signed [D_W-1:0] rise_th_s, rise_half_s;
    logic                  rise, rearm;

    assign cur_pressed = pressed[s_ch];
    assign cond        = cur_pressed ? (s_pressure <= cfg_off_th) : (s_pressure >= cfg_on_th);
    assign cnt_inc     = cond ? cnt[s_ch] + 4'd1 : 4'd0;
    assign switch_st   = (cnt_inc >= deb);
    assign cnt_next    = switch_st ? 4'd0 : cnt_inc;

    assign rise_th_s   = $signed({{(D_W-P_W){1'b0}}, cfg_rise_th});
    assign rise_half_s = $signed({{(D_W-P_W+1){1'b0}}, cfg_rise_th[P_W-1:1]});
    assign rise        = armed[s_ch] && (s_dpdt >= rise_th_s);
    assign rearm       = !rise && (s_dpdt < rise_half_s);

    always_ff @(posedge clk) begin
        if (rst) begin
            m_valid <= 1'b0;
            pressed <= '0;
            armed   <= '1;
            for (int c = 0; c < N_CH; c++) cnt[c] <= '0;
        end else if (s_valid && s_ready) begin
            cnt[s_ch] <= cnt_next;
            if (switch_st) pressed[s_ch] <= !cur_pressed;
            if (rise)       armed[s_ch] <= 1'b0;
            else if (rearm) armed[s_ch] <= 1'b1;
            m_event   <= {rise, switch_st && cur_pressed, switch_st && !cur_pressed};
            m_contact <= switch_st ? !cur_pressed : cur_pressed;
            m_ch      <= s_ch;
            m_valid   <= 1'b1;
        end else if (m_ready) begin
            m_valid <= 1'b0;
        end
    end

endmodule

`default_nettype wire
