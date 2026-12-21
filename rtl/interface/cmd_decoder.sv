// -----------------------------------------------------------------------------
// cmd_decoder — PC → FPGA 5-byte config commands (docs/protocol.md)
// Tier 2 · docs/ip/cmd_decoder/spec.md
//
// 0x5A | ADDR | DATA_LO | DATA_HI | CHK = 0x5A ^ ADDR ^ LO ^ HI
// -----------------------------------------------------------------------------
`default_nettype none

module cmd_decoder (
    input  wire         clk,
    input  wire         rst,

    input  wire         s_valid,        // from uart_rx, no backpressure
    input  wire  [7:0]  s_data,
    input  wire         s_frame_err,

    output logic        cfg_src,
    output logic [11:0] cfg_on_th,
    output logic [11:0] cfg_off_th,
    output logic [11:0] cfg_rise_th,
    output logic [3:0]  cfg_debounce,
    output logic        pipe_rst_req,   // one-cycle pulse
    output logic [7:0]  cmd_count
);

    localparam logic [7:0] SYNC = 8'h5A;

    typedef enum logic [2:0] {WAIT_SYNC, ADDR, LO, HI, CHK} state_t;
    state_t state;

    logic [7:0] addr_q, lo_q, hi_q;
    logic       chk_ok;
    assign chk_ok = (s_data == (SYNC ^ addr_q ^ lo_q ^ hi_q)) && (addr_q <= 8'h04);

    always_ff @(posedge clk) begin
        if (rst) begin
            state        <= WAIT_SYNC;
            cfg_src      <= 1'b0;
            cfg_on_th    <= 12'd2400;
            cfg_off_th   <= 12'd1600;
            cfg_rise_th  <= 12'd64;
            cfg_debounce <= 4'd3;
            pipe_rst_req <= 1'b0;
            cmd_count    <= '0;
        end else begin
            pipe_rst_req <= 1'b0;
            if (s_frame_err) begin
                state <= WAIT_SYNC;
            end else if (s_valid) begin
                case (state)
                    WAIT_SYNC: if (s_data == SYNC) state <= ADDR;
                    ADDR: begin addr_q <= s_data; state <= LO; end
                    LO:   begin lo_q   <= s_data; state <= HI; end
                    HI:   begin hi_q   <= s_data; state <= CHK; end
                    CHK: begin
                        state <= WAIT_SYNC;
                        if (chk_ok) begin
                            cmd_count <= cmd_count + 1'b1;
                            case (addr_q[2:0])
                                3'd0: begin
                                    cfg_src      <= lo_q[0];
                                    pipe_rst_req <= lo_q[1];
                                end
                                3'd1: cfg_on_th    <= {hi_q[3:0], lo_q};
                                3'd2: cfg_off_th   <= {hi_q[3:0], lo_q};
                                3'd3: cfg_rise_th  <= {hi_q[3:0], lo_q};
                                3'd4: cfg_debounce <= lo_q[3:0];
                                default: ;
                            endcase
                        end
                    end
                    default: state <= WAIT_SYNC;
                endcase
            end
        end
    end

endmodule

`default_nettype wire
