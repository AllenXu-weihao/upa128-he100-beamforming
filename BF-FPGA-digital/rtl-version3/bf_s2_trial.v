`timescale 1ns / 1ps
`include "bf_params.vh"
// One COLSUM + DIV + S6 + score trial. Knife 2: K users of one code per COLSUM cycle.
module bf_s2_trial #(
    parameter NC    = `BF_NC,
    parameter K     = `BF_K,
    parameter PW    = `BF_PW,
    parameter MW    = `BF_MW,
    parameter Q     = `BF_Q,
    parameter NDIV  = `BF_NDIV
)(
    input  wire           clk,
    input  wire           rst_n,
    input  wire           start,
    input  wire [K*4-1:0] users_in,
    input  wire [31:0]    alpha2q,
    input  wire [31:0]    noise_q,
    input  wire           p_we,
    input  wire [10:0]    p_addr,
    input  wire [PW-1:0]  p_din,
    output wire [K*4-1:0] users_flat,
    output wire [K*7-1:0] codes_flat,
    output reg  [255:0]   prod,
    output reg            busy,
    output reg            done
);
    localparam NBAT = NC / NDIV;
    localparam SW   = 256;
    localparam [3:0] ST_IDLE=0, ST_ARM=1, ST_COLSUM=2, ST_LOAD=3, ST_DIV=4,
                     ST_WR=5, ST_S6W=6, ST_SCORE=7, ST_MULSETUP=8,
                     ST_MUL=9, ST_MULWB=10, ST_DONE=11;

    (* ram_style = "block" *)      reg [PW-1:0] p_mem [0:`BF_B*NC-1];
    (* ram_style = "distributed" *) reg [PW-1:0] colsum [0:NC-1];
    (* ram_style = "distributed" *) reg [MW-1:0] m_row [0:K-1][0:NC-1];
    reg [3:0] users_r [0:K-1];
    reg [6:0] codes_try [0:K-1];
    reg [3:0] st;
    integer   ii, kk, ka, da;

    always @(posedge clk) begin
        if (p_we) p_mem[p_addr] <= p_din;
    end

    assign users_flat = {users_r[7], users_r[6], users_r[5], users_r[4],
                         users_r[3], users_r[2], users_r[1], users_r[0]};

    reg [1:0] batch;
    reg [5:0] ld;
    wire [6:0] base_c = {batch, 5'b0};
    wire [6:0] rd_col = base_c + {1'b0, ld};
    reg [6:0] cs_c, cs_c_d;
    reg       cs_v, cs_iss;
    wire [6:0] pcol = (st == ST_COLSUM) ? cs_c : rd_col;
    reg [PW-1:0] q [0:K-1];
    always @(posedge clk) begin
        for (kk = 0; kk < K; kk = kk + 1)
            q[kk] <= p_mem[{users_r[kk], pcol}];
        cs_c_d <= cs_c;
    end
    wire [PW+3:0] cs_sum =
        {4'b0, q[0]} + {4'b0, q[1]} + {4'b0, q[2]} + {4'b0, q[3]} +
        {4'b0, q[4]} + {4'b0, q[5]} + {4'b0, q[6]} + {4'b0, q[7]};

    reg m_we, s6_start;
    reg [6:0]  m_col;
    reg [K*MW-1:0] m_din_flat;
    wire s6_done;
    wire [K*7-1:0] s6c;
    wire [K*4-1:0] users_in_s6 = {users_r[7], users_r[6], users_r[5], users_r[4],
                                  users_r[3], users_r[2], users_r[1], users_r[0]};

    bf_s6_select u_s6 (
        .clk(clk), .rst_n(rst_n), .start(s6_start),
        .users_in(users_in_s6), .alpha2q(alpha2q),
        .p_we(p_we), .p_addr(p_addr), .p_din(p_din),
        .m_we(m_we), .m_col(m_col), .m_din_flat(m_din_flat),
        .users_flat(), .codes_flat(s6c),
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
        if (m_we) begin
            for (kk = 0; kk < K; kk = kk + 1)
                m_row[kk][m_col] <= m_din_flat[kk*MW +: MW];
        end
    end

    reg [MW-1:0] md [0:K-1];
    reg [SW-1:0] prod_try, mul_acc, mul_a;
    reg [24:0]   mul_b;
    reg [4:0]    mbit;
    reg [2:0]    si;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            st <= ST_IDLE; busy <= 0; done <= 0; prod <= 0;
            dstart <= 0; m_we <= 0; s6_start <= 0;
            batch <= 0; ld <= 0;
            cs_c <= 0; cs_v <= 0; cs_iss <= 0;
            si <= 0; mbit <= 0;
            for (ii = 0; ii < K; ii = ii + 1) begin
                users_r[ii] <= 0; codes_try[ii] <= 0;
            end
        end else begin
            done <= 1'b0;
            dstart <= 1'b0;
            m_we <= 1'b0;
            s6_start <= 1'b0;
            case (st)
                ST_IDLE: if (start) begin
                    busy <= 1'b1;
                    for (ii = 0; ii < K; ii = ii + 1)
                        users_r[ii] <= users_in[ii*4 +: 4];
                    st <= ST_ARM;
                end
                ST_ARM: begin
                    for (ii = 0; ii < NC; ii = ii + 1) colsum[ii] <= 0;
                    cs_c <= 0; cs_v <= 0; cs_iss <= 1'b1;
                    st <= ST_COLSUM;
                end
                ST_COLSUM: begin
                    if (cs_v)
                        colsum[cs_c_d] <= cs_sum[PW-1:0];
                    if (cs_iss) begin
                        if (cs_c == NC-1) cs_iss <= 1'b0;
                        else cs_c <= cs_c + 1'b1;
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
                            dsig[kk][ld-1] <= q[kk];
                            dleak[kk][ld-1] <= (colsum[base_c + (ld-1)] >= q[kk]) ?
                                (colsum[base_c + (ld-1)] - q[kk]) : {PW{1'b0}};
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
                        st <= ST_MULSETUP;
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
                    if (si == K-1) begin
                        prod <= mul_acc;
                        st <= ST_DONE;
                    end else begin
                        si <= si + 1'b1;
                        st <= ST_MULSETUP;
                    end
                end
                ST_DONE: begin
                    busy <= 1'b0;
                    done <= 1'b1;
                    st <= ST_IDLE;
                end
                default: st <= ST_IDLE;
            endcase
        end
    end

    genvar g;
    generate
        for (g = 0; g < K; g = g + 1) begin : G_CO
            assign codes_flat[g*7 +: 7] = codes_try[g];
        end
    endgenerate
endmodule
