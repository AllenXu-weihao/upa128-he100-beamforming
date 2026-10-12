`timescale 1ns / 1ps
`include "bf_imp_params.vh"
// 16 users x Top-8 slots, filled during Stage-1 |acc|^2 unload.
// Working set is 16*8*(16+7) ~= 3k FF. Do not bank the 16x128 matrix.
module bf_imp_top8_pack (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         clear,
    input  wire         in_valid,
    input  wire [3:0]   in_user,
    input  wire [6:0]   in_col,
    input  wire [15:0]  in_p,
    output wire [16*8*16-1:0] p_all,
    output wire [16*8*7-1:0]  col_all
);
    reg [15:0] slot_p [0:15][0:7];
    reg [6:0]  slot_c [0:15][0:7];
    integer u, s;
    wire [7:0] ge;
    genvar g;
    generate
        for (g = 0; g < 8; g = g + 1) begin : G_GE
            assign ge[g] = (in_p > slot_p[in_user][g]) ||
                           ((in_p == slot_p[in_user][g]) && (in_col < slot_c[in_user][g]));
        end
    endgenerate
    wire [3:0] at = ge[0] ? 4'd0 : ge[1] ? 4'd1 : ge[2] ? 4'd2 : ge[3] ? 4'd3 :
                    ge[4] ? 4'd4 : ge[5] ? 4'd5 : ge[6] ? 4'd6 : ge[7] ? 4'd7 : 4'd8;

    reg [15:0] nxt_p [0:7];
    reg [6:0]  nxt_c [0:7];
    always @(*) begin
        for (s = 0; s < 8; s = s + 1) begin
            nxt_p[s] = slot_p[in_user][s];
            nxt_c[s] = slot_c[in_user][s];
        end
        if (at < 4'd8) begin
            for (s = 7; s >= 1; s = s - 1)
                if (s > at) begin
                    nxt_p[s] = slot_p[in_user][s-1];
                    nxt_c[s] = slot_c[in_user][s-1];
                end
            nxt_p[at] = in_p;
            nxt_c[at] = in_col;
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            for (u = 0; u < 16; u = u + 1)
                for (s = 0; s < 8; s = s + 1) begin
                    slot_p[u][s] <= 16'd0;
                    slot_c[u][s] <= 7'd0;
                end
        end else if (clear) begin
            for (u = 0; u < 16; u = u + 1)
                for (s = 0; s < 8; s = s + 1) begin
                    slot_p[u][s] <= 16'd0;
                    slot_c[u][s] <= 7'd0;
                end
        end else if (in_valid && at < 4'd8) begin
            for (s = 0; s < 8; s = s + 1) begin
                slot_p[in_user][s] <= nxt_p[s];
                slot_c[in_user][s] <= nxt_c[s];
            end
        end
    end

    genvar uu, ss;
    generate
        for (uu = 0; uu < 16; uu = uu + 1) begin : G_U
            for (ss = 0; ss < 8; ss = ss + 1) begin : G_S
                assign p_all[(uu*8+ss)*16 +: 16] = slot_p[uu][ss];
                assign col_all[(uu*8+ss)*7 +: 7] = slot_c[uu][ss];
            end
        end
    endgenerate
endmodule
