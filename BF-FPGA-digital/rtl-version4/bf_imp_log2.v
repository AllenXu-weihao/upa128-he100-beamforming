`timescale 1ns / 1ps
`include "bf_imp_params.vh"
// log2(x) Q8. Index is the lutBits bits below the leading one (MATLAB fixed_log2_q).
module bf_imp_log2 (
    input  wire [19:0] x,
    output reg  signed [15:0] y
);
    localparam [15:0] SCALE = 16'd256; // 2^IMP_SCORE_FRAC
    reg [7:0] lut [0:63];
    initial begin
        lut[ 0]=8'd0;   lut[ 1]=8'd6;   lut[ 2]=8'd11;  lut[ 3]=8'd17;
        lut[ 4]=8'd22;  lut[ 5]=8'd28;  lut[ 6]=8'd33;  lut[ 7]=8'd38;
        lut[ 8]=8'd44;  lut[ 9]=8'd49;  lut[10]=8'd54;  lut[11]=8'd59;
        lut[12]=8'd63;  lut[13]=8'd68;  lut[14]=8'd73;  lut[15]=8'd78;
        lut[16]=8'd82;  lut[17]=8'd87;  lut[18]=8'd92;  lut[19]=8'd96;
        lut[20]=8'd100; lut[21]=8'd105; lut[22]=8'd109; lut[23]=8'd113;
        lut[24]=8'd118; lut[25]=8'd122; lut[26]=8'd126; lut[27]=8'd130;
        lut[28]=8'd134; lut[29]=8'd138; lut[30]=8'd142; lut[31]=8'd146;
        lut[32]=8'd150; lut[33]=8'd154; lut[34]=8'd157; lut[35]=8'd161;
        lut[36]=8'd165; lut[37]=8'd169; lut[38]=8'd172; lut[39]=8'd176;
        lut[40]=8'd179; lut[41]=8'd183; lut[42]=8'd186; lut[43]=8'd190;
        lut[44]=8'd193; lut[45]=8'd197; lut[46]=8'd200; lut[47]=8'd203;
        lut[48]=8'd207; lut[49]=8'd210; lut[50]=8'd213; lut[51]=8'd216;
        lut[52]=8'd220; lut[53]=8'd223; lut[54]=8'd226; lut[55]=8'd229;
        lut[56]=8'd232; lut[57]=8'd235; lut[58]=8'd238; lut[59]=8'd241;
        lut[60]=8'd244; lut[61]=8'd247; lut[62]=8'd250; lut[63]=8'd253;
    end

    reg [4:0] exp;
    reg [25:0] top;
    wire [5:0] idx = top[5:0];

    always @(*) begin
        if      (x[19]) exp = 5'd19;
        else if (x[18]) exp = 5'd18;
        else if (x[17]) exp = 5'd17;
        else if (x[16]) exp = 5'd16;
        else if (x[15]) exp = 5'd15;
        else if (x[14]) exp = 5'd14;
        else if (x[13]) exp = 5'd13;
        else if (x[12]) exp = 5'd12;
        else if (x[11]) exp = 5'd11;
        else if (x[10]) exp = 5'd10;
        else if (x[9])  exp = 5'd9;
        else if (x[8])  exp = 5'd8;
        else if (x[7])  exp = 5'd7;
        else if (x[6])  exp = 5'd6;
        else if (x[5])  exp = 5'd5;
        else if (x[4])  exp = 5'd4;
        else if (x[3])  exp = 5'd3;
        else if (x[2])  exp = 5'd2;
        else if (x[1])  exp = 5'd1;
        else            exp = 5'd0;
        if (exp >= 5'd6)
            top = {6'd0, x} >> (exp - 5'd6);
        else
            top = {6'd0, x} << (5'd6 - exp);
        if (x == 20'd0)
            y = 16'sd0;
        else
            y = $signed({11'd0, exp}) * $signed(SCALE) + $signed({8'd0, lut[idx]});
    end
endmodule
