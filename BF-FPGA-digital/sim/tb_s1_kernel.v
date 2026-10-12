`timescale 1ns / 1ps
`include "bf_params.vh"
// S1: load H/F, run MAC, bit-exact vs integer golden on every acc beat.
module tb_s1_kernel;
    localparam B = `BF_B, NT = `BF_NT, NC = `BF_NC;
    reg clk = 0, rst_n = 0, start = 0;
    always #5 clk = ~clk;
    reg h_we = 0, f_we = 0;
    reg [10:0] h_waddr = 0;
    reg [13:0] f_waddr = 0;
    reg signed [7:0] h_wdata_re = 0, h_wdata_im = 0;
    reg signed [3:0] f_wdata_re = 0, f_wdata_im = 0;
    wire busy, done, acc_valid;
    wire [3:0] acc_user;
    wire [6:0] acc_code;
    wire signed [31:0] acc_re, acc_im;

    bf_s1_kernel dut (
        .clk(clk), .rst_n(rst_n), .start(start),
        .h_we(h_we), .h_waddr(h_waddr), .h_wdata_re(h_wdata_re), .h_wdata_im(h_wdata_im),
        .f_we(f_we), .f_waddr(f_waddr), .f_wdata_re(f_wdata_re), .f_wdata_im(f_wdata_im),
        .busy(busy), .done(done),
        .acc_valid(acc_valid), .acc_user(acc_user), .acc_code(acc_code),
        .acc_re(acc_re), .acc_im(acc_im)
    );

    reg signed [7:0] hre [0:B*NT-1];
    reg signed [7:0] him [0:B*NT-1];
    reg signed [3:0] fre [0:NT*NC-1];
    reg signed [3:0] fim [0:NT*NC-1];

    task golden;
        input integer u;
        input integer c;
        output integer gr;
        output integer gi;
        integer n;
        begin
            gr = 0; gi = 0;
            for (n = 0; n < NT; n = n + 1) begin
                gr = gr + hre[u*NT+n]*fre[n*NC+c] - him[u*NT+n]*fim[n*NC+c];
                gi = gi + hre[u*NT+n]*fim[n*NC+c] + him[u*NT+n]*fre[n*NC+c];
            end
        end
    endtask

    integer u, c, n, gr, gi, errs, nacc, wc;
    always @(posedge clk) begin
        if (done) wc <= 0;
        else wc <= wc + 1;
        if (wc == 200000) begin
            $display("S1 TIMEOUT nacc=%0d", nacc);
            $finish;
        end
    end

    always @(posedge clk) begin
        if (acc_valid) begin
            golden(acc_user, acc_code, gr, gi);
            if (acc_re !== gr || acc_im !== gi) begin
                errs = errs + 1;
                if (errs < 8)
                    $display("S1 MISMATCH u=%0d c=%0d got(%0d,%0d) exp(%0d,%0d)",
                             acc_user, acc_code, acc_re, acc_im, gr, gi);
            end
            nacc = nacc + 1;
        end
    end

    initial begin
        errs = 0; nacc = 0; wc = 0;
        $readmemh("sim/vectors/h_real.mem", hre);
        $readmemh("sim/vectors/h_imag.mem", him);
        $readmemh("sim/vectors/codebook_real.mem", fre);
        $readmemh("sim/vectors/codebook_imag.mem", fim);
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
        @(posedge clk); start <= 1;
        @(posedge clk); start <= 0;
        wait (done);
        @(posedge clk);
        if (nacc != B*NC) errs = errs + 1;
        if (errs == 0) $display("S1 PASS nacc=%0d", nacc);
        else $display("S1 FAIL errs=%0d nacc=%0d", errs, nacc);
        #50 $finish;
    end
endmodule
