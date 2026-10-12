`timescale 1ns / 1ps
`include "bf_params.vh"
// Self-check + VCD for Vivado GUI replay. Clock 10 ns (100 MHz).
module tb_s2_kernel;
    localparam B = `BF_B, NT = `BF_NT, NC = `BF_NC, K = `BF_K;
    reg clk = 0, rst_n = 0, start = 0, acc_valid = 0;
    reg [3:0] acc_user = 0;
    reg [6:0] acc_code = 0;
    always #5 clk = ~clk;

    reg signed [31:0] acc_re = 0, acc_im = 0;
    reg [31:0] alpha2q = 32'd41943;
    reg [31:0] noise_q = 32'd2848;
    wire [K*4-1:0] users_flat;
    wire [K*7-1:0] codes_flat;
    wire busy, done;
    wire [4:0] dbg_state;

    bf_s2_kernel dut (
        .clk(clk), .rst_n(rst_n), .start(start),
        .acc_valid(acc_valid), .acc_user(acc_user), .acc_code(acc_code),
        .acc_re(acc_re), .acc_im(acc_im),
        .alpha2q(alpha2q), .noise_q(noise_q),
        .users_flat(users_flat), .codes_flat(codes_flat),
        .busy(busy), .done(done), .dbg_state(dbg_state)
    );

    reg signed [7:0] hre [0:B*NT-1];
    reg signed [7:0] him [0:B*NT-1];
    reg signed [3:0] fre [0:NT*NC-1];
    reg signed [3:0] fim [0:NT*NC-1];
    `include "tb2_expected_v2.vh"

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

    integer u, c, gr, gi, errs, wc, cyc, i;
    realtime t0;

    always @(posedge clk) begin
        if (done) wc <= 0;
        else if (busy) wc <= wc + 1;
        if (wc == 5000000) begin
            $display("TIMEOUT dbg_state=%0d", dbg_state);
            $finish;
        end
    end

    initial begin
        wc = 0; errs = 0;
`ifdef DUMP_VCD
        $dumpfile("s2_kernel.vcd");
        $dumpvars(1, tb_s2_kernel);
        $dumpvars(1, dut);
`endif
        $readmemh("sim/vectors/h_real.mem", hre);
        $readmemh("sim/vectors/h_imag.mem", him);
        $readmemh("sim/vectors/codebook_real.mem", fre);
        $readmemh("sim/vectors/codebook_imag.mem", fim);
        repeat (4) @(posedge clk); rst_n <= 1;
        repeat (2) @(posedge clk);
        @(posedge clk); start <= 1; t0 = $realtime;
        @(posedge clk); start <= 0;
        for (u = 0; u < B; u = u + 1)
            for (c = 0; c < NC; c = c + 1) begin
                golden(u, c, gr, gi);
                @(posedge clk);
                acc_valid <= 1;
                acc_user <= u[3:0];
                acc_code <= c[6:0];
                acc_re <= gr[31:0];
                acc_im <= gi[31:0];
            end
        @(posedge clk); acc_valid <= 0;
        wait (done);
        cyc = ($realtime - t0) / 10;
        @(posedge clk);
        $display("S2 KERNEL cycles=%0d (%.2f us @100MHz)", cyc, cyc/100.0);
`ifdef SKIP_V2_GOLD
        $display("V41_CYCLES_S2 %0d", cyc);
`endif
        $display("users %0d %0d %0d %0d %0d %0d %0d %0d",
            users_flat[3:0], users_flat[7:4], users_flat[11:8], users_flat[15:12],
            users_flat[19:16], users_flat[23:20], users_flat[27:24], users_flat[31:28]);
        $display("codes %0d %0d %0d %0d %0d %0d %0d %0d",
            codes_flat[6:0], codes_flat[13:7], codes_flat[20:14], codes_flat[27:21],
            codes_flat[34:28], codes_flat[41:35], codes_flat[48:42], codes_flat[55:49]);
`ifndef SKIP_V2_GOLD
        if (users_flat[3:0]   !== (EXP2_U0-4'd1) ||
            users_flat[7:4]   !== (EXP2_U1-4'd1) ||
            users_flat[11:8]  !== (EXP2_U2-4'd1) ||
            users_flat[15:12] !== (EXP2_U3-4'd1) ||
            users_flat[19:16] !== (EXP2_U4-4'd1) ||
            users_flat[23:20] !== (EXP2_U5-4'd1) ||
            users_flat[27:24] !== (EXP2_U6-4'd1) ||
            users_flat[31:28] !== (EXP2_U7-4'd1))
            errs = errs + 1;
        if (codes_flat[6:0]   !== (EXP2_C0-7'd1) ||
            codes_flat[13:7]  !== (EXP2_C1-7'd1) ||
            codes_flat[20:14] !== (EXP2_C2-7'd1) ||
            codes_flat[27:21] !== (EXP2_C3-7'd1) ||
            codes_flat[34:28] !== (EXP2_C4-7'd1) ||
            codes_flat[41:35] !== (EXP2_C5-7'd1) ||
            codes_flat[48:42] !== (EXP2_C6-7'd1) ||
            codes_flat[55:49] !== (EXP2_C7-7'd1))
            errs = errs + 1;
`endif
        if (errs == 0) $display("PASS");
        else $display("FAIL errs=%0d", errs);
        #50 $finish;
    end
endmodule
