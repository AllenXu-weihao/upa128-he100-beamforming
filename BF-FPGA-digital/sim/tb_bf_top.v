`timescale 1ns / 1ps
`include "bf_params.vh"
// Full chip: preload H/F, start, check S2 vs v2 gold, stream x, check y.
module tb_bf_top;
    localparam B = `BF_B, NT = `BF_NT, NC = `BF_NC, K = `BF_K, NSAMP = 8;
    reg clk = 0, rst_n = 0, start = 0;
    always #5 clk = ~clk;
    reg h_we = 0, f_we = 0, x_valid = 0;
    reg [10:0] h_waddr = 0;
    reg [13:0] f_waddr = 0;
    reg signed [7:0] h_wdata_re = 0, h_wdata_im = 0;
    reg signed [3:0] f_wdata_re = 0, f_wdata_im = 0;
    reg [31:0] alpha2q = 32'd41943;
    reg [31:0] noise_q = 32'd2848;
    reg signed [7:0] x_re = 0, x_im = 0;
    wire [K*4-1:0] users_flat;
    wire [K*7-1:0] codes_flat;
    wire signed [NT*16-1:0] y_re, y_im;
    wire y_valid, busy, done;

    bf_top dut (
        .clk(clk), .rst_n(rst_n), .start(start),
        .h_we(h_we), .h_waddr(h_waddr), .h_wdata_re(h_wdata_re), .h_wdata_im(h_wdata_im),
        .f_we(f_we), .f_waddr(f_waddr), .f_wdata_re(f_wdata_re), .f_wdata_im(f_wdata_im),
        .alpha2q(alpha2q), .noise_q(noise_q),
        .x_valid(x_valid), .x_re(x_re), .x_im(x_im),
        .users_flat(users_flat), .codes_flat(codes_flat),
        .y_re(y_re), .y_im(y_im), .y_valid(y_valid),
        .busy(busy), .done(done)
    );

    reg signed [7:0] hre [0:B*NT-1];
    reg signed [7:0] him [0:B*NT-1];
    reg signed [3:0] fre [0:NT*NC-1];
    reg signed [3:0] fim [0:NT*NC-1];
    reg signed [7:0] xr [0:NSAMP*K-1];
    reg signed [7:0] xi [0:NSAMP*K-1];
    `include "tb2_expected_v2.vh"

    integer errs, wc, u, c, n, k, s, g_re, g_im, d_re, d_im, cyc;
    realtime t0;
    always @(posedge clk) begin
        if (done) wc <= 0;
        else wc <= wc + 1;
        if (wc == 5000000) begin
`ifndef BF_FUNCSIM
            $display("BFTOP TIMEOUT dbg=%0d", dut.u_s2.dbg_state);
`else
            $display("BFTOP TIMEOUT (funcsim, no dbg_state)");
`endif
            $finish;
        end
    end

    initial begin
        errs = 0; wc = 0;
        $readmemh("sim/vectors/h_real.mem", hre);
        $readmemh("sim/vectors/h_imag.mem", him);
        $readmemh("sim/vectors/codebook_real.mem", fre);
        $readmemh("sim/vectors/codebook_imag.mem", fim);
        $readmemh("sim/vectors/x_re.mem", xr);
        $readmemh("sim/vectors/x_im.mem", xi);
        repeat (4) @(posedge clk); rst_n <= 1;
        repeat (2) @(posedge clk);
        for (u = 0; u < B; u = u + 1)
            for (n = 0; n < NT; n = n + 1) begin
                @(posedge clk);
                h_we <= 1; h_waddr <= u*NT + n;
                h_wdata_re <= hre[u*NT+n]; h_wdata_im <= him[u*NT+n];
            end
        @(posedge clk); h_we <= 0;
        for (n = 0; n < NT; n = n + 1)
            for (c = 0; c < NC; c = c + 1) begin
                @(posedge clk);
                f_we <= 1; f_waddr <= n*NC + c;
                f_wdata_re <= fre[n*NC+c]; f_wdata_im <= fim[n*NC+c];
            end
        @(posedge clk); f_we <= 0;
        @(posedge clk); start <= 1; t0 = $realtime;
        @(posedge clk); start <= 0;
        wait (done);
        cyc = ($realtime - t0) / 10;
        @(posedge clk);
        $display("BFTOP cycles=%0d (%.2f us @100MHz)", cyc, cyc/100.0);
`ifdef SKIP_V2_GOLD
        $display("V41_CYCLES_FULL %0d", cyc);
`endif
        $display("BFTOP users %0d %0d %0d %0d %0d %0d %0d %0d",
            users_flat[3:0], users_flat[7:4], users_flat[11:8], users_flat[15:12],
            users_flat[19:16], users_flat[23:20], users_flat[27:24], users_flat[31:28]);
        $display("BFTOP codes %0d %0d %0d %0d %0d %0d %0d %0d",
            codes_flat[6:0], codes_flat[13:7], codes_flat[20:14], codes_flat[27:21],
            codes_flat[34:28], codes_flat[41:35], codes_flat[48:42], codes_flat[55:49]);
`ifndef SKIP_V2_GOLD
        if (users_flat[3:0]   !== (EXP2_U0-4'd1) || users_flat[7:4]   !== (EXP2_U1-4'd1) ||
            users_flat[11:8]  !== (EXP2_U2-4'd1) || users_flat[15:12] !== (EXP2_U3-4'd1) ||
            users_flat[19:16] !== (EXP2_U4-4'd1) || users_flat[23:20] !== (EXP2_U5-4'd1) ||
            users_flat[27:24] !== (EXP2_U6-4'd1) || users_flat[31:28] !== (EXP2_U7-4'd1))
            errs = errs + 1;
        if (codes_flat[6:0]   !== (EXP2_C0-7'd1) || codes_flat[13:7]  !== (EXP2_C1-7'd1) ||
            codes_flat[20:14] !== (EXP2_C2-7'd1) || codes_flat[27:21] !== (EXP2_C3-7'd1) ||
            codes_flat[34:28] !== (EXP2_C4-7'd1) || codes_flat[41:35] !== (EXP2_C5-7'd1) ||
            codes_flat[48:42] !== (EXP2_C6-7'd1) || codes_flat[55:49] !== (EXP2_C7-7'd1))
            errs = errs + 1;
`endif
        for (s = 0; s < NSAMP; s = s + 1) begin
            for (k = 0; k < K; k = k + 1) begin
                @(posedge clk);
                x_valid <= 1; x_re <= xr[s*K+k]; x_im <= xi[s*K+k];
            end
            @(posedge clk); x_valid <= 0;
            wait (y_valid);
            @(posedge clk);
            for (n = 0; n < NT; n = n + 1) begin
                g_re = 0; g_im = 0;
                for (k = 0; k < K; k = k + 1) begin
                    g_re = g_re + fre[n*NC + codes_flat[k*7 +: 7]]*xr[s*K+k]
                               - fim[n*NC + codes_flat[k*7 +: 7]]*xi[s*K+k];
                    g_im = g_im + fre[n*NC + codes_flat[k*7 +: 7]]*xi[s*K+k]
                               + fim[n*NC + codes_flat[k*7 +: 7]]*xr[s*K+k];
                end
                d_re = $signed(y_re[n*16 +: 16]);
                d_im = $signed(y_im[n*16 +: 16]);
                if (d_re !== g_re || d_im !== g_im) begin
                    errs = errs + 1;
                    if (errs < 12)
                        $display("BFTOP S3 MISMATCH s=%0d n=%0d", s, n);
                end
            end
        end
        if (errs == 0) $display("BFTOP PASS");
        else $display("BFTOP FAIL errs=%0d", errs);
        #50 $finish;
    end
endmodule
