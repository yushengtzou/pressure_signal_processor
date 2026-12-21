// -----------------------------------------------------------------------------
// derivative — first difference per channel, d[n] = x[n] − x[n−1]
// Tier 1 · Roadmap step 5 · docs/ip/derivative/spec.md, microarch.md
//
// Accept cycle: read prev[ch], subtract, register result, update prev.
// m_valid one cycle later. First sample of a channel after reset outputs 0.
// -----------------------------------------------------------------------------
`default_nettype none

module derivative #(
    parameter int N_CH = 3,
    parameter int IN_W = 12
) (
    input  wire                   clk,
    input  wire                   rst,

    input  wire                   s_valid,
    output logic                  s_ready,
    input  wire [IN_W-1:0]        s_data,     // UQ12.0 (biquad output)
    input  wire [1:0]             s_ch,

    output logic                  m_valid,
    input  wire                   m_ready,
    output logic signed [IN_W:0]  m_data,     // Q13.0, exact
    output logic [1:0]            m_ch
);

    logic [IN_W-1:0] prev   [N_CH];           // datapath, not reset (primed qualifies it)
    logic [N_CH-1:0] primed;

    logic signed [IN_W:0] diff;
    assign diff = $signed({1'b0, s_data}) - $signed({1'b0, prev[s_ch]});

    assign s_ready = !m_valid && !rst;

    always_ff @(posedge clk) begin
        if (rst) begin
            m_valid <= 1'b0;
            primed  <= '0;
        end else if (s_valid && s_ready) begin
            m_data       <= primed[s_ch] ? diff : '0;
            m_ch         <= s_ch;
            prev[s_ch]   <= s_data;
            primed[s_ch] <= 1'b1;
            m_valid      <= 1'b1;
        end else if (m_ready) begin
            m_valid <= 1'b0;
        end
    end

endmodule

`default_nettype wire
