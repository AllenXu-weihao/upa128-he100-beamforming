`timescale 1ns / 1ps
`include "bf_params.vh"
// Stage-2 v3: knife1 s6 NCOL=8, knife2 COLSUM K/cycle, NTRIAL parallel swap trials.
// Per spos: unused users in increasing id, NTRIAL at a time; accept iff prod > posb.
module bf_s2_kernel #(
    parameter B      = `BF_B,
    parameter NC     = `BF_NC,
    parameter K      = `BF_K,
    parameter PW     = `BF_PW,
    parameter ACCW   = `BF_ACCW,
    parameter SWAP_PASS = `BF_SWAP_PASS,
    parameter NTRIAL = `BF_NTRIAL
)(
    input  wire                       clk,
    input  wire                       rst_n,
    input  wire                       start,
    input  wire                       acc_valid,
    input  wire [3:0]                 acc_user,
    input  wire [6:0]                 acc_code,
    input  wire signed [ACCW-1:0]     acc_re,
    input  wire signed [ACCW-1:0]     acc_im,
    input  wire [31:0]                alpha2q,
    input  wire [31:0]                noise_q,
    output wire [K*4-1:0]             users_flat,
    output wire [K*7-1:0]             codes_flat,
    output reg                        busy,
    output reg                        done,
    output wire [4:0]                 dbg_state
);
    localparam LG_B = 4;
    localparam AW_P = 11;
    localparam SW   = 256;
    localparam [3:0] ST_IDLE=0, ST_FILL=1, ST_USER=2, ST_T0LD=3, ST_T0GO=4,
                     ST_WAIT0=5, ST_PICK=6, ST_TGO=7,
                     ST_WAIT=8, ST_EVAL=9, ST_POSINIT=10, ST_DONE=11;

    wire [PW-1:0] pw;
    wire          pv;
    bf_power_est #(.ACCW(ACCW), .PW(PW)) u_p (
        .clk(clk), .rst_n(rst_n),
        .in_valid(acc_valid), .acc_re(acc_re), .acc_im(acc_im),
        .out_valid(pv), .power(pw)
    );

    reg [PW-1:0]   rowmax [0:B-1];
    reg            taken [0:B-1];
    reg [LG_B-1:0] users_sel [0:K-1];
    reg [LG_B-1:0] users_cur [0:K-1];
    reg [LG_B-1:0] users_posb [0:K-1];
    reg [6:0]      codes_cur [0:K-1];
    reg [6:0]      codes_posb [0:K-1];
    reg [SW-1:0]   prod_cur, prod_posb;

    reg [3:0] st;
    assign dbg_state = {1'b0, st};

    reg        acc_valid_d;
    reg [3:0]  u1, u2;
    reg [6:0]  c1, c2;
    reg [AW_P-1:0] pv_cnt;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            acc_valid_d <= 1'b0;
            u1 <= 0; c1 <= 0; u2 <= 0; c2 <= 0;
        end else begin
            acc_valid_d <= acc_valid;
            if (acc_valid) begin
                u1 <= acc_user;
                c1 <= acc_code;
            end
            if (acc_valid_d) begin
                u2 <= u1;
                c2 <= c1;
            end
        end
    end

    reg p_we;
    reg [10:0] p_addr;
    reg [PW-1:0] p_din;
    reg [NTRIAL-1:0] tstart;
    wire [NTRIAL-1:0] tdone;
    wire [K*4-1:0] tu [0:NTRIAL-1];
    wire [K*7-1:0] tc [0:NTRIAL-1];
    wire [SW-1:0]  tp [0:NTRIAL-1];
    reg  [K*4-1:0] tusers_in [0:NTRIAL-1];

    genvar gt;
    generate
        for (gt = 0; gt < NTRIAL; gt = gt + 1) begin : G_TR
            bf_s2_trial u_tr (
                .clk(clk), .rst_n(rst_n), .start(tstart[gt]),
                .users_in(tusers_in[gt]),
                .alpha2q(alpha2q), .noise_q(noise_q),
                .p_we(p_we), .p_addr(p_addr), .p_din(p_din),
                .users_flat(tu[gt]), .codes_flat(tc[gt]), .prod(tp[gt]),
                .busy(), .done(tdone[gt])
            );
        end
    endgenerate

    reg [LG_B:0]   ui;
    reg [LG_B-1:0] kcnt, bestr;
    reg [PW-1:0]   bestv;
    reg            bestvld;
    reg [2:0]      spos;
    reg [4:0]      cand;
    reg [NTRIAL-1:0] runmask, got;
    integer        ii, jj;

    function automatic hit_u;
        input [3:0] u;
        begin
            hit_u = (users_cur[0] == u) || (users_cur[1] == u) ||
                    (users_cur[2] == u) || (users_cur[3] == u) ||
                    (users_cur[4] == u) || (users_cur[5] == u) ||
                    (users_cur[6] == u) || (users_cur[7] == u);
        end
    endfunction

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            st <= ST_IDLE; busy <= 0; done <= 0;
            pv_cnt <= 0; p_we <= 0; tstart <= 0;
            ui <= 0; kcnt <= 0; spos <= 0; cand <= 0;
            prod_cur <= 0; prod_posb <= 0;
            runmask <= 0; got <= 0;
        end else begin
            done <= 1'b0;
            p_we <= 1'b0;
            tstart <= {NTRIAL{1'b0}};
            case (st)
                ST_IDLE: if (start) begin
                    busy <= 1; pv_cnt <= 0;
                    for (ii = 0; ii < B; ii = ii + 1) begin
                        rowmax[ii] <= 0; taken[ii] <= 0;
                    end
                    st <= ST_FILL;
                end
                ST_FILL: begin
                    if (pv) begin
                        p_we <= 1'b1;
                        p_addr <= {u2, c2};
                        p_din <= pw;
                        if (pw > rowmax[u2])
                            rowmax[u2] <= pw;
                        if (pv_cnt == B*NC-1) begin
                            ui <= 0; kcnt <= 0; bestv <= 0; bestvld <= 0;
                            st <= ST_USER;
                        end else pv_cnt <= pv_cnt + 1'b1;
                    end
                end
                ST_USER: begin
                    if (ui < B) begin
                        if (!taken[ui[LG_B-1:0]] &&
                            (!bestvld || rowmax[ui[LG_B-1:0]] > bestv)) begin
                            bestv <= rowmax[ui[LG_B-1:0]];
                            bestr <= ui[LG_B-1:0];
                            bestvld <= 1'b1;
                        end
                        ui <= ui + 1'b1;
                    end else begin
                        users_sel[kcnt] <= bestr;
                        taken[bestr] <= 1'b1;
                        bestv <= 0; bestvld <= 0; ui <= 0;
                        if (kcnt == K-1) st <= ST_T0LD;
                        else kcnt <= kcnt + 1'b1;
                    end
                end
                ST_T0LD: begin
                    tusers_in[0] <= {users_sel[7], users_sel[6], users_sel[5], users_sel[4],
                                     users_sel[3], users_sel[2], users_sel[1], users_sel[0]};
                    st <= ST_T0GO;
                end
                ST_T0GO: begin
                    tstart[0] <= 1'b1;
                    st <= ST_WAIT0;
                end
                ST_WAIT0: if (tdone[0]) begin
                    for (jj = 0; jj < K; jj = jj + 1) begin
                        users_cur[jj] <= tu[0][jj*4 +: 4];
                        codes_cur[jj] <= tc[0][jj*7 +: 7];
                        users_posb[jj] <= tu[0][jj*4 +: 4];
                        codes_posb[jj] <= tc[0][jj*7 +: 7];
                    end
                    prod_cur <= tp[0];
                    prod_posb <= tp[0];
                    spos <= 0;
                    cand <= 0;
                    st <= (SWAP_PASS == 0) ? ST_DONE : ST_PICK;
                end
                ST_PICK: begin
                    if (cand >= B) begin
                        if (prod_posb > prod_cur) begin
                            prod_cur <= prod_posb;
                            for (jj = 0; jj < K; jj = jj + 1) begin
                                users_cur[jj] <= users_posb[jj];
                                codes_cur[jj] <= codes_posb[jj];
                            end
                        end
                        if (spos == K-1) st <= ST_DONE;
                        else st <= ST_POSINIT;
                    end else begin : PK
                        integer uu, t, j, nn;
                        reg hit;
                        nn = 0;
                        for (t = 0; t < NTRIAL; t = t + 1)
                            runmask[t] <= 1'b0;
                        for (uu = 0; uu < B; uu = uu + 1) begin
                            if ((uu >= cand) && (nn < NTRIAL)) begin
                                hit = hit_u(uu[3:0]);
                                if (!hit) begin
                                    for (j = 0; j < K; j = j + 1)
                                        tusers_in[nn][j*4 +: 4] <= (j[2:0] == spos) ?
                                            uu[3:0] : users_cur[j];
                                    runmask[nn] <= 1'b1;
                                    nn = nn + 1;
                                end
                                cand <= uu + 1'b1;
                            end
                        end
                        if (nn == 0) begin
                            if (prod_posb > prod_cur) begin
                                prod_cur <= prod_posb;
                                for (jj = 0; jj < K; jj = jj + 1) begin
                                    users_cur[jj] <= users_posb[jj];
                                    codes_cur[jj] <= codes_posb[jj];
                                end
                            end
                            if (spos == K-1) st <= ST_DONE;
                            else st <= ST_POSINIT;
                        end else st <= ST_TGO;
                    end
                end
                ST_TGO: begin
                    tstart <= runmask;
                    got <= 0;
                    st <= ST_WAIT;
                end
                ST_WAIT: begin
                    got <= got | tdone;
                    if (((got | tdone) & runmask) == runmask)
                        st <= ST_EVAL;
                end
                ST_EVAL: begin
                    begin : FD
                        integer t, j;
                        reg [SW-1:0] bp;
                        reg [K*4-1:0] bu;
                        reg [K*7-1:0] bc;
                        bp = prod_posb;
                        bu = {users_posb[7], users_posb[6], users_posb[5], users_posb[4],
                              users_posb[3], users_posb[2], users_posb[1], users_posb[0]};
                        bc = {codes_posb[7], codes_posb[6], codes_posb[5], codes_posb[4],
                              codes_posb[3], codes_posb[2], codes_posb[1], codes_posb[0]};
                        for (t = 0; t < NTRIAL; t = t + 1) begin
                            if (runmask[t] && (tp[t] > bp)) begin
                                bp = tp[t];
                                bu = tu[t];
                                bc = tc[t];
                            end
                        end
                        prod_posb <= bp;
                        for (j = 0; j < K; j = j + 1) begin
                            users_posb[j] <= bu[j*4 +: 4];
                            codes_posb[j] <= bc[j*7 +: 7];
                        end
                    end
                    st <= ST_PICK;
                end
                ST_POSINIT: begin
                    spos <= spos + 1'b1;
                    cand <= 0;
                    prod_posb <= prod_cur;
                    for (jj = 0; jj < K; jj = jj + 1) begin
                        users_posb[jj] <= users_cur[jj];
                        codes_posb[jj] <= codes_cur[jj];
                    end
                    st <= ST_PICK;
                end
                ST_DONE: begin busy <= 0; done <= 1; st <= ST_IDLE; end
                default: st <= ST_IDLE;
            endcase
        end
    end

    reg [K*4-1:0] uout;
    reg [K*7-1:0] cout;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin uout <= 0; cout <= 0; end
        else if (st == ST_DONE) begin
            uout <= {users_cur[7], users_cur[6], users_cur[5], users_cur[4],
                     users_cur[3], users_cur[2], users_cur[1], users_cur[0]};
            cout <= {codes_cur[7], codes_cur[6], codes_cur[5], codes_cur[4],
                     codes_cur[3], codes_cur[2], codes_cur[1], codes_cur[0]};
        end
    end
    assign users_flat = uout;
    assign codes_flat = cout;
endmodule
