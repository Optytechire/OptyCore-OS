// Fixed 16-token, 256-byte learned score ROM. No host model load.
module token_rom(
  input wire clk, rst,
  input wire req_valid,
  output wire req_ready,
  input wire [3:0] token,
  output reg rsp_valid,
  input wire rsp_ready,
  output reg [3:0] next_token
);
  reg [7:0] weights [0:255];
  initial $readmemh("build/weights.hex",weights);
  reg busy;
  reg [3:0] current, index, best_id;
  reg [7:0] best_score;
  wire [7:0] score=weights[{current,index}];
  assign req_ready=!rst&&!busy&&!rsp_valid;
  always @(posedge clk) begin
    if(rst) begin
      busy<=0; rsp_valid<=0; current<=0; index<=0;
      best_id<=0; best_score<=0; next_token<=0;
    end else begin
      if(rsp_valid && rsp_ready) rsp_valid<=0;
      if(req_valid && req_ready) begin
        current<=token; index<=0; best_id<=0; best_score<=0; busy<=1;
      end else if(busy) begin
        if(score>best_score) begin best_score<=score; best_id<=index; end
        if(index==15) begin
          next_token<=score>best_score ? index : best_id;
          rsp_valid<=1; busy<=0;
        end else index<=index+1'b1;
      end
    end
  end
endmodule
