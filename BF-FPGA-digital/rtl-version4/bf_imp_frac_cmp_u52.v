`timescale 1ns / 1ps
// 26-bit limb comparator for the full-precision (not U16) path. a,b < 2^52.
module bf_imp_frac_cmp_u52 (
    input  wire [51:0] a,
    input  wire [51:0] b,
    input  wire [51:0] c,
    input  wire [51:0] d,
    output wire signed [1:0] cmp
);
    wire [25:0] a0 = a[25:0];
    wire [25:0] a1 = a[51:26];
    wire [25:0] b0 = b[25:0];
    wire [25:0] b1 = b[51:26];
    wire [25:0] c0 = c[25:0];
    wire [25:0] c1 = c[51:26];
    wire [25:0] d0 = d[25:0];
    wire [25:0] d1 = d[51:26];

    wire [51:0] p0l = a0 * d0;
    wire [51:0] p1l = a0 * d1 + a1 * d0;
    wire [51:0] p2l = a1 * d1;
    wire [51:0] p0r = c0 * b0;
    wire [51:0] p1r = c0 * b1 + c1 * b0;
    wire [51:0] p2r = c1 * b1;

    wire [25:0] l0 = p0l[25:0];
    wire [26:0] s1l = p0l[51:26] + p1l[25:0];
    wire [25:0] l1 = s1l[25:0];
    wire [26:0] l2 = p2l[25:0] + p1l[51:26] + s1l[26];

    wire [25:0] r0 = p0r[25:0];
    wire [26:0] s1r = p0r[51:26] + p1r[25:0];
    wire [25:0] r1 = s1r[25:0];
    wire [26:0] r2 = p2r[25:0] + p1r[51:26] + s1r[26];

    assign cmp = (l2 > r2) ? 2'sd1 :
                 (l2 < r2) ? -2'sd1 :
                 (l1 > r1) ? 2'sd1 :
                 (l1 < r1) ? -2'sd1 :
                 (l0 > r0) ? 2'sd1 :
                 (l0 < r0) ? -2'sd1 : 2'sd0;
endmodule
