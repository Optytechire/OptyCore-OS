`timescale 1ns/1ps
module tb_fixed_dense;
  reg [15:0] x;
  wire [63:0] y;
  optycore_fixed_dense dut(.x(x), .y(y));
  task check(input reg signed [7:0] a, b,
             input integer expected0, expected1);
    begin
      x = {b, a};
      #1;
      if ($signed(y[31:0]) !== expected0 ||
          $signed(y[63:32]) !== expected1)
        $fatal(1, "Mismatch input %d %d output %d %d", a, b,
               $signed(y[31:0]), $signed(y[63:32]));
    end
  endtask
  integer a, b;
  initial begin
    for (a = -128; a <= 127; a = a + 1)
      for (b = -128; b <= 127; b = b + 1)
        check(a, b, 127*(a-b), -64*(a-b));
    $display("PASS: 65536 signed input pairs");
    $finish;
  end
endmodule
