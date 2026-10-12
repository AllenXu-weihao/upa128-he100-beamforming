`timescale 1ns / 1ps
`include "bf_params.vh"
// Stage-2 v2 @ 100 MHz:
//   1.1 divider NW=48;  1.2 colsum over K=8 selected users;
//   1.3 swap_pass=1: trials reuse 256 dividers + assign_codes (s6).
// Rank trials by prod (2^Q + metric_k), same order as sum log2(1+m/q).
module bf_s2_kernel #(
    parameter B     = `BF_B,
    parameter NC    = `BF_NC,
    parameter K     = `BF_K,
    parameter PW    = `BF_PW,
    parameter MW    = `BF_MW,
    parameter Q     = `BF_Q,
    parameter NDIV  = `BF_NDIV,
    parameter ACCW  = `BF_ACCW,
    parameter SWAP_PASS = `BF_SWAP_PASS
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
    localparam LG_B  = 4;
    localparam AW_P  = 11;
    localparam NBAT  = NC / NDIV;
    localparam SW    = 256;
    localparam [4:0] ST_IDLE=0, ST_FILL=1, ST_USER=2, ST_COLSUM=3,
                     ST_LOAD=4, ST_DIV=5, ST_WR=6, ST_S6W=7,
                     ST_SCORE=8, ST_MULSETUP=9, ST_MUL=10, ST_MULWB=11,
                     ST_EVAL=12, ST_PICK=13, ST_POSINIT=14, ST_DONE=15;

    wire [PW-1:0] pw;
    wire          pv;
    bf_power_est #(.ACCW(ACCW), .PW(PW)) u_p (
        .clk(clk), .rst_n(rst_n),
        .in_valid(acc_valid), .acc_re(acc_re), .acc_im(acc_im),
        .out_valid(pv), .power(pw)
    );

    (* ram_style = "block" *)      reg [PW-1:0] p_mem [0:B*NC-1];
    (* ram_style = "distributed" *) reg [PW-1:0] colsum [0:NC-1];
    (* ram_style = "distributed" *) reg [MW-1:0] m_row [0:K-1][0:NC-1];
    reg [PW-1:0] rowmax [0:B-1];
    reg          taken [0:B-1];
    reg [LG_B-1:0] users_r [0:K-1];
    reg [LG_B-1:0] users_cur [0:K-1];
    reg [LG_B-1:0] users_posb [0:K-1];
    reg [6:0]      codes_try [0:K-1];
    reg [6:0]      codes_cur [0:K-1];
    reg [6:0]      codes_posb [0:K-1];

    reg [4:0]  st;
    assign dbg_state = st;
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
    reg [LG_B:0]   ui;
    reg [LG_B-1:0] kcnt, bestr;
    reg [PW-1:0]   bestv;
    reg            bestvld;
    reg [1:0]      batch;
    reg [5:0]      ld;
    integer        ii, kk, ka, da, jj;

    wire [6:0] base_c = {batch, 5'b0};
    wire [6:0] rd_col = base_c + {1'b0, ld};

    reg [PW-1:0] prd [0:K-1];
    always @(posedge clk) begin
        for (kk = 0; kk < K; kk = kk + 1)
            prd[kk] <= p_mem[{users_r[kk], rd_col}];
    end

    reg [2:0] cs_k;
    reg [6:0] cs_c, cs_c_d;
    reg       cs_v, cs_iss;
    reg [PW-1:0] cs_prd;
    always @(posedge clk) begin
        cs_prd <= p_mem[{users_r[cs_k], cs_c}];
        cs_c_d <= cs_c;
    end

    reg p_we, m_we, s6_start;
    reg [10:0] p_addr;
    reg [PW-1:0] p_din;
    reg [6:0]  m_col;
    reg [K*MW-1:0] m_din_flat;
    wire s6_done;
    wire [K*4-1:0] s6u;
    wire [K*7-1:0] s6c;
    wire [K*4-1:0] users_in = {users_r[7], users_r[6], users_r[5], users_r[4],
                               users_r[3], users_r[2], users_r[1], users_r[0]};

    bf_s6_select u_s6 (
        .clk(clk), .rst_n(rst_n), .start(s6_start),
        .users_in(users_in), .alpha2q(alpha2q),
        .p_we(p_we), .p_addr(p_addr), .p_din(p_din),
        .m_we(m_we), .m_col(m_col), .m_din_flat(m_din_flat),
        .users_flat(s6u), .codes_flat(s6c),
        .busy(), .done(s6_done)
    );

    reg dstart;
    wire [MW-1:0] dmet [0:K-1][0:NDIV-1];
    wire          ddone [0:K-1][0:NDIV-1];
    reg [PW-1:0]  dsig  [0:K-1][0:NDIV-1];
    reg [PW-1:0]  dleak [0:K-1][0:NDIV-1];
    genvar gk, gd;
    generate
        for (gk = 0; gk < K; gk = gk + 1) begin : G_U
            for (gd = 0; gd < NDIV; gd = gd + 1) begin : G_D
                bf_slnr_div u_d (
                    .clk(clk), .rst_n(rst_n), .start(dstart),
                    .signal(dsig[gk][gd]), .leakage(dleak[gk][gd]),
                    .noise(noise_q),
                    .metric(dmet[gk][gd]), .busy(), .done(ddone[gk][gd])
                );
            end
        end
    endgenerate

    reg alldone;
    always @* begin
        alldone = 1'b1;
        for (ka = 0; ka < K; ka = ka + 1)
            for (da = 0; da < NDIV; da = da + 1)
                alldone = alldone & ddone[ka][da];
    end

    always @(posedge clk) begin
        if (p_we) p_mem[p_addr] <= p_din;
        if (m_we) begin
            for (kk = 0; kk < K; kk = kk + 1)
                m_row[kk][m_col] <= m_din_flat[kk*MW +: MW];
        end
    end

    reg [MW-1:0] md [0:K-1];
    reg [SW-1:0] prod_try, prod_cur, prod_posb;
    reg [SW-1:0] mul_acc, mul_a;
    reg [24:0]   mul_b;
    reg [4:0]    mbit;
    reg [2:0]    si;
    reg [2:0]    spos;
    reg [4:0]    cand;
    reg          first_asg;

    wire [3:0] cand_u = cand[3:0];
    wire cand_hit = (users_cur[0] == cand_u) || (users_cur[1] == cand_u) ||
                    (users_cur[2] == cand_u) || (users_cur[3] == cand_u) ||
                    (users_cur[4] == cand_u) || (users_cur[5] == cand_u) ||
                    (users_cur[6] == cand_u) || (users_cur[7] == cand_u);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            st <= ST_IDLE; busy <= 0; done <= 0;
            pv_cnt <= 0;
            dstart <= 0; p_we <= 0; m_we <= 0; s6_start <= 0;
            batch <= 0; ld <= 0;
            cs_k <= 0; cs_c <= 0; cs_v <= 0; cs_iss <= 0;
            first_asg <= 0; spos <= 0; cand <= 0; si <= 0; mbit <= 0;
        end else begin
            done <= 1'b0;
            dstart <= 1'b0;
            p_we <= 1'b0;
            m_we <= 1'b0;
            s6_start <= 1'b0;
            case (st)
                ST_IDLE: if (start) begin
                    busy <= 1; pv_cnt <= 0; first_asg <= 1'b1;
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
                        users_r[kcnt] <= bestr;
                        taken[bestr] <= 1'b1;
                        bestv <= 0; bestvld <= 0; ui <= 0;
                        if (kcnt == K-1) begin
                            st <= ST_COLSUM;
                            for (ii = 0; ii < NC; ii = ii + 1) colsum[ii] <= 0;
                            cs_k <= 0; cs_c <= 0; cs_v <= 0; cs_iss <= 1'b1;
                        end else kcnt <= kcnt + 1'b1;
                    end
                end
                ST_COLSUM: begin
                    if (cs_v)
                        colsum[cs_c_d] <= colsum[cs_c_d] + cs_prd;
                    if (cs_iss) begin
                        if (cs_c == NC-1) begin
                            cs_c <= 0;
                            if (cs_k == K-1) cs_iss <= 1'b0;
                            else cs_k <= cs_k + 1'b1;
                        end else cs_c <= cs_c + 1'b1;
                        cs_v <= 1'b1;
                    end else begin
                        cs_v <= 1'b0;
                        batch <= 0; ld <= 0;
                        st <= ST_LOAD;
                    end
                end
                ST_LOAD: begin
                    if (ld >= 1 && ld <= NDIV) begin
                        for (kk = 0; kk < K; kk = kk + 1) begin
                            dsig[kk][ld-1] <= prd[kk];
                            dleak[kk][ld-1] <= (colsum[base_c + (ld-1)] >= prd[kk]) ?
                                (colsum[base_c + (ld-1)] - prd[kk]) : {PW{1'b0}};
                        end
                    end
                    if (ld == NDIV) begin
                        dstart <= 1'b1;
                        ld <= 0;
                        st <= ST_DIV;
                    end else ld <= ld + 1'b1;
                end
                ST_DIV: if (alldone) begin
                    ld <= 0;
                    st <= ST_WR;
                end
                ST_WR: begin
                    m_we <= 1'b1;
                    m_col <= base_c + {1'b0, ld};
                    for (kk = 0; kk < K; kk = kk + 1)
                        m_din_flat[kk*MW +: MW] <= dmet[kk][ld];
                    if (ld == NDIV-1) begin
                        ld <= 0;
                        if (batch == NBAT-1) begin
                            s6_start <= 1'b1;
                            st <= ST_S6W;
                        end else begin
                            batch <= batch + 1'b1;
                            st <= ST_LOAD;
                        end
                    end else ld <= ld + 1'b1;
                end
                ST_S6W: if (s6_done) begin
                    for (kk = 0; kk < K; kk = kk + 1)
                        codes_try[kk] <= s6c[kk*7 +: 7];
                    st <= ST_SCORE;
                end
                ST_SCORE: begin
                    for (kk = 0; kk < K; kk = kk + 1)
                        md[kk] <= m_row[kk][codes_try[kk]];
                    si <= 0;
                    st <= ST_MULSETUP;
                end
                ST_MULSETUP: begin
                    if (si == 0) begin
                        prod_try <= {{(SW-25){1'b0}}, 25'd65536} +
                                    {{(SW-MW){1'b0}}, md[0]};
                        si <= 1;
                        st <= (K == 1) ? ST_EVAL : ST_MULSETUP;
                    end else begin
                        mul_acc <= 0;
                        mul_a <= prod_try;
                        mul_b <= 25'd65536 + {{(25-MW){1'b0}}, md[si]};
                        mbit <= 0;
                        st <= ST_MUL;
                    end
                end
                ST_MUL: begin
                    if (mul_b[0]) mul_acc <= mul_acc + mul_a;
                    mul_a <= {mul_a[SW-2:0], 1'b0};
                    mul_b <= {1'b0, mul_b[24:1]};
                    if (mbit == 24) st <= ST_MULWB;
                    else mbit <= mbit + 1'b1;
                end
                ST_MULWB: begin
                    prod_try <= mul_acc;
                    if (si == K-1) st <= ST_EVAL;
                    else begin
                        si <= si + 1'b1;
                        st <= ST_MULSETUP;
                    end
                end
                ST_EVAL: begin
                    if (first_asg) begin
                        prod_cur <= prod_try;
                        prod_posb <= prod_try;
                        for (jj = 0; jj < K; jj = jj + 1) begin
                            users_cur[jj] <= users_r[jj];
                            users_posb[jj] <= users_r[jj];
                            codes_cur[jj] <= codes_try[jj];
                            codes_posb[jj] <= codes_try[jj];
                        end
                        first_asg <= 1'b0;
                        spos <= 0;
                        cand <= 0;
                        st <= (SWAP_PASS == 0) ? ST_DONE : ST_PICK;
                    end else begin
                        if (prod_try > prod_posb) begin
                            prod_posb <= prod_try;
                            for (jj = 0; jj < K; jj = jj + 1) begin
                                users_posb[jj] <= users_r[jj];
                                codes_posb[jj] <= codes_try[jj];
                            end
                        end
                        st <= ST_PICK;
                    end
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
                    end else if (cand_hit) begin
                        cand <= cand + 1'b1;
                    end else begin
                        for (jj = 0; jj < K; jj = jj + 1)
                            users_r[jj] <= (jj[2:0] == spos) ? cand_u : users_cur[jj];
                        cand <= cand + 1'b1;
                        for (ii = 0; ii < NC; ii = ii + 1) colsum[ii] <= 0;
                        cs_k <= 0; cs_c <= 0; cs_v <= 0; cs_iss <= 1'b1;
                        st <= ST_COLSUM;
                    end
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
