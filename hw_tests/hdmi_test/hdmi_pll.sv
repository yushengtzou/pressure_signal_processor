// -----------------------------------------------------------------------------
// hdmi_pll — EHXPLLL wrapper (Tier 3 vendor primitive). Parameters from ecppll.
//   MODE 800: 25 MHz -> clk_shift 150 MHz, clk_pix 30 MHz (VCO 600)
//   MODE 640: 25 MHz -> clk_shift 125 MHz, clk_pix 25 MHz (VCO 625)
// clk_shift is exactly 5x clk_pix and phase-related (same VCO): the DDR
// serializer sends 2 bits per clk_shift cycle -> 10 bits per pixel.
// -----------------------------------------------------------------------------
`default_nettype none

module hdmi_pll #(
    parameter int MODE = 800
) (
    input  wire clk_25mhz,
    output wire clk_shift,
    output wire clk_pix,
    output wire locked
);
    localparam int OP_DIV = (MODE == 800) ? 4  : 5;
    localparam int OS_DIV = (MODE == 800) ? 20 : 25;
    localparam int FB_DIV = (MODE == 800) ? 6  : 5;

    (* FREQUENCY_PIN_CLKI = "25" *)
    (* ICP_CURRENT = "12" *) (* LPF_RESISTOR = "8" *) (* MFG_ENABLE_FILTEROPAMP = "1" *) (* MFG_GMCREF_SEL = "2" *)
    EHXPLLL #(
        .PLLRST_ENA("DISABLED"), .INTFB_WAKE("DISABLED"), .STDBY_ENABLE("DISABLED"),
        .DPHASE_SOURCE("DISABLED"),
        .OUTDIVIDER_MUXA("DIVA"), .OUTDIVIDER_MUXB("DIVB"),
        .OUTDIVIDER_MUXC("DIVC"), .OUTDIVIDER_MUXD("DIVD"),
        .CLKI_DIV(1),
        .CLKOP_ENABLE("ENABLED"), .CLKOP_DIV(OP_DIV), .CLKOP_CPHASE(2), .CLKOP_FPHASE(0),
        .CLKOS_ENABLE("ENABLED"), .CLKOS_DIV(OS_DIV), .CLKOS_CPHASE(2), .CLKOS_FPHASE(0),
        .FEEDBK_PATH("CLKOP"), .CLKFB_DIV(FB_DIV)
    ) u_pll (
        .RST(1'b0), .STDBY(1'b0),
        .CLKI(clk_25mhz),
        .CLKOP(clk_shift), .CLKOS(clk_pix), .CLKOS2(), .CLKOS3(),
        .CLKFB(clk_shift), .CLKINTFB(),
        .PHASESEL0(1'b0), .PHASESEL1(1'b0), .PHASEDIR(1'b1),
        .PHASESTEP(1'b1), .PHASELOADREG(1'b1),
        .PLLWAKESYNC(1'b0), .ENCLKOP(1'b0),
        .LOCK(locked)
    );
endmodule

`default_nettype wire
