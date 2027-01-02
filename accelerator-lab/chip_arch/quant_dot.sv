// Scalar 32-element quantized MAC lane; signed Q4 or Q8 weights,
// signed Q8 activations, signed int32 accumulation. No scale/rescale yet.
module quant_dot(
  input wire clk,rst,
  input wire start,input wire mode_q4,output wire ready,
  input wire in_valid,output wire in_ready,input wire[7:0] weight,input wire[7:0] activation,
  output reg out_valid,input wire out_ready,output reg signed[31:0] result
);
  reg busy,mode;reg[5:0] count;reg signed[31:0] acc;
  wire signed[7:0] w=mode?{{4{weight[3]}},weight[3:0]}:weight;
  wire signed[7:0] a=activation;
  wire signed[15:0] product=w*a;
  wire signed[31:0] extended={{16{product[15]}},product};
  assign ready=!rst&&!busy&&!out_valid;
  assign in_ready=!rst&&busy;
  always @(posedge clk)begin
    if(rst)begin busy<=0;mode<=0;count<=0;acc<=0;out_valid<=0;result<=0;end
    else begin
      if(out_valid&&out_ready)out_valid<=0;
      if(start&&ready)begin busy<=1;mode<=mode_q4;count<=0;acc<=0;end
      else if(in_valid&&in_ready)begin
        if(count==31)begin result<=acc+extended;out_valid<=1;busy<=0;end
        else begin count<=count+1;acc<=acc+extended;end
      end
    end
  end
endmodule
