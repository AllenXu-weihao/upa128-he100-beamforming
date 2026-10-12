`timescale 1ns / 1ps
`include "bf_params.vh"
module bf_s3_kernel (
    input  wire                        clk,
    input  wire                        rst_n,
    input  wire                        fs_we,
    input  wire [9:0]                  fs_addr,
    input  wire signed [`BF_NB_W-1:0]  fs_wdata_re,
    input  wire signed [`BF_NB_W-1:0]  fs_wdata_im,
    input  wire                        x_valid,
    input  wire signed [7:0]           x_re,
    input  wire signed [7:0]           x_im,
    output wire signed [`BF_NT*16-1:0] y_re,
    output wire signed [`BF_NT*16-1:0] y_im,
    output wire                        y_valid,
    output wire                        busy
);
    bf_stage3_beamform u_s3 (
        .clk(clk), .rst_n(rst_n),
        .fs_we(fs_we), .fs_addr(fs_addr),
        .fs_wdata_re(fs_wdata_re), .fs_wdata_im(fs_wdata_im),
        .x_valid(x_valid), .x_re(x_re), .x_im(x_im),
        .y_re(y_re), .y_im(y_im), .y_valid(y_valid), .busy(busy)
    );
endmodule
