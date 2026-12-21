// -----------------------------------------------------------------------------
// spi_master — 16-bit SPI mode 3 (CPOL = CPHA = 1) for the MAX11125
// Tier 2 · Roadmap step 7 · docs/ip/spi_master/spec.md
//
// H = CLK_DIV/2 clocks per half SCLK period.
//   LEAD : csn low, sclk high, H clocks
//   SHIFT: 32 half periods. Falling edge: next MOSI bit. While sclk is high,
//          sample (synchronised) MISO on the last clock before the next fall.
//   TRAIL: csn high, sclk high, 2H clocks → DONE (one-cycle done pulse)
// -----------------------------------------------------------------------------
`default_nettype none

module spi_master #(
    parameter int CLK_DIV = 8,        // even, 6..156
    parameter int WIDTH   = 16
) (
    input  wire              clk,
    input  wire              rst,

    input  wire              start,
    input  wire [WIDTH-1:0]  tx_data,
    output logic [WIDTH-1:0] rx_data,
    output logic             busy,
    output logic             done,

    output logic             sclk,
    output logic             mosi,
    input  wire              miso,    // already synchronised in top (2 FF)
    output logic             csn
);

    localparam int H   = CLK_DIV / 2;
    localparam int HW  = $clog2(2 * H);
    localparam int EW  = $clog2(2 * WIDTH + 1);

    typedef enum logic [2:0] {IDLE, LEAD, SHIFT, TRAIL, DONE} state_t;
    state_t state;

    logic [HW-1:0]    hcnt;
    logic [EW-1:0]    edges;          // half periods completed in SHIFT
    logic [WIDTH-1:0] tx_sr, rx_sr;

    logic half_end;
    assign half_end = (hcnt == HW'(H - 1));

    assign busy = (state != IDLE);
    assign mosi = tx_sr[WIDTH-1];

    always_ff @(posedge clk) begin
        if (rst) begin
            state <= IDLE;
            csn   <= 1'b1;
            sclk  <= 1'b1;
            done  <= 1'b0;
            hcnt  <= '0;
            edges <= '0;
            tx_sr <= '0;
        end else begin
            done <= 1'b0;
            case (state)
                IDLE: if (start) begin
                    tx_sr <= tx_data;
                    csn   <= 1'b0;
                    hcnt  <= '0;
                    state <= LEAD;
                end
                LEAD: begin
                    hcnt <= hcnt + 1'b1;
                    if (half_end) begin
                        hcnt  <= '0;
                        edges <= '0;
                        sclk  <= 1'b0;               // first falling edge; MOSI already holds b15
                        state <= SHIFT;
                    end
                end
                SHIFT: begin
                    hcnt <= hcnt + 1'b1;
                    // sample MISO on the last clock of a high half period
                    if (sclk && half_end) rx_sr <= {rx_sr[WIDTH-2:0], miso};
                    if (half_end) begin
                        hcnt  <= '0;
                        edges <= edges + 1'b1;
                        if (edges == EW'(2 * WIDTH - 1)) begin
                            csn   <= 1'b1;           // after the 16th high half period
                            state <= TRAIL;
                        end else begin
                            sclk <= !sclk;
                            if (sclk) tx_sr <= {tx_sr[WIDTH-2:0], 1'b0};   // falling edge: next bit
                        end
                    end
                end
                TRAIL: begin
                    hcnt <= hcnt + 1'b1;
                    if (hcnt == HW'(2 * H - 1)) begin
                        state <= DONE;
                    end
                end
                DONE: begin
                    rx_data <= rx_sr;
                    done    <= 1'b1;
                    state   <= IDLE;
                end
                default: state <= IDLE;
            endcase
        end
    end

endmodule

`default_nettype wire
