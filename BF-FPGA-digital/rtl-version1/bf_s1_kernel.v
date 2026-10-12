`timescale 1ns / 1ps
`include "bf_params.vh"
module bf_s1_kernel (
    input  wire                         clk,
    input  wire                         rst_n,
    input  wire                         start,
    input  wire                         h_we,
    input  wire [10:0]                  h_waddr,
    input  wire signed [`BF_NB_H-1:0]   h_wdata_re,
    input  wire signed [`BF_NB_H-1:0]   h_wdata_im,
    input  wire                         f_we,
    input  wire [13:0]                  f_waddr,
    input  wire signed [`BF_NB_W-1:0]   f_wdata_re,
    input  wire signed [`BF_NB_W-1:0]   f_wdata_im,
    output wire                         busy,
    output wire                         done,
    output wire                         acc_valid,
    output wire [3:0]                   acc_user,
    output wire [6:0]                   acc_code,
    output wire signed [`BF_ACCW-1:0]   acc_re,
    output wire signed [`BF_ACCW-1:0]   acc_im
);
    bf_hf_core u_mac (
        .clk(clk), .rst_n(rst_n), .start(start),
        .h_we(h_we), .h_waddr(h_waddr), .h_wdata_re(h_wdata_re), .h_wdata_im(h_wdata_im),
        .f_we(f_we), .f_waddr(f_waddr), .f_wdata_re(f_wdata_re), .f_wdata_im(f_wdata_im),
        .busy(busy), .done(done),
        .acc_valid(acc_valid), .acc_user(acc_user), .acc_code(acc_code),
        .acc_re(acc_re), .acc_im(acc_im)
    );
endmodule
