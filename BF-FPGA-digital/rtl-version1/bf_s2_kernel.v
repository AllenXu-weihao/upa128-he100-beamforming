`timescale 1ns / 1ps
`include "bf_params.vh"
// Stage-2 algorithm kernel for OOC @ 100 MHz.
// Parallelism vs archive v2 (NDIV=16, 1 user/batch):
//   NDIV=32, all K=8 selected users in one wave -> 256 restoring dividers.
//   Metric batches = NC/NDIV = 4 (was 64).
// Acc stream: index by acc_user/acc_code (S1 unloads code-batch then user).
module bf_s2_kernel #(
    parameter B     = `BF_B,
    parameter NC    = `BF_NC,
    parameter K     = `BF_K,
    parameter PW    = `BF_PW,
    parameter MW    = `BF_MW,
    parameter Q     = `BF_Q,
    parameter NDIV  = `BF_NDIV,
    parameter ACCW  = `BF_ACCW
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
    output wire [3:0]                 dbg_state
);
    localparam LG_NC = 7;
    localparam LG_B  = 4;
    localparam AW_P  = 11;
    localparam NBAT  = NC / NDIV;
    localparam [3:0] ST_IDLE=0, ST_FILL=1, ST_USER=2, ST_LOAD=3,
                     ST_DIV=4, ST_WR=5, ST_S6=6, ST_S6W=7, ST_DONE=8;

    wire [PW-1:0] pw;
    wire          pv;
    bf_power_est #(.ACCW(ACCW), .PW(PW)) u_p (
        .clk(clk), .rst_n(rst_n),
        .in_valid(acc_valid), .acc_re(acc_re), .acc_im(acc_im),
        .out_valid(pv), .power(pw)
    );

    (* ram_style = "block" *)      reg [PW-1:0] p_mem [0:B*NC-1];
    (* ram_style = "distributed" *) reg [PW-1:0] colsum [0:NC-1];
    reg [PW-1:0] rowmax [0:B-1];
    reg          taken [0:B-1];
    reg [LG_B-1:0] users_r [0:K-1];

    reg [3:0]  st;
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
    integer        ii, kk, dd, ka, da;

    wire [6:0] base_c = {batch, 5'b0};
    wire [6:0] rd_col = base_c + {1'b0, ld};

    reg [PW-1:0] prd [0:K-1];
    always @(posedge clk) begin
        for (kk = 0; kk < K; kk = kk + 1)
            prd[kk] <= p_mem[{users_r[kk], rd_col}];
    end

    reg p_we, m_we, s6_start;
    reg [10:0] p_addr;
    reg [PW-1:0] p_din;
    reg [6:0]  m_col;
    reg [K*MW-1:0] m_din_flat;
    wire s6_done;
    wire [K*4-1:0] s6u, s6c;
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
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            st <= ST_IDLE; busy <= 0; done <= 0;
            pv_cnt <= 0;
            dstart <= 0; p_we <= 0; m_we <= 0; s6_start <= 0;
            batch <= 0; ld <= 0;
        end else begin
            done <= 1'b0;
            dstart <= 1'b0;
            p_we <= 1'b0;
            m_we <= 1'b0;
            s6_start <= 1'b0;
            case (st)
                ST_IDLE: if (start) begin
                    busy <= 1; pv_cnt <= 0;
                    for (ii = 0; ii < NC; ii = ii + 1) colsum[ii] <= 0;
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
                        colsum[c2] <= colsum[c2] + pw;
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
                            batch <= 0; ld <= 0; st <= ST_LOAD;
                        end else kcnt <= kcnt + 1'b1;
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
                ST_S6W: if (s6_done) st <= ST_DONE;
                ST_DONE: begin busy <= 0; done <= 1; st <= ST_IDLE; end
                default: st <= ST_IDLE;
            endcase
        end
    end

    reg [K*4-1:0] uout;
    reg [K*7-1:0] cout;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin uout <= 0; cout <= 0; end
        else if (s6_done) begin uout <= s6u; cout <= s6c; end
    end
    assign users_flat = uout;
    assign codes_flat = cout;
endmodule
