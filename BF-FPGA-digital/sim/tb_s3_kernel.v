`timescale 1ns / 1ps
`include "bf_params.vh"
// S3: load Fs from codebook columns of v2 expected codes, stream x, check y.
module tb_s3_kernel;
    localparam NT = `BF_NT, NC = `BF_NC, K = `BF_K, NSAMP = 8;
    `include "tb2_expected_v2.vh"
    reg clk = 0, rst_n = 0;
    always #5 clk = ~clk;
    reg fs_we = 0, x_valid = 0;
    reg [9:0] fs_addr = 0;
    reg signed [3:0] fs_wdata_re = 0, fs_wdata_im = 0;
    reg signed [7:0] x_re = 0, x_im = 0;
    wire signed [NT*16-1:0] y_re, y_im;
    wire y_valid, busy;

    bf_s3_kernel dut (
        .clk(clk), .rst_n(rst_n),
        .fs_we(fs_we), .fs_addr(fs_addr),
        .fs_wdata_re(fs_wdata_re), .fs_wdata_im(fs_wdata_im),
        .x_valid(x_valid), .x_re(x_re), .x_im(x_im),
        .y_re(y_re), .y_im(y_im), .y_valid(y_valid), .busy(busy)
    );

    reg signed [3:0] fre [0:NT*NC-1];
    reg signed [3:0] fim [0:NT*NC-1];
    reg signed [7:0] xr [0:NSAMP*K-1];
    reg signed [7:0] xi [0:NSAMP*K-1];
    reg [6:0] codes [0:7];
    integer s, n, k, errs, g_re, g_im, d_re, d_im, csel;

    initial begin
        errs = 0;
        codes[0] = EXP2_C0-7'd1; codes[1] = EXP2_C1-7'd1;
        codes[2] = EXP2_C2-7'd1; codes[3] = EXP2_C3-7'd1;
        codes[4] = EXP2_C4-7'd1; codes[5] = EXP2_C5-7'd1;
        codes[6] = EXP2_C6-7'd1; codes[7] = EXP2_C7-7'd1;
        $readmemh("sim/vectors/codebook_real.mem", fre);
        $readmemh("sim/vectors/codebook_imag.mem", fim);
        $readmemh("sim/vectors/x_re.mem", xr);
        $readmemh("sim/vectors/x_im.mem", xi);
        repeat (4) @(posedge clk); rst_n <= 1;
        repeat (2) @(posedge clk);
        for (n = 0; n < NT; n = n + 1)
            for (k = 0; k < K; k = k + 1) begin
                @(posedge clk);
                fs_we <= 1;
                fs_addr <= {n[6:0], k[2:0]};
                csel = codes[k];
                fs_wdata_re <= fre[n*NC + csel];
                fs_wdata_im <= fim[n*NC + csel];
            end
        @(posedge clk); fs_we <= 0;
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
                    csel = codes[k];
                    g_re = g_re + fre[n*NC+csel]*xr[s*K+k] - fim[n*NC+csel]*xi[s*K+k];
                    g_im = g_im + fre[n*NC+csel]*xi[s*K+k] + fim[n*NC+csel]*xr[s*K+k];
                end
                d_re = $signed(y_re[n*16 +: 16]);
                d_im = $signed(y_im[n*16 +: 16]);
                if (d_re !== g_re || d_im !== g_im) begin
                    errs = errs + 1;
                    if (errs < 8)
                        $display("S3 MISMATCH s=%0d n=%0d got(%0d,%0d) exp(%0d,%0d)",
                                 s, n, d_re, d_im, g_re, g_im);
                end
            end
        end
        if (errs == 0) $display("S3 PASS");
        else $display("S3 FAIL errs=%0d", errs);
        #50 $finish;
    end
endmodule
