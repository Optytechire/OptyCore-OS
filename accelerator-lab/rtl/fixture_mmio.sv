// Logical 32-bit register interface for the two-input/two-output fixture.
// NOT a PCIe endpoint. Single clock, one outstanding response.
module fixture_mmio (
  input wire clk, rst,
  input wire req_valid, req_write,
  output wire req_ready,
  input wire [7:0] req_addr,
  input wire [31:0] req_data,
  output reg rsp_valid, rsp_error,
  output reg [31:0] rsp_data,
  input wire rsp_ready
);
  localparam [7:0] ID=8'h00, VERSION=8'h04, STATUS=8'h08,
                   INPUT=8'h0c, COMMAND=8'h10, OUTPUT0=8'h14, OUTPUT1=8'h18;
  reg [15:0] input_vector;
  reg result_valid;
  reg [63:0] result;
  wire [63:0] computed;
  fixed_network model(.x(input_vector), .y(computed));
  assign req_ready = !rst && (!rsp_valid || rsp_ready);

  always @(posedge clk) begin
    if (rst) begin
      input_vector <= 0;
      result_valid <= 0;
      result <= 0;
      rsp_valid <= 0;
      rsp_error <= 0;
      rsp_data <= 0;
    end else if (req_ready) begin
      rsp_valid <= req_valid;
      if (req_valid) begin
        rsp_error <= 0;
        rsp_data <= 0;
        if (req_write) begin
          case (req_addr)
            INPUT: begin
              if (req_data[31:16] != 0) rsp_error <= 1;
              else input_vector <= req_data[15:0];
            end
            COMMAND: begin
              if (req_data == 1 && !result_valid) begin
                result <= computed;
                result_valid <= 1;
              end else if (req_data == 2 && result_valid) begin
                result_valid <= 0;
              end else rsp_error <= 1;
            end
            default: rsp_error <= 1;
          endcase
        end else begin
          case (req_addr)
            ID: rsp_data <= 32'h4f505459;
            VERSION: rsp_data <= 32'd1;
            STATUS: rsp_data <= {31'b0, result_valid};
            INPUT: rsp_data <= {16'b0,input_vector};
            OUTPUT0: begin
              if (result_valid) rsp_data <= result[31:0];
              else rsp_error <= 1;
            end
            OUTPUT1: begin
              if (result_valid) rsp_data <= result[63:32];
              else rsp_error <= 1;
            end
            default: rsp_error <= 1;
          endcase
        end
      end
    end
  end
endmodule
