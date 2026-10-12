`timescale 1ns / 1ps
`include "bf_imp_params.vh"
// UPA128_IMP Stage-2 top. Storage first:
//   p_mem   : 2048 x 16 BRAM, addr={user[3:0], col[6:0]}
//   ord_mem : 2048 x 7  BRAM, per-user descending column index
//   colsum  : 128 x 20  LUTRAM, incremental add/sub on a one-user swap
// Datapath: 16x16 cross-product compare, log2 ROM score. No divider.
module bf_imp_s2 (
    input  wire                 clk,
    input  wire                 rst_n,
    input  wire                 start,
    input  wire [`IMP_PW-1:0]   noise_q,
    input  wire                 p_we,
    input  wire [10:0]          p_waddr,
    input  wire [`IMP_PW-1:0]   p_wdata,
    input  wire                 ord_we,
    input  wire [10:0]          ord_waddr,
    input  wire [6:0]           ord_wdata,
    input  wire [4*`IMP_K-1:0]  users0_pack,
    input  wire [4*`IMP_SWAP_M*`IMP_K-1:0] alt_pack,
    output reg                  busy,
    output reg                  done,
    output reg  [4*`IMP_K-1:0]  users_pack,
    output wire [7*`IMP_K-1:0]  codes_pack,
    output reg  signed [15:0]   score_q
);
    localparam ST_IDLE   = 3'd0;
    localparam ST_COLSUM = 3'd1;
    localparam ST_ASSIGN = 3'd2;
    localparam ST_POS    = 3'd3;
    localparam ST_INCR   = 3'd4;
    localparam ST_DONE   = 3'd5;

    (* ram_style = "block" *) reg [`IMP_PW-1:0] p_mem [0:2047];
    (* ram_style = "block" *) reg [6:0]         ord_mem [0:2047];
    (* ram_style = "distributed" *) reg [`IMP_COLW-1:0] colsum [0:`IMP_NC-1];

    reg [2:0] st;
    reg [6:0] cs_i;
    reg [2:0] k_i;
    reg [3:0] pos;
    reg [1:0] m_i;
    reg [6:0] col;
    reg [3:0] old_u, new_u;
    reg       is_trial;
    reg       assign_go;
    reg signed [15:0] best_score;
    reg [4*`IMP_K-1:0] best_users;
    wire as_done;
    wire signed [15:0] as_score;
    wire [7*`IMP_K-1:0] as_codes;
    wire [10:0] p_addr_as, ord_addr_as;
    wire [6:0]  cs_addr_as;
    wire        cs_we_as;
    wire [`IMP_COLW-1:0] cs_wdata_as;
    reg  [`IMP_PW-1:0] p_q, p_new;
    reg  [6:0]         ord_q;
    reg  [`IMP_COLW-1:0] cs_q;
    wire [4:0] alt_idx = pos * `IMP_SWAP_M + {3'd0, m_i};
    wire [10:0] p_raddr = (st == ST_COLSUM) ? {users_pack[k_i*4 +: 4], cs_i} :
                          (st == ST_INCR)   ? {old_u, col} : p_addr_as;

    always @(posedge clk) begin
        if (p_we) p_mem[p_waddr] <= p_wdata;
        p_q   <= p_mem[p_raddr];
        p_new <= p_mem[{new_u, col}];
        if (ord_we) ord_mem[ord_waddr] <= ord_wdata;
        ord_q <= ord_mem[ord_addr_as];
        if (st == ST_COLSUM)
            colsum[cs_i] <= (k_i == 3'd0) ? {4'd0, p_q} : (colsum[cs_i] + {4'd0, p_q});
        else if (st == ST_INCR)
            colsum[col] <= colsum[col] - {4'd0, p_q} + {4'd0, p_new};
        else if (cs_we_as)
            colsum[cs_addr_as] <= cs_wdata_as;
        cs_q <= colsum[cs_addr_as];
    end

    bf_imp_assign u_as (
        .clk(clk), .rst_n(rst_n), .start(assign_go),
        .users_pack(users_pack), .noise_q(noise_q),
        .busy(), .done(as_done),
        .codes_pack(as_codes), .score_q(as_score),
        .p_addr(p_addr_as), .p_rdata(p_q),
        .ord_addr(ord_addr_as), .ord_rdata(ord_q),
        .cs_addr(cs_addr_as), .cs_we(cs_we_as),
        .cs_wdata(cs_wdata_as), .cs_rdata(cs_q)
    );

    assign codes_pack = as_codes;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            st <= ST_IDLE; busy <= 1'b0; done <= 1'b0; assign_go <= 1'b0;
            cs_i <= 7'd0; k_i <= 3'd0; pos <= 4'd0; m_i <= 2'd0; col <= 7'd0;
            users_pack <= {4*`IMP_K{1'b0}};
            best_users <= {4*`IMP_K{1'b0}};
            score_q <= 16'sd0; best_score <= 16'sd0;
            old_u <= 4'd0; new_u <= 4'd0; is_trial <= 1'b0;
        end else begin
            done <= 1'b0;
            assign_go <= 1'b0;
            case (st)
                ST_IDLE: if (start) begin
                    busy <= 1'b1;
                    users_pack <= users0_pack;
                    best_users <= users0_pack;
                    is_trial <= 1'b0;
                    cs_i <= 7'd0; k_i <= 3'd0;
                    st <= ST_COLSUM;
                end
                ST_COLSUM: begin
                    if (cs_i == 7'd127) begin
                        cs_i <= 7'd0;
                        if (k_i == 3'd7) begin
                            assign_go <= 1'b1;
                            st <= ST_ASSIGN;
                        end else
                            k_i <= k_i + 3'd1;
                    end else
                        cs_i <= cs_i + 7'd1;
                end
                ST_ASSIGN: if (as_done) begin
                    if (!is_trial || (as_score > best_score)) begin
                        score_q <= as_score;
                        best_score <= as_score;
                        best_users <= users_pack;
                    end else
                        users_pack <= best_users;
                    if (!is_trial) begin
                        pos <= 4'd0; m_i <= 2'd0;
                        st <= ST_POS;
                    end else if (m_i == `IMP_SWAP_M-1) begin
                        m_i <= 2'd0;
                        users_pack <= (as_score > best_score) ? users_pack : best_users;
                        if (pos == `IMP_K-1)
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
                    old_u <= best_users[pos*4 +: 4];
                    new_u <= alt_pack[alt_idx*4 +: 4];
                    users_pack <= (best_users & ~(32'hF << (pos*4))) |
                                  ({28'd0, alt_pack[alt_idx*4 +: 4]} << (pos*4));
                    is_trial <= 1'b1;
                    col <= 7'd0;
                    st <= ST_INCR;
                end
                ST_INCR: begin
                    if (col == 7'd127) begin
                        assign_go <= 1'b1;
                        st <= ST_ASSIGN;
                    end else
                        col <= col + 7'd1;
                end
                ST_DONE: begin
                    busy <= 1'b0;
                    done <= 1'b1;
                    users_pack <= best_users;
                    st <= ST_IDLE;
                end
                default: st <= ST_IDLE;
            endcase
        end
    end
endmodule
