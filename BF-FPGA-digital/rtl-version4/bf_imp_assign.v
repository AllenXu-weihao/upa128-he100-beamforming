`timescale 1ns / 1ps
`include "bf_imp_params.vh"
// Streaming greedy assignment for one K-set.
// One candidate/cycle. No divider. Storage: P and sorted-index BRAMs.
module bf_imp_assign (
    input  wire                         clk,
    input  wire                         rst_n,
    input  wire                         start,
    input  wire [4*`IMP_K-1:0]          users_pack, // 8 x 4-bit user ids
    input  wire [`IMP_PW-1:0]           noise_q,
    output reg                          busy,
    output reg                          done,
    output reg  [7*`IMP_K-1:0]          codes_pack, // 8 x 7-bit columns
    output reg  signed [15:0]           score_q,
    // P[user][col] BRAM
    output reg  [10:0]                  p_addr,
    input  wire [`IMP_PW-1:0]           p_rdata,
    // sorted column index of that user
    output reg  [10:0]                  ord_addr,
    input  wire [6:0]                   ord_rdata,
    // column sum RAM, 128 x COLW
    output reg  [6:0]                   cs_addr,
    output reg                          cs_we,
    output reg  [`IMP_COLW-1:0]         cs_wdata,
    input  wire [`IMP_COLW-1:0]         cs_rdata
);
    localparam ST_IDLE   = 3'd0;
    localparam ST_SCAN   = 3'd1;
    localparam ST_WAIT   = 3'd2;
    localparam ST_CMP    = 3'd3;
    localparam ST_COMMIT = 3'd4;
    localparam ST_SCORE  = 3'd5;
    localparam ST_DONE   = 3'd6;

    reg [2:0] st;
    reg [2:0] assign_i;
    reg [2:0] row_i;
    reg [3:0] cursor;
    reg [3:0] user_r [0:`IMP_K-1];
    reg [6:0] code_r [0:`IMP_K-1];
    reg [`IMP_PW-1:0] num_r [0:`IMP_K-1];
    reg [`IMP_COLW-1:0] den_r [0:`IMP_K-1];
    reg open_user [0:`IMP_K-1];
    reg used_code [0:`IMP_NC-1];
    reg available [0:`IMP_NC-1];
    reg found;
    reg [2:0] best_row;
    reg [6:0] best_col;
    reg [`IMP_PW-1:0] best_n;
    reg [`IMP_COLW-1:0] best_d;
    reg [10:0] best_linear;
    reg [3:0] scan_user;
    reg [6:0] scan_col;
    reg [`IMP_PW-1:0] scan_n;
    reg [`IMP_COLW-1:0] scan_d;
    integer k, c;

    wire signed [1:0] cmp_bound;
    wire signed [1:0] cmp_best;
    wire [`IMP_PW-1:0] den_clip = (cs_rdata + {4'd0, noise_q} > {4'd0, scan_n}) ?
                                  (cs_rdata + {4'd0, noise_q} - {4'd0, scan_n}) : `IMP_COLW'd1;
    wire [`IMP_PW-1:0] den16 = (den_clip > 20'hFFFF) ? 16'hFFFF : den_clip[15:0];

    bf_imp_frac_cmp u_bound (
        .a(scan_n), .b(noise_q), .c(best_n), .d(best_d[15:0]), .cmp(cmp_bound)
    );
    bf_imp_frac_cmp u_best (
        .a(scan_n), .b(den16), .c(best_n), .d(best_d[15:0]), .cmp(cmp_best)
    );

    wire [19:0] log_n = {4'd0, num_r[assign_i]} + den_r[assign_i];
    wire [19:0] log_d = den_r[assign_i];
    wire signed [15:0] log_np;
    wire signed [15:0] log_dp;
    bf_imp_log2 u_ln (.x(log_n), .y(log_np));
    bf_imp_log2 u_ld (.x(log_d), .y(log_dp));

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            st <= ST_IDLE; busy <= 1'b0; done <= 1'b0;
            assign_i <= 3'd0; row_i <= 3'd0; cursor <= 4'd0;
            p_addr <= 11'd0; ord_addr <= 11'd0; cs_addr <= 7'd0;
            cs_we <= 1'b0; cs_wdata <= {`IMP_COLW{1'b0}};
            score_q <= 16'sd0; found <= 1'b0;
            codes_pack <= {7*`IMP_K{1'b0}};
        end else begin
            done <= 1'b0;
            cs_we <= 1'b0;
            case (st)
                ST_IDLE: begin
                    if (start) begin
                        busy <= 1'b1;
                        for (k = 0; k < `IMP_K; k = k + 1) begin
                            user_r[k] <= users_pack[k*4 +: 4];
                            open_user[k] <= 1'b1;
                            code_r[k] <= 7'd0;
                        end
                        for (c = 0; c < `IMP_NC; c = c + 1) begin
                            used_code[c] <= 1'b0;
                            available[c] <= 1'b1;
                        end
                        assign_i <= 3'd0;
                        found <= 1'b0;
                        best_n <= 16'd0;
                        best_d <= 20'd1;
                        score_q <= 16'sd0;
                        st <= ST_SCAN;
                        row_i <= 3'd0;
                        cursor <= 4'd0;
                        scan_user <= users_pack[3:0];
                        ord_addr <= {users_pack[3:0], 7'd0};
                    end
                end
                ST_SCAN: begin
                    scan_col <= ord_rdata;
                    scan_user <= user_r[row_i];
                    p_addr <= {user_r[row_i], ord_rdata};
                    cs_addr <= ord_rdata;
                    st <= ST_WAIT;
                end
                ST_WAIT: st <= ST_CMP;
                ST_CMP: begin
                    scan_n <= p_rdata;
                    scan_d <= den_clip;
                    if (open_user[row_i] && available[scan_col]) begin
                        if (!found || (found && cmp_bound >= 0)) begin
                            if (!found || cmp_best > 0 ||
                                (cmp_best == 0 && {1'b0, row_i} + {1'b0, scan_col, 3'd0} < best_linear)) begin
                                found <= 1'b1;
                                best_row <= row_i;
                                best_col <= scan_col;
                                best_n <= p_rdata;
                                best_d <= den_clip;
                                best_linear <= {1'b0, row_i} + {scan_col, 3'd0};
                            end
                        end
                    end
                    if (found && cmp_bound < 0) begin
                        // ratio bound: skip rest of this user's list
                        cursor <= `IMP_TOP_C;
                    end else
                        cursor <= cursor + 4'd1;

                    if ((found && cmp_bound < 0) || (cursor + 4'd1 >= `IMP_TOP_C)) begin
                        if (row_i == `IMP_K-1) begin
                            st <= ST_COMMIT;
                        end else begin
                            row_i <= row_i + 3'd1;
                            cursor <= 4'd0;
                            ord_addr <= {user_r[row_i+3'd1], 7'd0};
                            st <= ST_SCAN;
                        end
                    end else begin
                        ord_addr <= {user_r[row_i], {3'd0, cursor + 4'd1}};
                        st <= ST_SCAN;
                    end
                end
                ST_COMMIT: begin
                    code_r[best_row] <= best_col;
                    num_r[best_row] <= best_n;
                    den_r[best_row] <= best_d;
                    open_user[best_row] <= 1'b0;
                    used_code[best_col] <= 1'b1;
                    available[best_col] <= 1'b0;
                    found <= 1'b0;
                    best_n <= 16'd0;
                    best_d <= 20'd1;
                    if (assign_i == `IMP_K-1) begin
                        assign_i <= 3'd0;
                        st <= ST_SCORE;
                    end else begin
                        assign_i <= assign_i + 3'd1;
                        row_i <= 3'd0;
                        cursor <= 4'd0;
                        ord_addr <= {user_r[0], 7'd0};
                        st <= ST_SCAN;
                    end
                end
                ST_SCORE: begin
                    score_q <= score_q + (log_np - log_dp);
                    if (assign_i == `IMP_K-1) begin
                        st <= ST_DONE;
                    end else
                        assign_i <= assign_i + 3'd1;
                end
                ST_DONE: begin
                    busy <= 1'b0;
                    done <= 1'b1;
                    codes_pack <= {code_r[7], code_r[6], code_r[5], code_r[4],
                                   code_r[3], code_r[2], code_r[1], code_r[0]};
                    st <= ST_IDLE;
                end
                default: st <= ST_IDLE;
            endcase
        end
    end
endmodule
