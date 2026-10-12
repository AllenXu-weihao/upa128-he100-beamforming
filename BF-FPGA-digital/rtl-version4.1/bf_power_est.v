`timescale 1ns / 1ps
`include "bf_params.vh"
module bf_power_est #(
    parameter ACCW = `BF_ACCW,
    parameter PW   = `BF_PW
)(
    input  wire                    clk,
    input  wire                    rst_n,
    input  wire                    in_valid,
    input  wire signed [ACCW-1:0]  acc_re,
    input  wire signed [ACCW-1:0]  acc_im,
    output reg                     out_valid,
    output reg  [PW-1:0]           power
);
    (* use_dsp = "yes" *) reg [2*ACCW-1:0] sq_r, sq_i;
    reg v1;
    wire [2*ACCW-1:0] sum_sq = sq_r + sq_i;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sq_r <= 0; sq_i <= 0; v1 <= 1'b0;
            power <= 0; out_valid <= 1'b0;
        end else begin
            if (in_valid) begin
                sq_r <= acc_re * acc_re;
                sq_i <= acc_im * acc_im;
            end
            v1 <= in_valid;
            if (v1) power <= sum_sq[PW-1:0];
            out_valid <= v1;
        end
    end
endmodule
