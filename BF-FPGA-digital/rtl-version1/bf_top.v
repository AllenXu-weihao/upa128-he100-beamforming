`timescale 1ns / 1ps
`include "bf_params.vh"
// Full algorithm chip: S1 MAC -> S2 SLNR select -> S3 y=Fs*x.
// OOC @ 100 MHz (no board pins). y is NT*16*2 bits; do not map to IOB.
module bf_top #(
    parameter B    = `BF_B,
    parameter NT   = `BF_NT,
    parameter NC   = `BF_NC,
    parameter K    = `BF_K,
    parameter NB_H = `BF_NB_H,
    parameter NB_W = `BF_NB_W,
    parameter NB_X = 8,
    parameter OW   = 16
)(
    input  wire                      clk,
    input  wire                      rst_n,
    input  wire                      start,
    input  wire                      h_we,
    input  wire [10:0]               h_waddr,
    input  wire signed [NB_H-1:0]    h_wdata_re,
    input  wire signed [NB_H-1:0]    h_wdata_im,
    input  wire                      f_we,
    input  wire [13:0]               f_waddr,
    input  wire signed [NB_W-1:0]    f_wdata_re,
    input  wire signed [NB_W-1:0]    f_wdata_im,
    input  wire [31:0]               alpha2q,
    input  wire [31:0]               noise_q,
    input  wire                      x_valid,
    input  wire signed [NB_X-1:0]    x_re,
    input  wire signed [NB_X-1:0]    x_im,
    output wire [K*4-1:0]            users_flat,
    output wire [K*7-1:0]            codes_flat,
    output wire signed [NT*OW-1:0]   y_re,
    output wire signed [NT*OW-1:0]   y_im,
    output wire                      y_valid,
    output reg                       busy,
    output reg                       done
);
    localparam [2:0] S_IDLE=0, S_MAC=1, S_WAIT2=2, S_FS=3, S_READY=4;

    wire mac_busy, mac_done, acc_valid;
    wire [3:0] acc_user;
    wire [6:0] acc_code;
    wire signed [`BF_ACCW-1:0] acc_re, acc_im;
    wire s2_busy, s2_done;
    reg mac_start, s2_start;

    bf_s1_kernel u_s1 (
        .clk(clk), .rst_n(rst_n), .start(mac_start),
        .h_we(h_we), .h_waddr(h_waddr), .h_wdata_re(h_wdata_re), .h_wdata_im(h_wdata_im),
        .f_we(f_we), .f_waddr(f_waddr), .f_wdata_re(f_wdata_re), .f_wdata_im(f_wdata_im),
        .busy(mac_busy), .done(mac_done),
        .acc_valid(acc_valid), .acc_user(acc_user), .acc_code(acc_code),
        .acc_re(acc_re), .acc_im(acc_im)
    );

    bf_s2_kernel u_s2 (
        .clk(clk), .rst_n(rst_n), .start(s2_start),
        .acc_valid(acc_valid), .acc_user(acc_user), .acc_code(acc_code),
        .acc_re(acc_re), .acc_im(acc_im),
        .alpha2q(alpha2q), .noise_q(noise_q),
        .users_flat(users_flat), .codes_flat(codes_flat),
        .busy(s2_busy), .done(s2_done), .dbg_state()
    );

    (* ram_style = "block" *) reg signed [NB_W-1:0] f_tr [0:NT*NC-1];
    (* ram_style = "block" *) reg signed [NB_W-1:0] f_ti [0:NT*NC-1];
    always @(posedge clk) begin
        if (f_we) begin
            f_tr[f_waddr] <= f_wdata_re;
            f_ti[f_waddr] <= f_wdata_im;
        end
    end

    reg        fs_we;
    reg [9:0]  fs_addr, fs_addr_d;
    reg signed [NB_W-1:0] fs_re, fs_im;
    wire [6:0] code_k = codes_flat[fs_addr[2:0]*7 +: 7];
    wire [13:0] f_rdaddr = {fs_addr[9:3], code_k};

    always @(posedge clk) begin
        fs_re <= f_tr[f_rdaddr];
        fs_im <= f_ti[f_rdaddr];
    end

    reg [2:0]  st;
    wire x_go = x_valid & (st == S_READY);

    bf_s3_kernel u_s3 (
        .clk(clk), .rst_n(rst_n),
        .fs_we(fs_we), .fs_addr(fs_addr_d),
        .fs_wdata_re(fs_re), .fs_wdata_im(fs_im),
        .x_valid(x_go), .x_re(x_re), .x_im(x_im),
        .y_re(y_re), .y_im(y_im), .y_valid(y_valid), .busy()
    );

    reg [10:0] fsc;
    reg        fs_pipe;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            st <= S_IDLE; busy <= 0; done <= 0;
            mac_start <= 0; s2_start <= 0; fs_we <= 0; fsc <= 0;
            fs_pipe <= 0; fs_addr <= 0; fs_addr_d <= 0;
        end else begin
            done <= 1'b0;
            mac_start <= 1'b0;
            s2_start <= 1'b0;
            fs_we <= 1'b0;
            case (st)
                S_IDLE: if (start) begin
                    busy <= 1; mac_start <= 1; s2_start <= 1; st <= S_MAC;
                end
                S_MAC: if (mac_done) st <= S_WAIT2;
                S_WAIT2: if (s2_done) begin
                    fsc <= 0; fs_addr <= 0; fs_pipe <= 0; st <= S_FS;
                end
                S_FS: begin
                    fs_addr <= fsc[9:0];
                    fs_addr_d <= fs_addr;
                    fs_we <= fs_pipe;
                    fs_pipe <= 1'b1;
                    if (fsc == NT*K) begin
                        st <= S_READY; done <= 1'b1; busy <= 1'b0;
                    end else fsc <= fsc + 1'b1;
                end
                S_READY: ;
                default: st <= S_IDLE;
            endcase
        end
    end
endmodule
