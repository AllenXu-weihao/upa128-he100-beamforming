`timescale 1ns / 1ps
// Top-8 scan, two cycles. Same math as v4 combo scan8.
// Beat A: denom + bound DSP + first-round 4 compares -> registers.
// Beat B: semi + final compares -> output registers.
// Prefix-kill still uses MATLAB stream_best_fraction order.
module bf_imp_scan8 (
    input  wire            clk,
    input  wire            rst_n,
    input  wire [8*16-1:0] p_pack,
    input  wire [8*20-1:0] cs_pack,
    input  wire [8*7-1:0]  col_pack,
    input  wire [7:0]      avail,
    input  wire [7:0]      elig,
    input  wire [15:0]     noise_q,
    input  wire            have_best,
    input  wire [15:0]     best_n,
    input  wire [15:0]     best_d,
    input  wire [2:0]      row,
    output reg             found,
    output reg  [2:0]      win_idx,
    output reg  [6:0]      win_col,
    output reg  [15:0]     win_n,
    output reg  [19:0]     win_d,
    output reg  [9:0]      win_linear
);
    wire [15:0] p  [0:7];
    wire [19:0] cs [0:7];
    wire [6:0]  col [0:7];
    wire [19:0] den [0:7];
    wire [15:0] den16 [0:7];
    wire signed [1:0] cmp_bound [0:7];
    wire [7:0] stop_here;
    wire [7:0] prefix_kill;
    wire [7:0] valid;
    genvar i;
    generate
        for (i = 0; i < 8; i = i + 1) begin : G_C
            assign p[i]   = p_pack[i*16 +: 16];
            assign cs[i]  = cs_pack[i*20 +: 20];
            assign col[i] = col_pack[i*7 +: 7];
            assign den[i] = (cs[i] + {4'd0, noise_q} > {4'd0, p[i]}) ?
                            (cs[i] + {4'd0, noise_q} - {4'd0, p[i]}) : 20'd1;
            assign den16[i] = (den[i] > 20'hFFFF) ? 16'hFFFF : den[i][15:0];
            bf_imp_frac_cmp u_b (
                .a(p[i]), .b(noise_q), .c(best_n), .d(best_d), .cmp(cmp_bound[i])
            );
            assign stop_here[i] = have_best && (cmp_bound[i] < 0);
        end
    endgenerate
    assign prefix_kill[0] = stop_here[0];
    assign prefix_kill[1] = prefix_kill[0] | stop_here[1];
    assign prefix_kill[2] = prefix_kill[1] | stop_here[2];
    assign prefix_kill[3] = prefix_kill[2] | stop_here[3];
    assign prefix_kill[4] = prefix_kill[3] | stop_here[4];
    assign prefix_kill[5] = prefix_kill[4] | stop_here[5];
    assign prefix_kill[6] = prefix_kill[5] | stop_here[6];
    assign prefix_kill[7] = prefix_kill[6] | stop_here[7];
    generate
        for (i = 0; i < 8; i = i + 1) begin : G_V
            assign valid[i] = avail[i] & elig[i] & ~prefix_kill[i];
        end
    endgenerate

    wire signed [1:0] cmp01, cmp23, cmp45, cmp67;
    bf_imp_frac_cmp u01 (.a(p[0]), .b(den16[0]), .c(p[1]), .d(den16[1]), .cmp(cmp01));
    bf_imp_frac_cmp u23 (.a(p[2]), .b(den16[2]), .c(p[3]), .d(den16[3]), .cmp(cmp23));
    bf_imp_frac_cmp u45 (.a(p[4]), .b(den16[4]), .c(p[5]), .d(den16[5]), .cmp(cmp45));
    bf_imp_frac_cmp u67 (.a(p[6]), .b(den16[6]), .c(p[7]), .d(den16[7]), .cmp(cmp67));

    // Beat A registers: mux/denom/DSP round-1 must not reach the final CE.
    reg [15:0] p_r [0:7];
    reg [19:0] den_r [0:7];
    reg [15:0] den16_r [0:7];
    reg [6:0]  col_r [0:7];
    reg [9:0]  lin_r [0:7];
    reg [7:0]  valid_r;
    reg [2:0]  row_r;
    reg signed [1:0] cmp01_r, cmp23_r, cmp45_r, cmp67_r;
    integer k;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            valid_r <= 8'd0;
            row_r   <= 3'd0;
            cmp01_r <= 2'sd0; cmp23_r <= 2'sd0;
            cmp45_r <= 2'sd0; cmp67_r <= 2'sd0;
            for (k = 0; k < 8; k = k + 1) begin
                p_r[k]     <= 16'd0;
                den_r[k]   <= 20'd1;
                den16_r[k] <= 16'd1;
                col_r[k]   <= 7'd0;
                lin_r[k]   <= 10'd0;
            end
        end else begin
            valid_r <= valid;
            row_r   <= row;
            cmp01_r <= cmp01; cmp23_r <= cmp23;
            cmp45_r <= cmp45; cmp67_r <= cmp67;
            for (k = 0; k < 8; k = k + 1) begin
                p_r[k]     <= p[k];
                den_r[k]   <= den[k];
                den16_r[k] <= den16[k];
                col_r[k]   <= col[k];
                lin_r[k]   <= {col[k], row};
            end
        end
    end

    wire [2:0] i0 = 3'd0, i1 = 3'd1, i2 = 3'd2, i3 = 3'd3;
    wire [2:0] i4 = 3'd4, i5 = 3'd5, i6 = 3'd6, i7 = 3'd7;

    function [2:0] better;
        input [2:0] ia, ib;
        input valid_a, valid_b;
        input signed [1:0] cmp;
        input [9:0] lin_a, lin_b;
        begin
            if (!valid_a && !valid_b) better = ia;
            else if (!valid_a) better = ib;
            else if (!valid_b) better = ia;
            else if (cmp > 0 || (cmp == 0 && lin_a < lin_b)) better = ia;
            else better = ib;
        end
    endfunction

    wire [2:0] w01 = better(i0, i1, valid_r[0], valid_r[1], cmp01_r, lin_r[0], lin_r[1]);
    wire [2:0] w23 = better(i2, i3, valid_r[2], valid_r[3], cmp23_r, lin_r[2], lin_r[3]);
    wire [2:0] w45 = better(i4, i5, valid_r[4], valid_r[5], cmp45_r, lin_r[4], lin_r[5]);
    wire [2:0] w67 = better(i6, i7, valid_r[6], valid_r[7], cmp67_r, lin_r[6], lin_r[7]);

    wire [15:0] p01 = (w01 == i0) ? p_r[0] : p_r[1];
    wire [15:0] p23 = (w23 == i2) ? p_r[2] : p_r[3];
    wire [15:0] p45 = (w45 == i4) ? p_r[4] : p_r[5];
    wire [15:0] p67 = (w67 == i6) ? p_r[6] : p_r[7];
    wire [15:0] d01 = (w01 == i0) ? den16_r[0] : den16_r[1];
    wire [15:0] d23 = (w23 == i2) ? den16_r[2] : den16_r[3];
    wire [15:0] d45 = (w45 == i4) ? den16_r[4] : den16_r[5];
    wire [15:0] d67 = (w67 == i6) ? den16_r[6] : den16_r[7];
    wire [9:0]  l01 = (w01 == i0) ? lin_r[0] : lin_r[1];
    wire [9:0]  l23 = (w23 == i2) ? lin_r[2] : lin_r[3];
    wire [9:0]  l45 = (w45 == i4) ? lin_r[4] : lin_r[5];
    wire [9:0]  l67 = (w67 == i6) ? lin_r[6] : lin_r[7];
    wire        v01 = valid_r[0] | valid_r[1];
    wire        v23 = valid_r[2] | valid_r[3];
    wire        v45 = valid_r[4] | valid_r[5];
    wire        v67 = valid_r[6] | valid_r[7];

    wire signed [1:0] cmp03, cmp47, cmp07;
    bf_imp_frac_cmp u03 (.a(p01), .b(d01), .c(p23), .d(d23), .cmp(cmp03));
    bf_imp_frac_cmp u47 (.a(p45), .b(d45), .c(p67), .d(d67), .cmp(cmp47));
    wire [2:0] w03 = better(w01, w23, v01, v23, cmp03, l01, l23);
    wire [2:0] w47 = better(w45, w67, v45, v67, cmp47, l45, l67);
    wire [15:0] p03 = (w03 == w01) ? p01 : p23;
    wire [15:0] p47 = (w47 == w45) ? p45 : p67;
    wire [15:0] d03 = (w03 == w01) ? d01 : d23;
    wire [15:0] d47 = (w47 == w45) ? d45 : d67;
    wire [9:0]  l03 = (w03 == w01) ? l01 : l23;
    wire [9:0]  l47 = (w47 == w45) ? l45 : l67;
    wire        v03 = v01 | v23;
    wire        v47 = v45 | v67;
    bf_imp_frac_cmp u07 (.a(p03), .b(d03), .c(p47), .d(d47), .cmp(cmp07));

    wire [2:0] win_idx_c = better(w03, w47, v03, v47, cmp07, l03, l47);
    wire       found_c   = |valid_r;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            found      <= 1'b0;
            win_idx    <= 3'd0;
            win_col    <= 7'd0;
            win_n      <= 16'd0;
            win_d      <= 20'd1;
            win_linear <= 10'd0;
        end else begin
            found      <= found_c;
            win_idx    <= win_idx_c;
            win_col    <= col_r[win_idx_c];
            win_n      <= p_r[win_idx_c];
            win_d      <= den_r[win_idx_c];
            win_linear <= {col_r[win_idx_c], row_r};
        end
    end
endmodule
