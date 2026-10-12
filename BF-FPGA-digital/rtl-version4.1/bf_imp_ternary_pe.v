`timescale 1ns / 1ps
// Stage-1 PE for the new ternary codebook { -1, 0, +1 }.
// 8-bit channel tap is added/subtracted; no DSP multiply.
module bf_imp_ternary_pe #(
    parameter P    = 8,
    parameter NB_H = 8,
    parameter ACCW = 32
)(
    input  wire                      clk,
    input  wire                      rst_n,
    input  wire                      clear,
    input  wire                      tap_valid,
    input  wire signed [P*NB_H-1:0]  h_re,
    input  wire signed [P*NB_H-1:0]  h_im,
    input  wire signed [P*2-1:0]     w_re, // 2'b00=0, 2'b01=+1, 2'b11=-1
    input  wire signed [P*2-1:0]     w_im,
    output reg  signed [ACCW-1:0]    acc_re,
    output reg  signed [ACCW-1:0]    acc_im
);
    integer t;
    reg signed [NB_H+1:0] sre;
    reg signed [NB_H+1:0] sim;
    reg signed [NB_H-1:0] hr, hi;
    reg signed [1:0] wr, wi;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            acc_re <= {ACCW{1'b0}};
            acc_im <= {ACCW{1'b0}};
        end else if (clear) begin
            acc_re <= {ACCW{1'b0}};
            acc_im <= {ACCW{1'b0}};
        end else if (tap_valid) begin
            sre = 0;
            sim = 0;
            for (t = 0; t < P; t = t + 1) begin
                hr = h_re[t*NB_H +: NB_H];
                hi = h_im[t*NB_H +: NB_H];
                wr = w_re[t*2 +: 2];
                wi = w_im[t*2 +: 2];
                // (hr+j hi)*(wr+j wi) with wr,wi in {-1,0,1}
                if (wr[1]) begin
                    sre = sre - hr;
                    sim = sim - hi;
                end else if (wr[0]) begin
                    sre = sre + hr;
                    sim = sim + hi;
                end
                if (wi[1]) begin
                    sre = sre + hi;
                    sim = sim - hr;
                end else if (wi[0]) begin
                    sre = sre - hi;
                    sim = sim + hr;
                end
            end
            acc_re <= acc_re + {{(ACCW-NB_H-2){sre[NB_H+1]}}, sre};
            acc_im <= acc_im + {{(ACCW-NB_H-2){sim[NB_H+1]}}, sim};
        end
    end
endmodule
