`timescale 1ns/1ps
module tb_axi_lite;
  reg clk=0,rst=1,s_awvalid=0,s_wvalid=0,s_arvalid=0,s_bready=0,s_rready=0;
  reg [31:0] s_awaddr=0,s_wdata=0,s_araddr=0;
  reg [3:0] s_wstrb=0;
  wire s_awready,s_wready,s_arready,s_bvalid,s_rvalid;
  wire [1:0] s_bresp,s_rresp;
  wire [31:0] s_rdata;
  axi_lite_bridge dut(.*);
  always #5 clk=~clk;
  initial begin #20000; $fatal(1,"timeout"); end
  task aw(input [31:0] address);
    begin @(negedge clk); s_awaddr=address; s_awvalid=1;
      do @(posedge clk); while (!s_awready);
      @(negedge clk); s_awvalid=0; end
  endtask
  task wd(input [31:0] data,input [3:0] strobe);
    begin @(negedge clk); s_wdata=data; s_wstrb=strobe; s_wvalid=1;
      do @(posedge clk); while (!s_wready);
      @(negedge clk); s_wvalid=0; end
  endtask
  task write_reg(input [31:0] address,data,input [3:0] strobe,
                 input [1:0] expected,input reverse);
    begin
      if (reverse) begin wd(data,strobe); aw(address); end
      else begin aw(address); wd(data,strobe); end
      wait(s_bvalid); @(negedge clk);
      repeat(3) begin
        if (!s_bvalid || s_bresp!==expected) $fatal(1,"write response mismatch");
        @(negedge clk);
      end
      s_bready=1; @(negedge clk); s_bready=0;
    end
  endtask
  task read_reg(input [31:0] address,data,input [1:0] expected);
    begin @(negedge clk); s_araddr=address; s_arvalid=1;
      do @(posedge clk); while (!s_arready);
      @(negedge clk); s_arvalid=0;
      wait(s_rvalid); @(negedge clk);
      repeat(3) begin
        if (!s_rvalid || s_rresp!==expected || s_rdata!==data)
          $fatal(1,"read %h got %h/%b expected %h/%b",address,s_rdata,s_rresp,data,expected);
        @(negedge clk);
      end
      s_rready=1; @(negedge clk); s_rready=0;
    end
  endtask
  initial begin
    repeat(2) @(negedge clk); rst=0;
    read_reg(0,32'h4f505459,0);
    write_reg(12,32'hfc04,15,0,0);
    write_reg(16,1,15,0,1);
    read_reg(8,1,0); read_reg(20,1355,0); read_reg(24,-1019,0);
    write_reg(16,1,15,2,0);
    write_reg(12,0,1,2,1);
    write_reg(32'h100,0,15,3,0);
    read_reg(32'h100,0,3);
    read_reg(1,0,3);
    write_reg(16,2,15,0,1);
    read_reg(8,0,0);
    $display("PASS: AXI4-Lite AW/W ordering, backpressure, register results and rejection");
    $finish;
  end
endmodule
