`timescale 1ns / 1ps
`include "bf_params.vh"
module bf_slnr_div #(
    parameter SW = 48,
    parameter Q  = `BF_Q,
    parameter MW = `BF_MW
)(
    input  wire          clk,
    input  wire          rst_n,
    input  wire          start,
    input  wire [SW-1:0] signal,
    input  wire [SW-1:0] leakage,
    input  wire [31:0]   noise,
    output reg  [MW-1:0] metric,
    output reg           busy,
    output reg           done
);
    localparam NW = 36;
    localparam DW = NW + Q;
    reg [DW-1:0] dividend, quotient;
    reg [NW:0]   rem;
    reg [NW-1:0] divisor;
    reg [6:0]    bitcnt;
    wire [NW-1:0] sig_n   = signal[NW-1:0];
    wire [NW-1:0] leak_n  = leakage[NW-1:0];
    wire [NW-1:0] noise_n = {{(NW-32){1'b0}}, noise};
    wire [NW-1:0] den0    = leak_n + noise_n;
    wire [NW-1:0] den     = (den0 == {NW{1'b0}}) ? {{(NW-1){1'b0}}, 1'b1} : den0;
    wire [NW:0]   rem_shift = {rem[NW-1:0], dividend[DW-1]};
    wire          ge        = (rem_shift >= {1'b0, divisor});
    wire [NW:0]   rem_next  = ge ? (rem_shift - {1'b0, divisor}) : rem_shift;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            busy <= 1'b0; done <= 1'b0; metric <= 0;
            dividend <= 0; quotient <= 0; rem <= 0; divisor <= 0; bitcnt <= 0;
        end else begin
            done <= 1'b0;
            if (start && !busy) begin
                busy     <= 1'b1;
                dividend <= {sig_n, {Q{1'b0}}};
                divisor  <= den;
                quotient <= 0; rem <= 0; bitcnt <= 0;
            end else if (busy) begin
                dividend <= {dividend[DW-2:0], 1'b0};
                quotient <= {quotient[DW-2:0], ge};
                rem      <= rem_next;
                if (bitcnt == DW-1) begin
                    busy <= 1'b0; done <= 1'b1;
                    if (|quotient[DW-2:MW-1]) metric <= {MW{1'b1}};
                    else metric <= {quotient[MW-2:0], ge};
                end else bitcnt <= bitcnt + 1'b1;
            end
        end
    end
endmodule
