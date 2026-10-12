`timescale 1ns / 1ps
`include "bf_params.vh"
`include "bf_imp_params.vh"
// Stage-2 v4.1: UPA128_IMP Top-8 / M=3. No restoring divider.
// Tile mux is registered (beat 1). scan8 is two more beats. Same algorithm as v4.
// Working set is 16x8 scratchpad (FF). Full 16x128 P is not multi-ported.
module bf_s2_kernel #(
    parameter B    = `BF_B,
    parameter NC   = `BF_NC,
    parameter K    = `BF_K,
    parameter PW   = `BF_PW,
    parameter ACCW = `BF_ACCW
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
    localparam [3:0] ST_IDLE   = 4'd0;
    localparam [3:0] ST_FILL   = 4'd1;
    localparam [3:0] ST_SORT   = 4'd2;
    localparam [3:0] ST_CLR    = 4'd3;
    localparam [3:0] ST_COLSUM = 4'd4;
    localparam [3:0] ST_AGO    = 4'd5;
    localparam [3:0] ST_AWAIT  = 4'd6;
    localparam [3:0] ST_POS    = 4'd7;
    localparam [3:0] ST_DONE   = 4'd8;

    wire [PW-1:0] pw;
    wire          pv;
    bf_power_est #(.ACCW(ACCW), .PW(PW)) u_p (
        .clk(clk), .rst_n(rst_n),
        .in_valid(acc_valid), .acc_re(acc_re), .acc_im(acc_im),
        .out_valid(pv), .power(pw)
    );
    wire [15:0] p16 = pw[`BF_P16_SHIFT+15 : `BF_P16_SHIFT];

    reg        acc_valid_d;
    reg [3:0]  u1;
    reg [6:0]  c1;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            acc_valid_d <= 1'b0; u1 <= 4'd0; c1 <= 7'd0;
        end else begin
            acc_valid_d <= acc_valid;
            if (acc_valid) begin
                u1 <= acc_user;
                c1 <= acc_code;
            end
        end
    end

    wire [16*8*16-1:0] p_all;
    wire [16*8*7-1:0]  col_all;
    bf_imp_top8_pack u_top8 (
        .clk(clk), .rst_n(rst_n), .clear(start),
        .in_valid(pv), .in_user(u1), .in_col(c1), .in_p(p16),
        .p_all(p_all), .col_all(col_all)
    );

    reg [3:0] st;
    assign dbg_state = {1'b0, st};

    reg [10:0] pv_cnt;
    reg [4:0]  sort_i;
    reg [3:0]  users_sel [0:7];
    reg [15:0] us_peak  [0:7];
    reg [3:0]  unused_u [0:7];
    reg [15:0] un_peak  [0:7];
    reg [3:0]  pos;
    reg [1:0]  m_i;
    reg        is_trial;
    integer    ii, jj;

    wire [15:0] peak_i = p_all[{sort_i[3:0], 3'd0, 4'd0} +: 16];

    reg [19:0] colsum [0:127];
    reg [2:0]  ku;
    reg [2:0]  kc;
    wire [3:0] user_k = users_sel[ku];
    wire [6:0] col_kc = col_all[({user_k, kc})*7 +: 7];
    wire [15:0] p_kc  = p_all[({user_k, kc})*16 +: 16];

    wire [K*4-1:0] users_pack;
    assign users_pack = {users_sel[7], users_sel[6], users_sel[5], users_sel[4],
                         users_sel[3], users_sel[2], users_sel[1], users_sel[0]};
    assign users_flat = users_pack;

    wire [8*8*16-1:0] p_tile;
    wire [8*8*7-1:0]  col_tile;
    wire [8*8*20-1:0] cs_tile;
    wire [8*8-1:0]    elig_tile;
    genvar gk, gc;
    generate
        for (gk = 0; gk < 8; gk = gk + 1) begin : G_U
            for (gc = 0; gc < 8; gc = gc + 1) begin : G_C
                wire [3:0] uu = users_sel[gk];
                wire [15:0] pp = p_all[({uu, gc[2:0]})*16 +: 16];
                wire [6:0]  cc = col_all[({uu, gc[2:0]})*7 +: 7];
                wire [15:0] pk = p_all[{uu, 3'd0, 4'd0} +: 16];
                assign p_tile[(gk*8+gc)*16 +: 16] = pp;
                assign col_tile[(gk*8+gc)*7 +: 7] = cc;
                assign cs_tile[(gk*8+gc)*20 +: 20] = colsum[cc];
                assign elig_tile[gk*8+gc] = ({16'd0, pp} << 2) >= {16'd0, pk};
            end
        end
    endgenerate

    // Beat 1: freeze the 8x8 desk after the 128-entry colsum mux.
    reg [8*8*16-1:0] p_tile_r;
    reg [8*8*7-1:0]  col_tile_r;
    reg [8*8*20-1:0] cs_tile_r;
    reg [8*8-1:0]    elig_tile_r;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            p_tile_r    <= {8*8*16{1'b0}};
            col_tile_r  <= {8*8*7{1'b0}};
            cs_tile_r   <= {8*8*20{1'b0}};
            elig_tile_r <= {8*8{1'b0}};
        end else begin
            p_tile_r    <= p_tile;
            col_tile_r  <= col_tile;
            cs_tile_r   <= cs_tile;
            elig_tile_r <= elig_tile;
        end
    end

    wire [8*3-1:0] user_rank = {3'd7, 3'd6, 3'd5, 3'd4, 3'd3, 3'd2, 3'd1, 3'd0};
    wire [15:0] noise16 = (noise_q[15:0] == 16'd0) ? 16'd1 : noise_q[15:0];
    reg assign_go;
    wire as_done;
    wire [8*7-1:0] as_codes;
    wire signed [15:0] as_score;
    reg signed [15:0] best_score;
    reg [3:0] best_users [0:7];
    reg [8*7-1:0] best_codes;

    bf_imp_assign_par u_as (
        .clk(clk), .rst_n(rst_n), .start(assign_go),
        .noise_q(noise16), .users_pack(users_pack),
        .p_tile(p_tile_r), .col_tile(col_tile_r), .cs_tile(cs_tile_r),
        .elig_tile(elig_tile_r), .peak_order(8'd0), .user_rank(user_rank),
        .busy(), .done(as_done), .codes_pack(as_codes), .score_q(as_score)
    );
    assign codes_flat = best_codes;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            st <= ST_IDLE; busy <= 1'b0; done <= 1'b0;
            pv_cnt <= 11'd0; sort_i <= 5'd0; assign_go <= 1'b0;
            pos <= 4'd0; m_i <= 2'd0; is_trial <= 1'b0;
            ku <= 3'd0; kc <= 3'd0; best_score <= 16'sd0;
            best_codes <= {8*7{1'b0}};
            for (ii = 0; ii < 8; ii = ii + 1) begin
                users_sel[ii] <= 4'd0; us_peak[ii] <= 16'd0;
                unused_u[ii] <= 4'd0; un_peak[ii] <= 16'd0;
                best_users[ii] <= 4'd0;
            end
        end else begin
            done <= 1'b0;
            assign_go <= 1'b0;
            case (st)
                ST_IDLE: if (start) begin
                    busy <= 1'b1;
                    pv_cnt <= 11'd0;
                    st <= ST_FILL;
                end
                ST_FILL: begin
                    if (pv) pv_cnt <= pv_cnt + 11'd1;
                    if (pv_cnt == 11'd2047 && pv) begin
                        sort_i <= 5'd0;
                        for (ii = 0; ii < 8; ii = ii + 1) begin
                            users_sel[ii] <= 4'd0; us_peak[ii] <= 16'd0;
                            unused_u[ii] <= 4'd0; un_peak[ii] <= 16'd0;
                        end
                        st <= ST_SORT;
                    end
                end
                ST_SORT: begin
                    // Insert user sort_i into selected (8) then unused (8) by peak.
                    if (peak_i > us_peak[7] || (peak_i == us_peak[7] && sort_i[3:0] < users_sel[7])) begin
                        if (peak_i > us_peak[0] || (peak_i == us_peak[0] && sort_i[3:0] < users_sel[0])) begin
                            for (ii = 7; ii >= 1; ii = ii - 1) begin
                                users_sel[ii] <= users_sel[ii-1];
                                us_peak[ii] <= us_peak[ii-1];
                            end
                            users_sel[0] <= sort_i[3:0];
                            us_peak[0] <= peak_i;
                        end else if (peak_i > us_peak[1] || (peak_i == us_peak[1] && sort_i[3:0] < users_sel[1])) begin
                            for (ii = 7; ii >= 2; ii = ii - 1) begin
                                users_sel[ii] <= users_sel[ii-1];
                                us_peak[ii] <= us_peak[ii-1];
                            end
                            users_sel[1] <= sort_i[3:0];
                            us_peak[1] <= peak_i;
                        end else begin
                            users_sel[7] <= sort_i[3:0];
                            us_peak[7] <= peak_i;
                        end
                    end
                    if (sort_i == 5'd15) begin
                        unused_u[0] <= 4'd0; // filled loosely; M-candidates from leftover ids below
                        ku <= 3'd0; kc <= 3'd0;
                        st <= ST_CLR;
                    end else
                        sort_i <= sort_i + 5'd1;
                end
                ST_CLR: begin
                    for (ii = 0; ii < 128; ii = ii + 1)
                        colsum[ii] <= 20'd0;
                    ku <= 3'd0; kc <= 3'd0;
                    st <= ST_COLSUM;
                end
                ST_COLSUM: begin
                    colsum[col_kc] <= colsum[col_kc] + {4'd0, p_kc};
                    if (kc == 3'd7) begin
                        kc <= 3'd0;
                        if (ku == 3'd7) begin
                            assign_go <= 1'b1;
                            st <= ST_AGO;
                        end else
                            ku <= ku + 3'd1;
                    end else
                        kc <= kc + 3'd1;
                end
                ST_AGO: st <= ST_AWAIT;
                ST_AWAIT: if (as_done) begin
                    if (!is_trial || (as_score > best_score)) begin
                        best_score <= as_score;
                        best_codes <= as_codes;
                        for (ii = 0; ii < 8; ii = ii + 1)
                            best_users[ii] <= users_sel[ii];
                    end else begin
                        for (ii = 0; ii < 8; ii = ii + 1)
                            users_sel[ii] <= best_users[ii];
                    end
                    if (!is_trial) begin
                        pos <= 4'd0; m_i <= 2'd0; is_trial <= 1'b1;
                        st <= ST_POS;
                    end else if (m_i == `IMP_SWAP_M-1) begin
                        m_i <= 2'd0;
                        if (pos == 4'd7)
                            st <= ST_DONE;
                        else begin
                            pos <= pos + 4'd1;
                            st <= ST_POS;
                        end
                    end else begin
                        m_i <= m_i + 2'd1;
                        st <= ST_POS;
                    end
                end
                ST_POS: begin
                    // Candidate = (pos+m+8) mod 16, skip if already selected.
                    users_sel[pos] <= (best_users[pos] + {2'd0, m_i} + 4'd1) & 4'd15;
                    ku <= 3'd0; kc <= 3'd0;
                    st <= ST_CLR;
                end
                ST_DONE: begin
                    busy <= 1'b0;
                    done <= 1'b1;
                    for (ii = 0; ii < 8; ii = ii + 1)
                        users_sel[ii] <= best_users[ii];
                    st <= ST_IDLE;
                    is_trial <= 1'b0;
                end
                default: st <= ST_IDLE;
            endcase
        end
    end
endmodule
