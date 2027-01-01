`timescale 1ns/1ps
module tb_mmio;
  reg clk=0, rst=1, req_valid=0, req_write=0, rsp_ready=0;
  reg [7:0] req_addr;
  reg [31:0] req_data;
  wire req_ready, rsp_valid, rsp_error;
  wire [31:0] rsp_data;
  fixture_mmio dut(.*);
  always #5 clk=~clk;
  task transaction(input reg write_en, input [7:0] addr,
                   input [31:0] data, input reg error_expected,
                   input [31:0] expected);
    begin
      @(negedge clk);
      if (!req_ready) $fatal(1,"unexpected request stall");
      req_valid=1; req_write=write_en; req_addr=addr; req_data=data; rsp_ready=0;
      @(negedge clk);
      req_valid=0;
      if (!rsp_valid || rsp_error !== error_expected || rsp_data !== expected)
        $fatal(1,"addr %h: got %h error %b expected %h error %b",
               addr,rsp_data,rsp_error,expected,error_expected);
      // Stalled host cannot drop or mutate the response.
      req_addr=8'hff;
      @(negedge clk);
      if (req_ready || !rsp_valid || rsp_error !== error_expected || rsp_data !== expected)
        $fatal(1,"response backpressure failed");
      rsp_ready=1;
      @(negedge clk);
      if (rsp_valid) $fatal(1,"response not consumed");
    end
  endtask
  initial begin
    repeat (2) @(negedge clk);
    rst=0;
    transaction(0,8'h00,0,0,32'h4f505459);
    transaction(0,8'h04,0,0,1);
    transaction(0,8'h08,0,0,0);
    transaction(0,8'h14,0,1,0);
    transaction(1,8'h0c,32'h0001fc04,1,0);
    transaction(1,8'h0c,32'h0000fc04,0,0);
    transaction(1,8'h10,1,0,0);
    transaction(0,8'h08,0,0,1);
    transaction(1,8'h10,1,1,0);
    transaction(0,8'h14,0,0,1355);
    transaction(0,8'h18,0,0,-1019);
    transaction(1,8'h0c,0,0,0);
    transaction(0,8'h14,0,0,1355);
    transaction(1,8'h10,2,0,0);
    transaction(0,8'h08,0,0,0);
    transaction(1,8'h10,2,1,0);
    transaction(1,8'h10,1,0,0);
    transaction(0,8'h14,0,0,339);
    transaction(0,8'h18,0,0,-339);
    transaction(0,8'h01,0,1,0);
    @(negedge clk); rst=1;
    @(negedge clk); rst=0;
    transaction(0,8'h08,0,0,0);
    $display("PASS: MMIO identity, command, status, result, errors, reset and backpressure");
    $finish;
  end
endmodule
