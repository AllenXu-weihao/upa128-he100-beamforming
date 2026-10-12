`timescale 1ns / 1ps
`include "bf_params.vh"
module bf_cmac_pe #(
    parameter NB_H = `BF_NB_H,
    parameter NB_W = `BF_NB_W,
    parameter P    = `BF_P,
    parameter ACCW = `BF_ACCW
)(
    input  wire                      clk,
    input  wire                      rst_n,
    input  wire                      clear,
    input  wire                      tap_valid,
    input  wire signed [P*NB_H-1:0]  h_re,
    input  wire signed [P*NB_H-1:0]  h_im,
    input  wire signed [P*NB_W-1:0]  f_re,
    input  wire signed [P*NB_W-1:0]  f_im,
    output reg  signed [ACCW-1:0]    acc_re,
    output reg  signed [ACCW-1:0]    acc_im,
    output wire                      acc_valid
);
    localparam NW = NB_H + NB_W;
    localparam TW = NW + 4;
    (* use_dsp = "yes" *) reg signed [NW-1:0] prr [0:P-1];
    (* use_dsp = "yes" *) reg signed [NW-1:0] pii [0:P-1];
    (* use_dsp = "yes" *) reg signed [NW-1:0] pri [0:P-1];
    (* use_dsp = "yes" *) reg signed [NW-1:0] pir [0:P-1];
    reg mul_v;
    genvar t;
    generate
        for (t = 0; t < P; t = t + 1) begin : G_MUL
            wire signed [NB_H-1:0] hr = h_re[t*NB_H +: NB_H];
            wire signed [NB_H-1:0] hi = h_im[t*NB_H +: NB_H];
            wire signed [NB_W-1:0] fr = f_re[t*NB_W +: NB_W];
            wire signed [NB_W-1:0] fi = f_im[t*NB_W +: NB_W];
            always @(posedge clk or negedge rst_n) begin
                if (!rst_n) begin
                    prr[t] <= 0; pii[t] <= 0; pri[t] <= 0; pir[t] <= 0;
                end else if (tap_valid) begin
                    prr[t] <= hr * fr;
                    pii[t] <= hi * fi;
                    pri[t] <= hr * fi;
                    pir[t] <= hi * fr;
                end
            end
        end
    endgenerate
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) mul_v <= 1'b0;
        else        mul_v <= tap_valid;
    end
    wire signed [NW-1:0] re0 = prr[0] - pii[0];
    wire signed [NW-1:0] re1 = prr[1] - pii[1];
    wire signed [NW-1:0] re2 = prr[2] - pii[2];
    wire signed [NW-1:0] re3 = prr[3] - pii[3];
    wire signed [NW-1:0] re4 = prr[4] - pii[4];
    wire signed [NW-1:0] re5 = prr[5] - pii[5];
    wire signed [NW-1:0] re6 = prr[6] - pii[6];
    wire signed [NW-1:0] re7 = prr[7] - pii[7];
    wire signed [NW-1:0] im0 = pri[0] + pir[0];
    wire signed [NW-1:0] im1 = pri[1] + pir[1];
    wire signed [NW-1:0] im2 = pri[2] + pir[2];
    wire signed [NW-1:0] im3 = pri[3] + pir[3];
    wire signed [NW-1:0] im4 = pri[4] + pir[4];
    wire signed [NW-1:0] im5 = pri[5] + pir[5];
    wire signed [NW-1:0] im6 = pri[6] + pir[6];
    wire signed [NW-1:0] im7 = pri[7] + pir[7];
    wire tr_v, ti_v;
    wire signed [TW-1:0] tr, ti;
    bf_addtree8 #(.W(NW)) u_re (
        .clk(clk), .rst_n(rst_n), .vin(mul_v),
        .d0(re0), .d1(re1), .d2(re2), .d3(re3),
        .d4(re4), .d5(re5), .d6(re6), .d7(re7),
        .vout(tr_v), .sum(tr)
    );
    bf_addtree8 #(.W(NW)) u_im (
        .clk(clk), .rst_n(rst_n), .vin(mul_v),
        .d0(im0), .d1(im1), .d2(im2), .d3(im3),
        .d4(im4), .d5(im5), .d6(im6), .d7(im7),
        .vout(ti_v), .sum(ti)
    );
    assign acc_valid = tr_v;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin acc_re <= 0; acc_im <= 0;
        end else if (clear) begin acc_re <= 0; acc_im <= 0;
        end else if (tr_v) begin
            acc_re <= acc_re + {{(ACCW-TW){tr[TW-1]}}, tr};
            acc_im <= acc_im + {{(ACCW-TW){ti[TW-1]}}, ti};
        end
    end
endmodule
