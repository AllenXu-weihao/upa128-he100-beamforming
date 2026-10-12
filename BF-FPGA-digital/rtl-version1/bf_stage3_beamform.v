`timescale 1ns / 1ps
`include "bf_params.vh"
// Transmit BF: y[n] = sum_k Fs[n,k] * x[k], TDM over K streams, 512 real muls/clk.
module bf_stage3_beamform #(
    parameter NT   = `BF_NT,
    parameter K    = `BF_K,
    parameter NB_F = `BF_NB_W,
    parameter NB_X = 8,
    parameter OW   = 16,
    parameter AW   = 16,
    parameter PW   = NB_X + NB_F
)(
    input  wire                        clk,
    input  wire                        rst_n,
    input  wire                        fs_we,
    input  wire [9:0]                  fs_addr,
    input  wire signed [NB_F-1:0]      fs_wdata_re,
    input  wire signed [NB_F-1:0]      fs_wdata_im,
    input  wire                        x_valid,
    input  wire signed [NB_X-1:0]      x_re,
    input  wire signed [NB_X-1:0]      x_im,
    output reg  signed [NT*OW-1:0]     y_re,
    output reg  signed [NT*OW-1:0]     y_im,
    output reg                         y_valid,
    output wire                        busy
);
    localparam LGK = 3;
    reg signed [NB_F-1:0] fs_r [0:NT-1][0:K-1];
    reg signed [NB_F-1:0] fs_i [0:NT-1][0:K-1];
    integer li;
    always @(posedge clk) begin
        if (fs_we) begin
            fs_r[fs_addr[9:3]][fs_addr[2:0]] <= fs_wdata_re;
            fs_i[fs_addr[9:3]][fs_addr[2:0]] <= fs_wdata_im;
        end
    end

    reg signed [NB_X-1:0] xr, xi;
    reg [LGK-1:0]        kcnt, kcnt_f;
    reg                  f_vld, last_f;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            xr <= 0; xi <= 0; kcnt <= 0; kcnt_f <= 0; f_vld <= 0; last_f <= 0;
        end else begin
            f_vld <= x_valid;
            last_f <= x_valid && (kcnt == K-1);
            if (x_valid) begin
                xr <= x_re; xi <= x_im; kcnt_f <= kcnt;
                kcnt <= (kcnt == K-1) ? {LGK{1'b0}} : (kcnt + 1'b1);
            end
        end
    end

    (* use_dsp = "yes" *) reg signed [PW-1:0] prr [0:NT-1];
    (* use_dsp = "yes" *) reg signed [PW-1:0] pii [0:NT-1];
    (* use_dsp = "yes" *) reg signed [PW-1:0] pri [0:NT-1];
    (* use_dsp = "yes" *) reg signed [PW-1:0] pir [0:NT-1];
    reg p_vld, last_p;
    genvar ga;
    generate
        for (ga = 0; ga < NT; ga = ga + 1) begin : G_MUL
            reg signed [NB_F-1:0] fr, fi;
            always @* begin
                case (kcnt_f)
                    3'd0: begin fr = fs_r[ga][0]; fi = fs_i[ga][0]; end
                    3'd1: begin fr = fs_r[ga][1]; fi = fs_i[ga][1]; end
                    3'd2: begin fr = fs_r[ga][2]; fi = fs_i[ga][2]; end
                    3'd3: begin fr = fs_r[ga][3]; fi = fs_i[ga][3]; end
                    3'd4: begin fr = fs_r[ga][4]; fi = fs_i[ga][4]; end
                    3'd5: begin fr = fs_r[ga][5]; fi = fs_i[ga][5]; end
                    3'd6: begin fr = fs_r[ga][6]; fi = fs_i[ga][6]; end
                    default: begin fr = fs_r[ga][7]; fi = fs_i[ga][7]; end
                endcase
            end
            always @(posedge clk or negedge rst_n) begin
                if (!rst_n) begin
                    prr[ga] <= 0; pii[ga] <= 0; pri[ga] <= 0; pir[ga] <= 0;
                end else if (f_vld) begin
                    prr[ga] <= fr * xr;
                    pii[ga] <= fi * xi;
                    pri[ga] <= fr * xi;
                    pir[ga] <= fi * xr;
                end
            end
        end
    endgenerate

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin p_vld <= 0; last_p <= 0; end
        else begin p_vld <= f_vld; last_p <= last_f; end
    end

    reg signed [AW-1:0] acc_re [0:NT-1];
    reg signed [AW-1:0] acc_im [0:NT-1];
    integer ai;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            for (ai = 0; ai < NT; ai = ai + 1) begin
                acc_re[ai] <= 0; acc_im[ai] <= 0;
            end
            y_re <= 0; y_im <= 0; y_valid <= 0;
        end else begin
            y_valid <= p_vld && last_p;
            if (p_vld) begin
                for (ai = 0; ai < NT; ai = ai + 1) begin
                    if (last_p) begin
                        y_re[ai*OW +: OW] <= acc_re[ai] + {{(AW-PW){prr[ai][PW-1]}}, prr[ai]}
                                                       - {{(AW-PW){pii[ai][PW-1]}}, pii[ai]};
                        y_im[ai*OW +: OW] <= acc_im[ai] + {{(AW-PW){pri[ai][PW-1]}}, pri[ai]}
                                                       + {{(AW-PW){pir[ai][PW-1]}}, pir[ai]};
                        acc_re[ai] <= 0; acc_im[ai] <= 0;
                    end else begin
                        acc_re[ai] <= acc_re[ai] + {{(AW-PW){prr[ai][PW-1]}}, prr[ai]}
                                                 - {{(AW-PW){pii[ai][PW-1]}}, pii[ai]};
                        acc_im[ai] <= acc_im[ai] + {{(AW-PW){pri[ai][PW-1]}}, pri[ai]}
                                                 + {{(AW-PW){pir[ai][PW-1]}}, pir[ai]};
                    end
                end
            end
        end
    end
    assign busy = f_vld | p_vld;
endmodule
