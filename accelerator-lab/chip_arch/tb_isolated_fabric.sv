module tb;
  reg clk=0;always #5 clk=~clk;
  reg rst=1;reg[3:0] req_valid=0,rsp_ready=0,cfg_enable=4'b0111;
  reg[127:0] cfg_base={32'h300,32'h200,32'h100,32'h000},cfg_limit={32'h400,32'h300,32'h200,32'h100};
  reg[31:0] cfg_model={8'd4,8'd3,8'd2,8'd1};
  reg[127:0] req_addr=0;reg[31:0] req_model=0;reg[63:0] req_tag=0;
  wire[3:0] req_ready,rsp_valid,rsp_error;wire[127:0] rsp_data;wire[31:0] rsp_model;wire[63:0] rsp_tag;
  wire[1:0] bank_valid,bank_rsp_ready;reg[1:0] bank_ready=0,bank_rsp_valid=0;
  wire[63:0] bank_addr;wire[15:0] bank_model;wire[31:0] bank_tag;reg[63:0] bank_rsp_data=0;
  isolated_fabric dut(clk,rst,cfg_enable,cfg_base,cfg_limit,cfg_model,req_valid,req_ready,req_addr,req_model,req_tag,
    rsp_valid,rsp_error,rsp_ready,rsp_data,rsp_model,rsp_tag,bank_valid,bank_ready,bank_addr,bank_model,bank_tag,
    bank_rsp_valid,bank_rsp_ready,bank_rsp_data);
  initial begin
    repeat(2)@(negedge clk);rst=0;
    // 0 valid; 1 cross-context address; 2 wrong model; 3 disabled.
    req_addr={32'h300,32'h200,32'h000,32'h40};req_model={8'd4,8'd9,8'd2,8'd1};
    req_tag={16'h44,16'h33,16'h22,16'h11};req_valid=15;
    #1;if(req_ready!==15)$fatal(1,"expected one admitted plus three denied");
    @(negedge clk);req_valid=0;
    if(rsp_valid!==4'b1110||rsp_error!==4'b1110||bank_valid!==2'b10||bank_addr[63:32]!==32'h40)$fatal(1,"wrong policy route");
    repeat(3)begin @(negedge clk);if(rsp_error!==4'b1110||rsp_tag[63:16]!==48'h004400330022||bank_valid!==2'b10)$fatal(1,"unstable error");end
    rsp_ready=4'b1110;bank_ready=2;@(negedge clk);rsp_ready=0;bank_ready=0;
    bank_rsp_valid=2;bank_rsp_data=64'h12345678_00000000;#1;
    if(rsp_valid!==1||rsp_error!==0||rsp_data[31:0]!==32'h12345678||rsp_tag[15:0]!==16'h11)$fatal(1,"valid response");
    rsp_ready=1;@(negedge clk);rsp_ready=0;bank_rsp_valid=0;
    // Unaligned, range end, overflow, disabled: all denied, no bank activity.
    req_addr={32'hffffffff,32'h300,32'h1ff,32'h2};req_model=cfg_model;req_valid=15;
    #1;if(req_ready!==15)$fatal(1,"invalid accept handshake");
    @(negedge clk);req_valid=0;
    if(rsp_valid!==15||rsp_error!==15||bank_valid!==0)$fatal(1,"invalid request leaked");
    rsp_ready=15;@(negedge clk);rsp_ready=0;#1;
    if(rsp_valid!==0||bank_valid!==0)$fatal(1,"error completion");
    $display("ISOLATED_FABRIC_OK: 7 rejected requests, 1 valid request, no denied bank access");$finish;
  end
  initial begin #20000;$fatal(1,"watchdog");end
endmodule
