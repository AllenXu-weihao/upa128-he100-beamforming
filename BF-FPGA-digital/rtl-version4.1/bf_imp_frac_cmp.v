`timescale 1ns / 1ps
// Exact unsigned a/b vs c/d by 16-bit DSP products (U16 power path).
// Wider 26-bit limbs are not required once P and noise share a 16-bit word.
module bf_imp_frac_cmp (
    input  wire [15:0] a,
    input  wire [15:0] b,
    input  wire [15:0] c,
    input  wire [15:0] d,
    output wire signed [1:0] cmp
);
    (* use_dsp = "yes" *) wire [31:0] left  = a * d;
    (* use_dsp = "yes" *) wire [31:0] right = c * b;
    assign cmp = (left > right) ? 2'sd1 : ((left < right) ? -2'sd1 : 2'sd0);
endmodule
