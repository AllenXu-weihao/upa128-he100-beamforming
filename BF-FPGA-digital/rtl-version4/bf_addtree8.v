`timescale 1ns / 1ps
`include "bf_params.vh"
module bf_addtree8 #(
    parameter W = 16
)(
    input  wire             clk,
    input  wire             rst_n,
    input  wire             vin,
    input  wire signed [W-1:0] d0, d1, d2, d3, d4, d5, d6, d7,
    output reg              vout,
    output reg signed [W+3:0] sum
);
    reg signed [W:0]   s1_0, s1_1, s1_2, s1_3;
    reg signed [W+1:0] s2_0, s2_1;
    reg                v1, v2;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            s1_0 <= 0; s1_1 <= 0; s1_2 <= 0; s1_3 <= 0;
            s2_0 <= 0; s2_1 <= 0;
            sum  <= 0;
            v1 <= 1'b0; v2 <= 1'b0; vout <= 1'b0;
        end else begin
            s1_0 <= d0 + d1;
            s1_1 <= d2 + d3;
            s1_2 <= d4 + d5;
            s1_3 <= d6 + d7;
            v1   <= vin;
            s2_0 <= s1_0 + s1_1;
            s2_1 <= s1_2 + s1_3;
            v2   <= v1;
            sum  <= s2_0 + s2_1;
            vout <= v2;
        end
    end
endmodule
