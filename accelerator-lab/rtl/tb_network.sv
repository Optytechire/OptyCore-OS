`timescale 1ns/1ps
module tb_network;
  reg clk=0, rst=1, in_valid=0, out_ready=0;
  reg [15:0] in_data;
  wire in_ready, out_valid;
  wire [63:0] out_data;
  stream_wrapper dut(.*);
  always #5 clk=~clk;
  integer f, status, count=0;
  reg [15:0] vector;
  reg [63:0] expected;
  initial begin
    repeat (2) @(negedge clk);
    rst=0;
    f=$fopen("build/vectors.txt","r");
    if (!f) $fatal(1,"cannot open vectors");
    status=$fscanf(f,"%h %h",vector,expected);
    while (status == 2) begin
      @(negedge clk);
      if (!in_ready) $fatal(1,"input blocked unexpectedly");
      in_valid=1; in_data=vector; out_ready=0;
      @(negedge clk);
      in_valid=0;
      if (!out_valid || out_data !== expected)
        $fatal(1,"vector %h: got %h expected %h",vector,out_data,expected);
      if (count % 257 == 0) begin
        in_data=~vector;
        @(negedge clk);
        if (!out_valid || in_ready || out_data !== expected)
          $fatal(1,"backpressure failed");
      end
      out_ready=1;
      @(negedge clk);
      if (out_valid) $fatal(1,"output not consumed");
      count=count+1;
      status=$fscanf(f,"%h %h",vector,expected);
    end
    $fclose(f);
    if (count != 65536) $fatal(1,"wrong vector count");
    $display("PASS: %d multilayer vectors with backpressure",count);
    $finish;
  end
endmodule
