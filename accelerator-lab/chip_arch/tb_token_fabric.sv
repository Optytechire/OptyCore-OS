module tb;
  reg clk=0;always #5 clk=~clk;
  reg rst=1;reg[3:0] req_valid=0,rsp_ready=0;
  wire[3:0] req_ready,rsp_valid;
  reg[127:0] req_addr=0;reg[31:0] req_model=0;reg[63:0] req_tag=0;
  wire[127:0] rsp_data;wire[31:0] rsp_model;wire[63:0] rsp_tag;
  wire[1:0] bank_valid,bank_rsp_ready;reg[1:0] bank_ready=0,bank_rsp_valid=0;
  wire[63:0] bank_addr;wire[15:0] bank_model;wire[31:0] bank_tag;reg[63:0] bank_rsp_data=0;
  token_fabric dut(clk,rst,req_valid,req_ready,req_addr,req_model,req_tag,rsp_valid,rsp_ready,rsp_data,rsp_model,rsp_tag,bank_valid,bank_ready,bank_addr,bank_model,bank_tag,bank_rsp_valid,bank_rsp_ready,bank_rsp_data);
  integer i;
  task pair(input [3:0] grant,input[3:0] response,input[31:0] a0,a1,input[7:0] m0,m1,input[15:0] t0,t1);
    begin
      #1;if(req_ready!==grant)$fatal(1,"grant %b expected %b",req_ready,grant);
      @(negedge clk);req_valid=req_valid&~grant;
      if(bank_valid!==2'b11||bank_addr!=={a1,a0}||bank_model!=={m1,m0}||bank_tag!=={t1,t0})$fatal(1,"bank dispatch");
      repeat(3)begin @(negedge clk);if(bank_valid!==2'b11||bank_addr!=={a1,a0}||bank_tag!=={t1,t0})$fatal(1,"unstable under backpressure");end
      bank_ready=3;@(negedge clk);bank_ready=0;
      bank_rsp_data=64'h22334455_11223344;bank_rsp_valid=3;
      #1;if(rsp_valid!==response)$fatal(1,"response routing");
      repeat(2)begin @(negedge clk);if(rsp_valid!==response||bank_rsp_ready!==0)$fatal(1,"response backpressure");end
      for(i=0;i<4;i=i+1)if(response[i])begin
        if(rsp_model[i*8+:8]!==req_model[i*8+:8]||rsp_tag[i*16+:16]!==req_tag[i*16+:16])$fatal(1,"model or tag corrupted");
        if(rsp_data[i*32+:32]!==((i%2)==0?32'h11223344:32'h22334455))$fatal(1,"data corrupted");
      end
      rsp_ready=response;@(negedge clk);bank_rsp_valid=0;rsp_ready=0;
    end
  endtask
  initial begin
    repeat(2)@(negedge clk);rst=0;
    req_addr={32'hc0,32'h80,32'h40,32'h0};req_model={8'd4,8'd3,8'd2,8'd1};
    req_tag={16'h44,16'h33,16'h22,16'h11};req_valid=4'b1111;
    pair(4'b0011,4'b0011,0,64,1,2,16'h11,16'h22);
    pair(4'b1100,4'b1100,128,192,3,4,16'h33,16'h44);
    // Repeat same workload: round-robin wraps; contenders are not starved.
    req_valid=4'b1111;
    pair(4'b0011,4'b0011,0,64,1,2,16'h11,16'h22);
    pair(4'b1100,4'b1100,128,192,3,4,16'h33,16'h44);
    $display("TOKEN_FABRIC_OK: 8 tagged transactions, two banks, round-robin/backpressure");$finish;
  end
  initial begin #20000;$fatal(1,"watchdog");end
endmodule
