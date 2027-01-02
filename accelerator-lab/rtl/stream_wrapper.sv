// One-entry elastic output register; no PCIe endpoint or DMA yet.
module stream_wrapper #(
  parameter IN_BITS = 16,
  parameter OUT_BITS = 64
) (
  input wire clk, rst,
  input wire in_valid,
  output wire in_ready,
  input wire [IN_BITS-1:0] in_data,
  output reg out_valid,
  input wire out_ready,
  output reg [OUT_BITS-1:0] out_data
);
  wire [OUT_BITS-1:0] computed;
  fixed_network model(.x(in_data), .y(computed));
  assign in_ready = !rst && (!out_valid || out_ready);
  always @(posedge clk) begin
    if (rst) begin
      out_valid <= 1'b0;
      out_data <= {OUT_BITS{1'b0}};
    end else if (in_ready) begin
      out_valid <= in_valid;
      if (in_valid) out_data <= computed;
    end
  end
endmodule
