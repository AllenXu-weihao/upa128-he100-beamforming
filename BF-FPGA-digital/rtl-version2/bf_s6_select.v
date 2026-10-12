`timescale 1ns / 1ps
`include "bf_params.vh"
// Greedy assign_codes, column-major argmax (Python order='F').
// Swap lives in bf_s2_kernel (v2), not here.
// Column-broadcast metric write: one cycle writes all K rows of one code.
module bf_s6_select #(
    parameter B    = `BF_B,
    parameter NC   = `BF_NC,
    parameter K    = `BF_K,
    parameter PW   = `BF_PW,
    parameter MW   = `BF_MW,
    parameter Q    = `BF_Q
)(
    input  wire              clk,
    input  wire              rst_n,
    input  wire              start,
    input  wire [K*4-1:0]    users_in,
    input  wire [31:0]       alpha2q,
    input  wire              p_we,
    input  wire [10:0]       p_addr,
    input  wire [PW-1:0]     p_din,
    input  wire              m_we,
    input  wire [6:0]        m_col,
    input  wire [K*MW-1:0]   m_din_flat,
    output wire [K*4-1:0]    users_flat,
    output wire [K*7-1:0]    codes_flat,
    output reg               busy,
    output reg               done
);
    localparam UW = 4;
    localparam CW = 7;
    localparam AW_P = 11;
    localparam LG_NC = 7;

    (* ram_style = "block" *)       reg [PW-1:0] p_mem [0:B*NC-1];
    (* ram_style = "distributed" *)  reg [MW-1:0] m_row [0:K-1][0:NC-1];
    integer wi;
    always @(posedge clk) begin
        if (p_we) p_mem[p_addr] <= p_din;
        if (m_we) begin
            for (wi = 0; wi < K; wi = wi + 1)
                m_row[wi][m_col] <= m_din_flat[wi*MW +: MW];
        end
    end

    localparam S_IDLE=0, S_GINIT=1, S_SCAN=2, S_APPLY=3, S_PROD=4,
               S_PROD2=5, S_BLOCK=6, S_CHK=7, S_DONE=8;
    reg [3:0]        state;
    reg [UW-1:0]     t;
    reg [CW-1:0]     scol;
    reg [1:0]        sc_ph;
    reg [UW-1:0]     users_r [0:K-1];
    reg [CW-1:0]     codes_r [0:K-1];
    reg [K-1:0]      open_r;
    reg [NC-1:0]     used, avail;
    reg [MW-1:0]     bestv;
    reg              best_vld;
    reg [UW-1:0]     bestrow;
    reg [CW-1:0]     bestcol;
    reg              rescan;
    reg [PW-1:0]     psel;
    reg [2*PW-1:0]   prod;
    integer i;

    wire [AW_P-1:0] ur_base = {{(AW_P-UW){1'b0}}, users_r[bestrow]} << LG_NC;
    wire [AW_P-1:0] praddr  = (state == S_BLOCK) ? (ur_base | scol) : (ur_base | bestcol);
    reg  [PW-1:0]   p_rd;
    reg  [CW-1:0]   bcol;
    always @(posedge clk) begin
        p_rd <= p_mem[praddr];
        if (state == S_BLOCK) bcol <= scol;
    end
    reg bl_skip, bl_last;

    wire [MW-1:0] mcol [0:K-1];
    genvar gm;
    generate
        for (gm = 0; gm < K; gm = gm + 1) begin : G_MCOL
            assign mcol[gm] = m_row[gm][scol];
        end
    endgenerate
    reg [MW-1:0] mcol_r [0:K-1];

    function [MW+UW:0] rowmax2;
        input va; input [MW-1:0] a; input [UW-1:0] ar;
        input vb; input [MW-1:0] b; input [UW-1:0] br;
        begin
            if (va && vb) begin
                if (a >= b) rowmax2 = {1'b1, ar, a};
                else        rowmax2 = {1'b1, br, b};
            end else if (va) rowmax2 = {1'b1, ar, a};
            else if (vb)     rowmax2 = {1'b1, br, b};
            else             rowmax2 = {1'b0, {UW{1'b0}}, {MW{1'b0}}};
        end
    endfunction

    wire [MW+UW:0] n1a = rowmax2(open_r[0], mcol_r[0], 0, open_r[1], mcol_r[1], 1);
    wire [MW+UW:0] n1b = rowmax2(open_r[2], mcol_r[2], 2, open_r[3], mcol_r[3], 3);
    wire [MW+UW:0] n1c = rowmax2(open_r[4], mcol_r[4], 4, open_r[5], mcol_r[5], 5);
    wire [MW+UW:0] n1d = rowmax2(open_r[6], mcol_r[6], 6, open_r[7], mcol_r[7], 7);
    reg [MW+UW:0] p1a, p1b, p1c, p1d;
    wire [MW+UW:0] n2a = rowmax2(p1a[MW+UW], p1a[MW-1:0], p1a[MW+UW-1:MW],
                                 p1b[MW+UW], p1b[MW-1:0], p1b[MW+UW-1:MW]);
    wire [MW+UW:0] n2b = rowmax2(p1c[MW+UW], p1c[MW-1:0], p1c[MW+UW-1:MW],
                                 p1d[MW+UW], p1d[MW-1:0], p1d[MW+UW-1:MW]);
    reg [MW+UW:0] p2a, p2b;
    wire [MW+UW:0] n3  = rowmax2(p2a[MW+UW], p2a[MW-1:0], p2a[MW+UW-1:MW],
                                 p2b[MW+UW], p2b[MW-1:0], p2b[MW+UW-1:MW]);
    wire           c_vld = n3[MW+UW];
    wire [UW-1:0]  c_row = n3[MW+UW-1:MW];
    wire [MW-1:0]  c_val = n3[MW-1:0];

    always @(posedge clk) begin
        p1a <= n1a; p1b <= n1b; p1c <= n1c; p1d <= n1d;
        p2a <= n2a; p2b <= n2b;
    end

    reg [CW-1:0] scol_cmp;
    always @(posedge clk) begin
        if (state == S_SCAN && sc_ph == 2'd0) scol_cmp <= scol;
    end

    wire [2*PW-1:0] lhs_blk = {{(PW-Q){1'b0}}, p_rd, {Q{1'b0}}};

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= S_IDLE; busy <= 0; done <= 0;
            t <= 0; scol <= 0; sc_ph <= 0;
            open_r <= 0; used <= 0; avail <= 0;
            bestv <= 0; best_vld <= 0; bestrow <= 0; bestcol <= 0; rescan <= 0;
            psel <= 0; prod <= 0; bl_skip <= 0; bl_last <= 0; scol_cmp <= 0;
            for (i = 0; i < K; i = i + 1) begin
                users_r[i] <= 0; codes_r[i] <= 0; mcol_r[i] <= 0;
            end
        end else begin
            done <= 1'b0;
            case (state)
                S_IDLE: if (start) begin
                    busy <= 1; open_r <= {K{1'b1}}; used <= 0; avail <= {NC{1'b1}};
                    t <= 0; scol <= 0; sc_ph <= 0; bestv <= 0; best_vld <= 0; rescan <= 0;
                    for (i = 0; i < K; i = i + 1) begin
                        users_r[i] <= users_in[i*4 +: 4];
                        codes_r[i] <= 0;
                    end
                    state <= S_GINIT;
                end
                S_GINIT: begin scol <= 0; sc_ph <= 0; state <= S_SCAN; end
                S_SCAN: begin
                    if (sc_ph == 2'd0) begin
                        for (i = 0; i < K; i = i + 1) mcol_r[i] <= mcol[i];
                        sc_ph <= 2'd1;
                    end else if (sc_ph == 2'd1) sc_ph <= 2'd2;
                    else if (sc_ph == 2'd2) sc_ph <= 2'd3;
                    else begin
                        if (avail[scol_cmp] && c_vld) begin
                            if (!best_vld || c_val > bestv) begin
                                bestv <= c_val; bestrow <= c_row;
                                bestcol <= scol_cmp; best_vld <= 1'b1;
                            end
                        end
                        sc_ph <= 2'd0;
                        if (scol == NC-1) begin
                            scol <= 0;
                            if (best_vld) state <= S_APPLY;
                            else if (!rescan) begin
                                avail <= (used == {NC{1'b1}}) ? {NC{1'b1}} : ~used;
                                rescan <= 1'b1; state <= S_SCAN;
                            end else begin
                                bestrow <= 0; bestcol <= 0;
                                for (i = 0; i < K; i = i + 1)
                                    if (open_r[i] && bestrow == 0) bestrow <= i[UW-1:0];
                                state <= S_APPLY;
                            end
                        end else scol <= scol + 1'b1;
                    end
                end
                S_APPLY: begin
                    codes_r[bestrow] <= bestcol;
                    open_r[bestrow] <= 1'b0;
                    used[bestcol] <= 1'b1;
                    avail[bestcol] <= 1'b0;
                    state <= S_PROD;
                end
                S_PROD: begin psel <= p_rd; state <= S_PROD2; end
                S_PROD2: begin
                    prod <= {{(2*PW-32){1'b0}}, alpha2q} * psel;
                    scol <= 0; bl_skip <= 1; bl_last <= 0;
                    state <= S_BLOCK;
                end
                S_BLOCK: begin
                    if (!bl_skip) begin
                        if (psel != {PW{1'b0}} && (lhs_blk >= prod))
                            avail[bcol] <= 1'b0;
                    end
                    bl_skip <= 1'b0;
                    if (bl_last) begin
                        bl_last <= 0; bl_skip <= 1; scol <= 0; state <= S_CHK;
                    end else begin
                        if (scol == NC-1) bl_last <= 1'b1;
                        else scol <= scol + 1'b1;
                    end
                end
                S_CHK: begin
                    if (avail == {NC{1'b0}} && open_r != {K{1'b0}})
                        avail <= (used == {NC{1'b1}}) ? {NC{1'b1}} : ~used;
                    bestv <= 0; best_vld <= 0; rescan <= 0;
                    if (t == K-1) state <= S_DONE;
                    else begin t <= t + 1'b1; state <= S_SCAN; end
                end
                S_DONE: begin busy <= 0; done <= 1; state <= S_IDLE; end
                default: state <= S_IDLE;
            endcase
        end
    end

    genvar g;
    generate
        for (g = 0; g < K; g = g + 1) begin : G_OUT
            assign users_flat[g*4 +: 4] = users_r[g];
            assign codes_flat[g*7 +: 7] = codes_r[g];
        end
    endgenerate
endmodule
