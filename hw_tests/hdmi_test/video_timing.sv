// -----------------------------------------------------------------------------
// video_timing — raster counters + sync/DE generation.
//   MODE 800: 800x480, CVT timing (cvt 800 480 60), 30 MHz pixel -> 60.5 Hz
//             H 800/24/72/96 = 992, V 480/3/10/7 = 500, hsync -, vsync +
//   MODE 640: 640x480@60 (VESA, 25 MHz instead of 25.175) -> 59.5 Hz
//             H 640/16/96/48 = 800, V 480/10/2/33 = 525, hsync -, vsync -
// All outputs registered; x/y are valid in the same cycle as de.
// -----------------------------------------------------------------------------
`default_nettype none

module video_timing #(
    parameter int MODE = 800
) (
    input  wire        clk,
    input  wire        rst,
    output logic [10:0] x,
    output logic [9:0]  y,
    output logic        de,
    output logic        hsync,   // already at panel polarity
    output logic        vsync,   // already at panel polarity
    output logic        frame_start
);
    localparam int HA  = (MODE == 800) ? 800 : 640;
    localparam int HFP = (MODE == 800) ? 24  : 16;
    localparam int HS  = (MODE == 800) ? 72  : 96;
    localparam int HBP = (MODE == 800) ? 96  : 48;
    localparam int VA  = 480;
    localparam int VFP = (MODE == 800) ? 3   : 10;
    localparam int VS  = (MODE == 800) ? 10  : 2;
    localparam int VBP = (MODE == 800) ? 7   : 33;
    localparam bit HPOL = 1'b0;                       // active-low hsync in both modes
    localparam bit VPOL = (MODE == 800) ? 1'b1 : 1'b0;

    localparam int HT = HA + HFP + HS + HBP;
    localparam int VT = VA + VFP + VS + VBP;

    logic [10:0] hc;
    logic [9:0]  vc;

    always_ff @(posedge clk) begin
        if (rst) begin
            hc <= '0;
            vc <= '0;
        end else if (hc == 11'(HT - 1)) begin
            hc <= '0;
            vc <= (vc == 10'(VT - 1)) ? '0 : vc + 1'b1;
        end else begin
            hc <= hc + 1'b1;
        end
    end

    always_ff @(posedge clk) begin
        x           <= hc;
        y           <= vc;
        de          <= (hc < 11'(HA)) && (vc < 10'(VA));
        hsync       <= ((hc >= 11'(HA + HFP)) && (hc < 11'(HA + HFP + HS))) ? HPOL : ~HPOL;
        vsync       <= ((vc >= 10'(VA + VFP)) && (vc < 10'(VA + VFP + VS))) ? VPOL : ~VPOL;
        frame_start <= (hc == '0) && (vc == '0);
    end
endmodule

`default_nettype wire
