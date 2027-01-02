module tb;
  reg clk=0; always #5 clk=~clk;
  reg rst=1,req_valid=0,rsp_ready=0;
  reg [3:0] token=0;
  wire req_ready,rsp_valid;wire [3:0] next_token;
  reg [3:0] expected[0:15];
  token_rom dut(clk,rst,req_valid,req_ready,token,rsp_valid,rsp_ready,next_token);
  integer i;integer waited;
  task check_token(input [3:0] t);
    begin
      @(negedge clk);if(!req_ready)$fatal(1,"not ready");
      token=t;req_valid=1;@(negedge clk);req_valid=0;
      waited=0;
      while(!rsp_valid && waited<20)begin @(negedge clk);waited=waited+1;end
      if(!rsp_valid||next_token!==expected[t])$fatal(1,"bad token %d got %d expected %d",t,next_token,expected[t]);
      repeat(3)begin @(negedge clk);if(!rsp_valid||next_token!==expected[t])$fatal(1,"backpressure");end
      rsp_ready=1;@(negedge clk);rsp_ready=0;
    end
  endtask
  initial begin
    $readmemh("build/expected.hex",expected);
    repeat(2)@(negedge clk);rst=0;
    for(i=0;i<16;i=i+1)check_token(i[3:0]);
    $display("CHIP_PRELOADED_MODEL_OK: 16/16 token transitions");$finish;
  end
  initial begin #20000;$fatal(1,"watchdog");end
endmodule
