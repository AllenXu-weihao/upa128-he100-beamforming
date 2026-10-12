`timescale 1ns / 1ps
`include "bf_params.vh"
// S1 MAC. H: 2D registers [user][antenna]. F: 1D BRAM per (engine,tap).
// Avoids 3D arrays (Vivado 2018.3 infers huge FF files).
module bf_hf_core #(
    parameter B    = `BF_B,
    parameter NT   = `BF_NT,
    parameter NC   = `BF_NC,
    parameter NB_H = `BF_NB_H,
    parameter NB_W = `BF_NB_W,
    parameter P    = `BF_P,
    parameter CPAR = `BF_CPAR,
    parameter ACCW = `BF_ACCW
)(
    input  wire                         clk,
    input  wire                         rst_n,
    input  wire                         start,
    input  wire                         h_we,
    input  wire [10:0]                  h_waddr,
    input  wire signed [NB_H-1:0]       h_wdata_re,
    input  wire signed [NB_H-1:0]       h_wdata_im,
    input  wire                         f_we,
    input  wire [13:0]                  f_waddr,
    input  wire signed [NB_W-1:0]       f_wdata_re,
    input  wire signed [NB_W-1:0]       f_wdata_im,
    output reg                          busy,
    output reg                          done,
    output reg                          acc_valid,
    output reg  [3:0]                   acc_user,
    output reg  [6:0]                   acc_code,
    output reg  signed [ACCW-1:0]       acc_re,
    output reg  signed [ACCW-1:0]       acc_im
);
    localparam NCYC = NT / P;
    localparam NBAT = NC / CPAR;
    localparam DRAIN = 6;
    localparam FDEP = NC * NCYC;

    reg signed [NB_H-1:0] h_r [0:B-1][0:NT-1];
    reg signed [NB_H-1:0] h_i [0:B-1][0:NT-1];
    wire [3:0] hu = h_waddr[10:7];
    wire [6:0] hn = h_waddr[6:0];
    always @(posedge clk) begin
        if (h_we) begin
            h_r[hu][hn] <= h_wdata_re;
            h_i[hu][hn] <= h_wdata_im;
        end
    end

    wire [6:0] fn = f_waddr[13:7];
    wire [6:0] fc = f_waddr[6:0];
    wire [10:0] f_widx = fc * NCYC + {4'b0, fn[6:3]};
    wire [2:0]  f_tap  = fn[2:0];

    reg [4:0]  grp, grp_d, bat;
    wire [10:0] f_ridx [0:CPAR-1];
    genvar gaddr;
    generate
        for (gaddr = 0; gaddr < CPAR; gaddr = gaddr + 1) begin : G_FA
            assign f_ridx[gaddr] = (bat * CPAR + gaddr) * NCYC + {6'b0, grp[3:0]};
        end
    endgenerate

    wire signed [NB_W-1:0] fq_r [0:CPAR-1][0:P-1];
    wire signed [NB_W-1:0] fq_i [0:CPAR-1][0:P-1];

    genvar ge, gt;
    generate
        for (ge = 0; ge < CPAR; ge = ge + 1) begin : G_ENG
            for (gt = 0; gt < P; gt = gt + 1) begin : G_TAP
                (* ram_style = "block" *)
                reg signed [NB_W-1:0] mem_r [0:FDEP-1];
                (* ram_style = "block" *)
                reg signed [NB_W-1:0] mem_i [0:FDEP-1];
                reg signed [NB_W-1:0] q_r, q_i;
                always @(posedge clk) begin
                    if (f_we && (f_tap == gt)) begin
                        mem_r[f_widx] <= f_wdata_re;
                        mem_i[f_widx] <= f_wdata_im;
                    end
                    q_r <= mem_r[f_ridx[ge]];
                    q_i <= mem_i[f_ridx[ge]];
                end
                assign fq_r[ge][gt] = q_r;
                assign fq_i[ge][gt] = q_i;
            end
        end
    endgenerate

    reg                       pe_clear, tap_valid, feed_run;
    reg signed [P*NB_H-1:0]   hbus_re [0:B-1];
    reg signed [P*NB_H-1:0]   hbus_im [0:B-1];
    reg signed [P*NB_W-1:0]   fbus_re [0:CPAR-1];
    reg signed [P*NB_W-1:0]   fbus_im [0:CPAR-1];
    wire signed [ACCW-1:0]    pe_re [0:B-1][0:CPAR-1];
    wire signed [ACCW-1:0]    pe_im [0:B-1][0:CPAR-1];
    wire                      pe_av [0:B-1][0:CPAR-1];

    genvar gu, gc;
    generate
        for (gu = 0; gu < B; gu = gu + 1) begin : G_U
            for (gc = 0; gc < CPAR; gc = gc + 1) begin : G_C
                bf_cmac_pe u_pe (
                    .clk(clk), .rst_n(rst_n),
                    .clear(pe_clear), .tap_valid(tap_valid),
                    .h_re(hbus_re[gu]), .h_im(hbus_im[gu]),
                    .f_re(fbus_re[gc]), .f_im(fbus_im[gc]),
                    .acc_re(pe_re[gu][gc]), .acc_im(pe_im[gu][gc]),
                    .acc_valid(pe_av[gu][gc])
                );
            end
        end
    endgenerate

    localparam S_IDLE=0, S_CLEAR=1, S_FEED=2, S_DRAIN=3, S_UNLOAD=4;
    reg [2:0]  state;
    reg [3:0]  drain_c, uout;
    reg [2:0]  cout;
    integer    uu, tt;
    wire [6:0] ant = {grp_d[3:0], 3'b0};

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= S_IDLE; busy <= 1'b0; done <= 1'b0;
            pe_clear <= 1'b0; tap_valid <= 1'b0; feed_run <= 1'b0;
            acc_valid <= 1'b0;
            grp <= 0; grp_d <= 0; bat <= 0; drain_c <= 0;
            uout <= 0; cout <= 0;
            acc_user <= 0; acc_code <= 0;
            acc_re <= 0; acc_im <= 0;
        end else begin
            done <= 1'b0;
            pe_clear <= 1'b0;
            tap_valid <= 1'b0;
            acc_valid <= 1'b0;
            grp_d <= grp;
            case (state)
                S_IDLE: if (start) begin
                    busy <= 1'b1;
                    bat  <= 0;
                    state <= S_CLEAR;
                    pe_clear <= 1'b1;
                end
                S_CLEAR: begin
                    grp <= 0;
                    feed_run <= 1'b0;
                    state <= S_FEED;
                end
                S_FEED: begin
                    if (!feed_run) begin
                        feed_run <= 1'b1;
                        if (grp != NCYC-1)
                            grp <= grp + 1'b1;
                    end else begin
                        tap_valid <= 1'b1;
                        for (uu = 0; uu < B; uu = uu + 1)
                            for (tt = 0; tt < P; tt = tt + 1) begin
                                hbus_re[uu][tt*NB_H +: NB_H] <= h_r[uu][ant + tt[6:0]];
                                hbus_im[uu][tt*NB_H +: NB_H] <= h_i[uu][ant + tt[6:0]];
                            end
                        for (uu = 0; uu < CPAR; uu = uu + 1)
                            for (tt = 0; tt < P; tt = tt + 1) begin
                                fbus_re[uu][tt*NB_W +: NB_W] <= fq_r[uu][tt];
                                fbus_im[uu][tt*NB_W +: NB_W] <= fq_i[uu][tt];
                            end
                        if (grp_d == NCYC-1) begin
                            drain_c <= 0;
                            feed_run <= 1'b0;
                            state <= S_DRAIN;
                        end else if (grp != NCYC-1)
                            grp <= grp + 1'b1;
                    end
                end
                S_DRAIN: begin
                    if (drain_c == DRAIN) begin
                        uout <= 0; cout <= 0;
                        state <= S_UNLOAD;
                    end else drain_c <= drain_c + 1'b1;
                end
                S_UNLOAD: begin
                    acc_valid <= 1'b1;
                    acc_user <= uout;
                    acc_code <= bat*CPAR + cout;
                    acc_re   <= pe_re[uout][cout];
                    acc_im   <= pe_im[uout][cout];
                    if (cout == CPAR-1) begin
                        cout <= 0;
                        if (uout == B-1) begin
                            if (bat == NBAT-1) begin
                                busy <= 1'b0;
                                done <= 1'b1;
                                state <= S_IDLE;
                            end else begin
                                bat <= bat + 1'b1;
                                pe_clear <= 1'b1;
                                state <= S_CLEAR;
                            end
                        end else uout <= uout + 1'b1;
                    end else cout <= cout + 1'b1;
                end
                default: state <= S_IDLE;
            endcase
        end
    end
endmodule
