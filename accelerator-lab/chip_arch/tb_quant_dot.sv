module tb;
  reg clk=0;always #5 clk=~clk;
  reg rst=1,start=0,mode_q4=0,in_valid=0,out_ready=0;
  reg[7:0] weight=0,activation=0;wire ready,in_ready,out_valid;wire signed[31:0] result;
  quant_dot dut(clk,rst,start,mode_q4,ready,in_valid,in_ready,weight,activation,out_valid,out_ready,result);
  integer i,j,w,a,expected;
  task trial(input bit q4,input integer variant);
    begin
      @(negedge clk);if(!ready)$fatal(1,"not ready");start=1;mode_q4=q4;
      @(negedge clk);start=0;expected=0;
      for(i=0;i<32;i=i+1)begin
        if(variant==0)begin w=q4?-8:-128;a=-128;end
        else begin w=q4?((i*3+variant)%16-8):((i*13+variant)%256-128);a=(i*17+variant)%256-128;end
        if(i%5==0)begin in_valid=0;@(negedge clk);end
        if(!in_ready)$fatal(1,"input stalled");
        weight=w[7:0];activation=a[7:0];in_valid=1;expected=expected+w*a;
        @(negedge clk);
      end
      in_valid=0;
      if(!out_valid||result!==expected)$fatal(1,"dot mismatch %d %d",result,expected);
      repeat(3)begin @(negedge clk);if(!out_valid||result!==expected)$fatal(1,"unstable output");end
      out_ready=1;@(negedge clk);out_ready=0;
    end
  endtask
  initial begin
    repeat(2)@(negedge clk);rst=0;
    for(j=0;j<4;j=j+1)begin trial(0,j);trial(1,j);end
    $display("QUANT_DOT_OK: 8 exact INT4/INT8 vectors");$finish;
  end
  initial begin #30000;$fatal(1,"watchdog");end
endmodule
