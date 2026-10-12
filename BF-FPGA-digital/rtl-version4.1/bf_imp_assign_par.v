`timescale 1ns / 1ps
`include "bf_imp_params.vh"
// Bit-true Top-8 assignment. Tile is already registered in s2_kernel.
// scan8 is two cycles; ST_ISSUE / ST_PIPE / ST_TAKE wait that latency.
// 8 greedy picks stay serial because alpha/used updates the mask.
module bf_imp_assign_par (
    input  wire                 clk,
    input  wire                 rst_n,
    input  wire                 start,
    input  wire [15:0]          noise_q,
    input  wire [8*4-1:0]       users_pack,
    input  wire [8*8*16-1:0]    p_tile,    // [user][cursor]
    input  wire [8*8*7-1:0]     col_tile,
    input  wire [8*8*20-1:0]    cs_tile,
    input  wire [8*8-1:0]       elig_tile,
    input  wire [7:0]           peak_order, // unused, keep port
    input  wire [8*3-1:0]       user_rank,  // peak-descending row ids, 8 x 3-bit
    output reg                  busy,
    output reg                  done,
    output reg  [8*7-1:0]       codes_pack,
    output reg  signed [15:0]   score_q
);
    localparam ST_IDLE   = 3'd0;
    localparam ST_ISSUE  = 3'd1; // ur stable: scan8 beat A
    localparam ST_PIPE   = 3'd2; // scan8 beat B
    localparam ST_TAKE   = 3'd3; // registered winner vs keep
    localparam ST_COMMIT = 3'd4;
    localparam ST_SCORE  = 3'd5;
    localparam ST_DONE   = 3'd6;

    reg [2:0] st;
    reg [2:0] pick_i;
    reg [2:0] ur; // which ranked open user
    reg [7:0] open_user;
    reg [127:0] available;
    reg [6:0] code_r [0:7];
    reg [15:0] num_r [0:7];
    reg [19:0] den_r [0:7];
    reg        have_best;
    reg [15:0] best_n;
    reg [19:0] best_d;
    reg [2:0]  best_row;
    reg [6:0]  best_col;
    reg [9:0]  best_lin;
    integer k;

    wire [2:0] row = user_rank[ur*3 +: 3];
    wire [8*16-1:0] p_row  = p_tile[row*8*16 +: 8*16];
    wire [8*20-1:0] cs_row = cs_tile[row*8*20 +: 8*20];
    wire [8*7-1:0]  col_row = col_tile[row*8*7 +: 8*7];
    wire [7:0]      elig_row = elig_tile[row*8 +: 8];
    wire [6:0] col_k [0:7];
    wire [7:0] avail_row;
    genvar g;
    generate
        for (g = 0; g < 8; g = g + 1) begin : G_AV
            assign col_k[g] = col_row[g*7 +: 7];
            assign avail_row[g] = available[col_k[g]] & open_user[row];
        end
    endgenerate

    wire found_u;
    wire [2:0] widx;
    wire [6:0] wcol;
    wire [15:0] wn;
    wire [19:0] wd;
    wire [9:0] wlin;
    bf_imp_scan8 u_scan (
        .clk(clk), .rst_n(rst_n),
        .p_pack(p_row), .cs_pack(cs_row), .col_pack(col_row),
        .avail(avail_row), .elig(elig_row), .noise_q(noise_q),
        .have_best(have_best), .best_n(best_n), .best_d(best_d[15:0]),
        .row(row), .found(found_u), .win_idx(widx), .win_col(wcol),
        .win_n(wn), .win_d(wd), .win_linear(wlin)
    );

    wire signed [1:0] cmp_keep;
    bf_imp_frac_cmp u_keep (
        .a(wn), .b(wd[15:0]), .c(best_n), .d(best_d[15:0]), .cmp(cmp_keep)
    );

    wire [19:0] log_n = {4'd0, num_r[pick_i]} + den_r[pick_i];
    wire signed [15:0] ln, ld;
    bf_imp_log2 u_ln (.x(log_n), .y(ln));
    bf_imp_log2 u_ld (.x(den_r[pick_i]), .y(ld));

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            st <= ST_IDLE; busy <= 1'b0; done <= 1'b0;
            pick_i <= 3'd0; ur <= 3'd0; have_best <= 1'b0;
            best_n <= 16'd0; best_d <= 20'd1; score_q <= 16'sd0;
            codes_pack <= {8*7{1'b0}};
            open_user <= 8'hFF; available <= {128{1'b1}};
            best_row <= 3'd0; best_col <= 7'd0; best_lin <= 10'd0;
            for (k = 0; k < 8; k = k + 1) begin
                code_r[k] <= 7'd0;
                num_r[k]  <= 16'd0;
                den_r[k]  <= 20'd1;
            end
        end else begin
            done <= 1'b0;
            case (st)
                ST_IDLE: if (start) begin
                    busy <= 1'b1;
                    pick_i <= 3'd0; ur <= 3'd0;
                    open_user <= 8'hFF;
                    available <= {128{1'b1}};
                    have_best <= 1'b0;
                    best_n <= 16'd0; best_d <= 20'd1;
                    score_q <= 16'sd0;
                    st <= ST_ISSUE;
                end
                ST_ISSUE: st <= ST_PIPE;
                ST_PIPE:  st <= ST_TAKE;
                ST_TAKE: begin
                    if (found_u && (!have_best || cmp_keep > 0 ||
                        (cmp_keep == 0 && wlin < best_lin))) begin
                        have_best <= 1'b1;
                        best_n <= wn; best_d <= wd;
                        best_row <= row; best_col <= wcol; best_lin <= wlin;
                    end
                    if (ur == 3'd7) st <= ST_COMMIT;
                    else begin
                        ur <= ur + 3'd1;
                        st <= ST_ISSUE;
                    end
                end
                ST_COMMIT: begin
                    code_r[best_row] <= best_col;
                    num_r[best_row] <= best_n;
                    den_r[best_row] <= best_d;
                    open_user[best_row] <= 1'b0;
                    available[best_col] <= 1'b0;
                    have_best <= 1'b0;
                    best_n <= 16'd0; best_d <= 20'd1;
                    ur <= 3'd0;
                    if (pick_i == 3'd7) begin
                        pick_i <= 3'd0;
                        st <= ST_SCORE;
                    end else begin
                        pick_i <= pick_i + 3'd1;
                        st <= ST_ISSUE;
                    end
                end
                ST_SCORE: begin
                    score_q <= score_q + (ln - ld);
                    if (pick_i == 3'd7) st <= ST_DONE;
                    else pick_i <= pick_i + 3'd1;
                end
                ST_DONE: begin
                    busy <= 1'b0; done <= 1'b1;
                    codes_pack <= {code_r[7], code_r[6], code_r[5], code_r[4],
                                   code_r[3], code_r[2], code_r[1], code_r[0]};
                    st <= ST_IDLE;
                end
                default: st <= ST_IDLE;
            endcase
        end
    end
endmodule
